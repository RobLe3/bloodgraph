"""Check the development compiler diagnostic without executing fixture code."""

import argparse
import json
import sqlite3
import subprocess as sp
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from test_contracts import cli

ROOT = Path(__file__).resolve().parents[1]


def compiler_calls(base, files, caller, lines, mode="call-targets"):
    work = base / "probe"
    work.mkdir()
    for name, src in files.items():
        (work / name).write_text(src)
    manifest = {
        "probe": {
            "files": {f: sha256((work / f).read_bytes()).hexdigest() for f in files}
        }
    }
    (base / "manifest.json").write_text(json.dumps(manifest))
    return json.loads(
        sp.check_output(
            [
                args.node,
                ROOT / "benchmarks/import_sites.cjs",
                args.oracle / "node_modules/typescript/lib/typescript.js",
                base,
                "probe",
                mode,
            ],
            input=json.dumps([[caller, lines]]),
            text=True,
            timeout=10,
        )
    )


class CallTargets(unittest.TestCase):
    def test_result_field_targets_and_nested_factory_spans(self):
        files = {"field.ts": """class Catalog {
    lookup() {}
}
class ResultPage {
    constructor(readonly catalog: Catalog) {}
}
class Consumer {
    fetch(): ResultPage { return new ResultPage(new Catalog()) }
    process() {
        const c = this.fetch().catalog;
        c.lookup();
        this.fetch().catalog.lookup();
    }
    destructured() {
        const {catalog} = this.fetch();
        catalog.lookup();
    }
}
"""}
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "field.ts", [10, 11, 12, 15, 16], "call-spans")
            expected = [(line, *target) for _, line, target, _, _ in answers]
            self.assertCountEqual(expected,
                [(n, "field.ts", "lookup", 2) for n in (11, 12, 16)] +
                [(n, "field.ts", "fetch", 8) for n in (10, 12, 15)])
            root = base / "probe"
            cli(root, "index")
            with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""
                    SELECT e.line,s.path,s.name,s.start
                    FROM edges e JOIN symbols s ON s.id=e.dst
                    WHERE e.kind IN ('calls','callback_calls')
                """).fetchall()
            self.assertCountEqual(rows, expected)

    def test_lazy_module_receivers_against_checker(self):
        files = {"cache.ts": """class Pool {
    seal() {}
    clone(): Pool { return new Pool(); }
}
let primary: Pool | undefined;
let secondary: Pool | undefined;
function select(primaryOnly: boolean) {
    if (!primary) {
        primary = new Pool();
        primary.seal();
    }
    if (primaryOnly) return primary;
    if (!secondary) {
        secondary = primary.clone();
        secondary.seal();
    }
    return secondary;
}
function hidden(primary: any) { primary.seal(); }
function nested() {
    const primary = other();
    primary.seal();
}
"""}
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "cache.ts", [10, 14, 15, 19, 22])
            self.assertEqual(answers, [
                ["cache.ts", line, ["cache.ts", method, decl] if method else None]
                for line, method, decl in [(10, "seal", 2), (14, "clone", 3),
                                           (15, "seal", 2), (19, None, None), (22, None, None)]
            ])
            root = base / "probe"
            cli(root, "index")
            with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""
                    SELECT e.line,s.path,s.name,s.start
                    FROM edges e JOIN symbols s ON s.id=e.dst
                    WHERE e.kind IN ('calls','callback_calls') AND s.name IN ('seal','clone')
                """).fetchall()
            self.assertCountEqual(rows, [(n, *target) for _, n, target in answers if target])

    def test_namespace_owns_parameter_type_at_its_declaration(self):
        files = {"scope.ts": """class Ledger { post() {} }
export namespace Work {
    class Ledger { post() {} }
    export function enter(book: Ledger) {
        book.post();
        const again = () => book.post();
        return again;
    }
    function other<Ledger>(book: Ledger) { book.post() }
    export interface Batch { post(): void }
    export function submit(book: Batch) { book.post() }
}
namespace Unrelated {
    function enter(book: Ledger) { book.post() }
}
"""}
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "scope.ts", [5, 6, 9, 11, 14])
            self.assertEqual(answers, [
                ["scope.ts", line, ["scope.ts", "post", decl] if decl else None]
                for line, decl in [(5, 3), (6, 3), (9, None), (11, 10), (14, 1)]
            ])
            root = base / "probe"
            cli(root, "index")
            with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""
                    SELECT e.line,s.path,s.name,s.start
                    FROM edges e JOIN symbols s ON s.id=e.dst
                    WHERE e.kind='calls' AND e.path='scope.ts' AND s.name='post'
                """).fetchall()
            self.assertCountEqual(rows, [(n, *target) for _, n, target in answers if target])

    def test_exception_binding_and_construction_have_separate_scopes(self):
        files = {
            "ticket.ts": "export class Ticket { retire() {} }",
            "entry.ts": """import { Ticket } from './ticket'
export function close(existing: Ticket) {
  const local = new Ticket()
  try { throw 1 } catch (reason) { local.retire() }
  try { throw 2 } catch (existing) { existing.retire() }
  try { throw 3 } catch (Ticket) { local.retire() }
  try { throw 4 } catch (Ticket) { const other = new Ticket(); other.retire() }
  try { throw 5 } catch ({message: local}) { local.retire() }
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "entry.ts", list(range(4, 9)))
            self.assertEqual(answers, [
                ["entry.ts", n, ["ticket.ts", "retire", 1] if n in (4, 6) else None]
                for n in range(4, 9)
            ])
            root = base / "probe"
            cli(root, "index")
            with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""
                    SELECT e.line,s.path,s.name,s.start
                    FROM edges e JOIN symbols s ON s.id=e.dst
                    WHERE e.kind='calls' AND e.path='entry.ts' AND s.name='retire'
                """).fetchall()
            self.assertCountEqual(rows, [(n, *target) for _, n, target in answers if target])

    def test_local_factory_and_unrelated_inherited_call_share_a_line(self):
        files = {
            "base.ts": "export class Base { touch() {} }",
            "entry.ts": """import {Base} from './base'
class Service { write() {} }
function create(): Service { return new Service() }
export class Worker extends Base {
  run() {
    const queue = create(); this.touch()
    queue.write()
  }
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "entry.ts", [6, 7])
            self.assertCountEqual(answers, [
                ["entry.ts", 6, ["entry.ts", "create", 3]],
                ["entry.ts", 6, ["base.ts", "touch", 1]],
                ["entry.ts", 7, ["entry.ts", "write", 2]],
            ])
            work = base / "probe"
            cli(work, "index")
            rows = cli(work, "callees", "Worker::run")
            self.assertCountEqual([[r["path"], r["name"], r["first"]] for r in rows],
                                  [answer[2] for answer in answers])

    def test_expression_spans_separate_repeated_endpoints_without_changing_scores(self):
        source = """function tick() {}
function run() { /* 🧭 */ tick(); tick(); }
"""
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = compiler_calls(root, {"a.ts": source}, "a.ts", [2], "call-spans")
            encoded = source.encode("utf-16-le")
            self.assertEqual(len(rows), 2)
            spans = []
            for file, line, target, start, end in rows:
                self.assertEqual((file, line, target), ("a.ts", 2, ["a.ts", "tick", 1]))
                self.assertEqual(encoded[2 * start:2 * end].decode("utf-16-le"), "tick()")
                spans.append((start, end))
            self.assertLess(spans[0][1], spans[1][0])

    def test_non_null_factory_receiver_matches_compiler_owner(self):
        files = {
            "factory.ts": """export class Worker { act() {} }
export function make(): Worker | undefined { return new Worker() }
""",
            "entry.ts": """import {make} from './factory'
class Worker { act() {} }
function use() {
  const result = make()!
  result.act()
}
""",
        }
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            answers = compiler_calls(root, files, "entry.ts", [5])
            self.assertEqual(answers, [["entry.ts", 5, ["factory.ts", "act", 1]]])
            work = root / "probe"
            cli(work, "index")
            hits = cli(work, "callees", "use")
            self.assertEqual([[r["path"], r["name"], r["first"]] for r in hits
                              if r["name"] == "act"], [answers[0][2]])

    def test_parenthesized_receiver_targets_are_static_declarations(self):
        files = {
            "api.ts": "export class Sender { send() {} }",
            "entry.ts": """import type * as api from './api'
class Local { send() {} }
class Dispatch {
  value: unknown
  sendAll(values: unknown[]) {
    (this.value as api.Sender).send();
    (values[0] as Local).send();
  }
}
""",
        }
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            answers = compiler_calls(root, files, "entry.ts", [6, 7])
            self.assertCountEqual(answers, [
                ["entry.ts", 6, ["api.ts", "send", 1]],
                ["entry.ts", 7, ["entry.ts", "send", 2]],
            ])
            work = root / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute(
                    "SELECT e.path,e.line,s.path,s.name,s.start FROM edges e "
                    "JOIN symbols s ON s.id=e.dst WHERE e.kind='calls'"
                ).fetchall()
                self.assertCountEqual(rows, [(f, n, *target) for f, n, target in answers])

    def test_namespace_pattern_calls_match_compiler_declarations(self):
        for suffix in ("ts", "js"):
            name, lib = "entry." + suffix, "lib." + suffix
            files = {
                lib: "export function tick() {}",
                name: """import * as api from './lib'
function direct() {const {tick}=api; tick()}
function alias() {const {tick: go}=api; go()}
function capture() {const {tick: go}=api; return () => go()}
""",
            }
            with TemporaryDirectory() as tmp:
                base = Path(tmp)
                rows = compiler_calls(base, files, name, [2, 3, 4])
                self.assertCountEqual(rows, [[name, n, [lib, "tick", 1]] for n in (2, 3, 4)])
                work = base / "probe"
                cli(work, "index")
                with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                    actual = db.execute(
                        "SELECT e.path,e.line,s.path,s.name,s.start FROM edges e "
                        "JOIN symbols s ON s.id=e.dst WHERE e.kind='calls'"
                    ).fetchall()
                    self.assertCountEqual(actual, [(f, n, *target) for f, n, target in rows])

    def test_block_loop_and_catch_symbols_are_not_module_calls(self):
        for suffix in ("ts", "js"):
            source = """function tick() {}
function destruct(input) {const {tick} = input;tick()}
function loop(items) {for (const tick of items) tick()
  tick()}
function caught() {try{} catch(tick){tick()}
  tick()}
function renamed(input) {const {tick: other} = input;tick()}
function captured(input) {let [{run: tick}] = input;return () => tick()}
"""
            name = "probe." + suffix
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                observed = compiler_calls(
                    root, {name: source}, name, list(range(2, 9)), "call-local-patterns"
                )
                local = [2, 3, 5, 8]
                self.assertEqual(observed, [
                    [name, line, [name, "tick", line] if line in local else None]
                    for line in range(2, 9)
                ])
                work = root / "probe"
                cli(work, "index")
                with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                    refs = db.execute(
                        "SELECT line FROM refs WHERE name='tick' "
                        "AND kind='local_pattern_call' ORDER BY line"
                    ).fetchall()
                    self.assertEqual(refs, [(line,) for line in local])
                    self.assertEqual(db.execute(
                        "SELECT line FROM edges WHERE kind='calls' ORDER BY line"
                    ).fetchall(), [(4,), (6,), (7,)])

    def test_parameter_patterns_exclude_keys_initializers_and_locals(self):
        for suffix in ("ts", "js"):
            source = """function tick() {}
function plain({tick}) {tick()}
function renamed({apply: tick}) {tick()}
function captured({outer: [tick]}) {return () => tick()}
function defaulted({tick = other}) {tick()}
function key({tick: other}) {tick()}
function initializer({other = tick}) {tick()}
function local(input) {const {tick} = input;tick()}
"""
            name = "probe." + suffix
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                observed = compiler_calls(
                    root, {name: source}, name, list(range(2, 9)), "call-parameter-patterns"
                )
                self.assertEqual(observed, [
                    [name, line, [name, "tick", line] if line < 6 else None]
                    for line in range(2, 9)
                ])
                work = root / "probe"
                cli(work, "index")
                with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                    refs = db.execute(
                        "SELECT line, kind FROM refs WHERE name='tick' "
                        "AND kind IN ('parameter_call','default_parameter_call') ORDER BY line"
                    ).fetchall()
                    self.assertEqual(refs, [
                        (2, "parameter_call"), (3, "parameter_call"), (4, "parameter_call"),
                        (5, "default_parameter_call"),
                    ])

    def test_plain_parameter_reads_and_concrete_calls_are_distinct(self):
        for suffix in ("ts", "js"):
            arg = "tick: () => void" if suffix == "ts" else "tick"
            source = f"""function tick() {{}}
function direct({arg}) {{
  tick()
  return () => tick()
}}
const pass = tick => tick()
function genuine() {{tick()}}
"""
            name = "probe." + suffix
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                bindings = compiler_calls(root, {name: source}, name, [3, 4, 6, 7],
                                          "call-parameters")
                self.assertEqual(bindings, [
                    [name, 3, [name, "tick", 2]], [name, 4, [name, "tick", 2]],
                    [name, 6, [name, "tick", 6]], [name, 7, None],
                ])
                work = root / "probe"
                cli(work, "index")
                with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                    refs = db.execute("SELECT line FROM refs WHERE kind='parameter_call' "
                                      "AND name='tick' ORDER BY line").fetchall()
                    self.assertEqual(refs, [(3,), (4,), (6,)])
                    self.assertEqual(db.execute("SELECT line FROM edges WHERE kind "
                                                "IN ('calls','callback_calls')").fetchall(), [(7,)])

    def test_default_parameter_symbol_is_not_the_selected_runtime_target(self):
        files = {
            "sample.ts": """function check() {return 1}
function fallback() {return 2}
function invoke(check = fallback) {
  return check()
}
function capture(check: () => number = fallback) {
  return () => check()
}
function genuine() {return check()}
"""
        }
        with TemporaryDirectory() as tmp:
            bindings = compiler_calls(
                Path(tmp), files, "sample.ts", [4, 7, 9], "call-parameters"
            )
        self.assertEqual(
            bindings,
            [
                ["sample.ts", 4, ["sample.ts", "check", 3]],
                ["sample.ts", 7, ["sample.ts", "check", 6]],
                ["sample.ts", 9, None],
            ],
        )

    def test_inheritance_and_nested_bindings(self):
        files = {
            "lib.ts": """export class Channel {
  flush(){}
  static open(){}
}
export class Stream extends Channel {}
""",
            "caller.ts": """import {Channel, Stream} from './lib'
type Options = { data: { id: string } }
class Client {
  constructor(private output: Stream) {}
  run() {
    const {output: sink} = this
    sink.flush()
  }
  static load({data: {id}}: Options) {
    Channel.open()
  }
}
function send(chan: Stream, {mode = true}: {mode?: boolean} = {}) {
  for (const {data: {id, ...rest}} of [{ data: { id: "x" } }]) {
    chan.flush()
  }
}
function start() {
  const sink = new Stream()
  sink.flush()
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            lines = [7, 10, 15, 20]
            answers = compiler_calls(base, files, "caller.ts", lines)
            expected = [["lib.ts", "open", 3] if line == 10 else ["lib.ts", "flush", 2]
                        for line in lines]
            self.assertEqual(answers, [["caller.ts", line, target]
                                        for line, target in zip(lines, expected, strict=True)])
            work = base / "probe"
            cli(work, "index")
            for caller, target in zip(
                ("Client::run", "Client::load", "send", "start"), expected, strict=True
            ):
                rows = cli(work, "callees", caller)
                self.assertEqual([[r["path"], r["name"], r["first"]] for r in rows
                                  if r["name"] in ("flush", "open")], [target], caller)

    def test_imported_value_and_indexed_access_use_distinct_scopes(self):
        files = {
            "service.ts": """class Queue { send(){} }
export class Manager { client = new Queue() }
export function open(){}
""",
            "model.ts": """import {open as run} from './service'
import type {Manager} from './service'
export {run as start}
export type Context = { out: Manager["client"] }
export type Options = {ctx: Context; sink?: Manager}
""",
            "use.ts": """import {start, type Options} from './model'
function job({ctx}: Options) {
  start()
  ctx.out.send()
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "use.ts", [3, 4])
            expected = [["service.ts", "open", 3], ["service.ts", "send", 1]]
            self.assertEqual(answers, [["use.ts", 3, expected[0]], ["use.ts", 4, expected[1]]])
            cli(base / "probe", "index")
            rows = cli(base / "probe", "callees", "job")
            self.assertEqual(sorted([r["path"], r["name"], r["first"]] for r in rows), expected)

    def test_arrow_binding_diagnostic_never_attributes_a_wrapper(self):
        src = """const activate = () => true
const wrapped = wrap(() => true)
const [unknown] = [() => true]
activate()
wrapped()
unknown()
"""
        for mode, first in (("call-targets", None), ("call-bindings", ["a.ts", "activate", 1])):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                rows = compiler_calls(Path(tmp), {"a.ts": src}, "a.ts", [4, 5, 6], mode)
                self.assertEqual(rows, [["a.ts", 4, first], ["a.ts", 5, None], ["a.ts", 6, None]])

    def test_overload_body_is_not_a_contract_or_a_second_signature(self):
        files = {
            "sample.ts": """function send(value: number): number;
function send(value: string): string;
function send(value: number | string) {return value}
interface Port { send(value: number): number }
class Direct {
    send(value: number): number;
    send(value: string): string;
    send(value: number | string) {return value}
}
const service = new Direct();
declare const port: Port;
send(1);
send("a");
port.send(2);
service.send(3);
service.send("b");
"""
        }
        for mode, expected in [
            ("call-targets", [1, 2, 4, 6, 7]),
            ("call-implementations", [3, 3, 4, 8, 8]),
        ]:
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                rows = compiler_calls(
                    Path(tmp), files, "sample.ts", list(range(12, 17)), mode
                )
                self.assertEqual(
                    rows,
                    [
                        ["sample.ts", i, ["sample.ts", "send", line]]
                        for i, line in enumerate(expected, 12)
                    ],
                )

    def test_contract_versus_implementation_in_captured_calls(self):
        files = {
            "ports.ts": """export interface Output<T> {
  write(value: T): void;
}
export class Stream implements Output<number> {
  write(value: number) {}
}
""",
            "use.ts": """import {Stream, type Output as Channel} from './ports';
function open(port: Channel<number>) {
  function captured() {
    port.write(1);
  }
  function shadow(port: Stream) {
    port.write(2);
  }
  const link: Channel<number> = new Stream();
  function later() {
    link.write(3);
  }
  function unknown(port: any) {
    port.write(4);
  }
  return {captured, shadow, later, unknown};
}
""",
        }
        lines = [
            i
            for i, line in enumerate(files["use.ts"].splitlines(), 1)
            if ".write(" in line
        ]
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            rows = compiler_calls(base, files, "use.ts", lines)
            work = base / "probe"
            self.assertEqual([line for _, line, _ in rows], lines)
            self.assertEqual(
                [target for _, _, target in rows],
                [
                    ["ports.ts", "write", 2],
                    ["ports.ts", "write", 5],
                    ["ports.ts", "write", 2],
                    None,
                ],
            )
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                actual = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='use.ts' AND e.kind IN
                    ('calls','callback_calls') ORDER BY e.line""").fetchall()
            self.assertEqual(
                [row for row in actual if row[0] in lines],
                [(line, *target) for _, line, target in rows if target is not None],
            )

    def test_nested_generic_receiver_targets(self):
        files = {
            "pipe.ts": "export class Stream<T> { flush() {} }",
            "send.ts": """import type {Stream as Channel} from './pipe';
class Packet<T, U> {}
class Stream<T> { flush() {} }
function nested(q: Channel<Packet<Packet<number, string>, string[]>>) { q.flush() }
function array(q: Channel<number[][]> | undefined) { q?.flush() }
function notStream(q: Channel<number>[]) { q.flush() }
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "send.ts", [4, 5, 6])
            expected = ["pipe.ts", "flush", 1]
            self.assertEqual(
                answers,
                [
                    ["send.ts", 4, expected],
                    ["send.ts", 5, expected],
                    ["send.ts", 6, None],
                ],
            )
            work = base / "probe"
            cli(work, "index")
            for name, target in zip(
                ("nested", "array", "notStream"), answers, strict=True
            ):
                hits = cli(work, "callees", name)
                actual = [[r["path"], r["name"], r["first"]] for r in hits]
                self.assertEqual(actual, [target[2]] if target[2] else [], name)

    def test_field_origin_never_replaces_selected_signature(self):
        files = {
            "app.ts": """interface Service { read(): void }
declare function wrap(fn: () => void): any
class Example {
  read: Service["read"] = () => {}
  wrapped = wrap(() => {})
}
function run(ex: Example, service: Service, unknown: any){
  ex.read()
  ex.wrapped()
  service.read()
  unknown.wrapped()
}
"""
        }
        with TemporaryDirectory() as tmp:
            rows = compiler_calls(Path(tmp), files, "app.ts", [8, 9, 10, 11], "call-fields")
            self.assertEqual(rows, [
                ["app.ts", 8, ["app.ts", "read", 1], ["app.ts", "read", 4], "arrow"],
                ["app.ts", 9, None, ["app.ts", "wrapped", 5], "call"],
                ["app.ts", 10, ["app.ts", "read", 1], None, None],
                ["app.ts", 11, None, None, None],
            ])

    def test_inline_type_and_imported_instance_use_the_declaring_module(self):
        files = {
            "api.ts": """export class Worker { act() {} }
export const shared = new Worker()
""",
            "use.ts": """import {shared as current, Worker as Handler} from './api'
class Worker { act() {} }
function use({service: runner, n = 0}: {service: Handler; n?: number}){
  runner.act()
  current.act()
}
class Env {}
class Local {
  constructor(env: Env){}
  static prepare(){}
  start(){}
  static run(handler: Local = new Local(new Env())){
    Local.prepare()
    handler.start()
  }
}
function run({item}: {item: Handler}) {item.act()}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            lines = [4, 5, 13, 14, 17]
            answers = compiler_calls(base, files, "use.ts", lines)
            expected = sorted((n, *target) for _, n, target in answers)
            self.assertEqual(expected, [
                (4, "api.ts", "act", 1), (5, "api.ts", "act", 1),
                (13, "use.ts", "prepare", 10), (14, "use.ts", "start", 11), (17, "api.ts", "act", 1)
            ])
            work = base / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='use.ts'
                    AND e.kind IN ('calls','callback_calls')""")
                self.assertEqual(sorted(r for r in rows if r[0] in lines), expected)

    def test_destructured_factory_resolves_both_type_aliases(self):
        files = {
            "api.ts": "export class Stream { write(){} }",
            "types.ts": """import type {Stream as Channel} from './api'
export interface Product { readonly output: Channel }
""",
            "use.ts": """import type {Product as Box} from './types'
class Host<Message> {
  open(): Box { throw 0 }
  run(){
    const { output: sink } = this.open()
    sink.write()
    function nested(){ sink.write() }
  }
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "use.ts", [5, 6, 7])
            expected = sorted((n, *target) for _, n, target in answers)
            self.assertEqual(expected, [(5, "use.ts", "open", 3), (6, "api.ts", "write", 1), (7, "api.ts", "write", 1)])
            work = base / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='use.ts' AND e.line IN (5,6,7)
                    AND e.kind IN ('calls','callback_calls')""")
                self.assertEqual(sorted(rows), expected)

    def test_guarded_field_and_factory_share_a_result_declaration(self):
        files = {
            "dep.ts": "export class Stream { write(){} }",
            "use.ts": """import {Stream as Channel} from './dep'
class Hub {
  constructor(readonly overrideStream: Channel | null){}
  open(): Channel { return new Channel() }
  run(){
    let output = this.open()
    if (this.overrideStream && output !== this.overrideStream) {
      output = this.overrideStream
    }
    output.write()
  }
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "use.ts", [6, 10])
            expected = sorted((n, *target) for _, n, target in answers)
            self.assertEqual(expected, [(6, "use.ts", "open", 4), (10, "dep.ts", "write", 1)])
            work = base / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='use.ts' AND e.line IN (6,10)
                    AND e.kind IN ('calls','callback_calls')""")
                self.assertEqual(sorted(rows), expected)

    def test_scoped_constructions_and_chain_targets(self):
        files = {
            "dep.ts": """export class Worker { act() {} }
export class Service { constructor(readonly task: Worker) {} }
export function build(): Worker { return new Worker() }
""",
            "use.ts": """import {Service, Worker as Job, build} from './dep'
export const use = (service: Service, entries: [string,number][]) => {
  const sink = new Job()
  for (const [k,v] of entries) sink.act()
  function nested(){ service.task.act() }
  return nested
}
function outer(){
  const local = build()
  function run(build: number){ local.act() }
  return run
}
class Host {
  constructor(readonly dep: Job){}
  send(){ const item = this.dep; item.act() }
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            lines = [4, 5, 10, 15]
            answers = compiler_calls(base, files, "use.ts", lines)
            expected = sorted((n, *target) for _, n, target in answers)
            self.assertEqual(expected, [(n, "dep.ts", "act", 1) for n in lines])
            work = base / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='use.ts'
                    AND e.kind IN ('calls','callback_calls')""")
                self.assertEqual(sorted(r for r in rows if r[0] in lines), expected)

    def test_awaited_factory_follows_the_declared_result_module(self):
        files = {
            "promise.d.ts": "interface Promise<T> { then(cb: (value: T) => void): void }",
            "io.ts": "export class Stream { write(){} }",
            "open.ts": """import {Stream as Result} from './io'
export async function connect(): Promise<Result> { return new Result() }
""",
            "use.ts": """import {connect} from './open'
class Result { write(){} }
async function use(){
  const output = await connect()
  output.write()
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "use.ts", [4, 5])
            expected = sorted((n, *target) for _, n, target in answers)
            self.assertEqual(expected, [(4, "open.ts", "connect", 2), (5, "io.ts", "write", 1)])
            work = base / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='use.ts'
                    AND e.kind IN ('calls','callback_calls')""")
                self.assertEqual(sorted(rows), expected)

    def test_chained_factory_switches_declaration_modules(self):
        files = {
            "sink.ts": "export class Log { append(){} }",
            "builder.ts": """import {Log as Sink} from './sink';
export class Factory { output(): Sink { return new Sink() } }
export function build(): Factory { return new Factory() }
""",
            "publish.ts": """import {build} from './builder';
class Sink { append(){} }
function publish(){
  const target = build().output()
  target.append()
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "publish.ts", [4, 5])
            expected = sorted((n, *target) for _, n, target in answers)
            self.assertEqual(expected, [
                (4, "builder.ts", "build", 3),
                (4, "builder.ts", "output", 2),
                (5, "sink.ts", "append", 1),
            ])
            work = base / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='publish.ts'
                    AND e.kind IN ('calls','callback_calls')""")
                self.assertEqual(sorted(rows), expected)

    def test_closure_parameter_cannot_rebind_an_earlier_constructor(self):
        files = {
            "store.ts": "export class Cache<T> { clear(){} }",
            "use.ts": """import {Cache as Memo} from './store';
class Other { clear(){} }
export function install(){
  const local = new Memo<number>()
  return function flush(Memo: new () => Other) {
    local.clear()
  }
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "use.ts", [6])
            expected = ["store.ts", "clear", 1]
            self.assertEqual(answers, [["use.ts", 6, expected]])
            work = base / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                actual = db.execute("""SELECT s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='use.ts' AND e.line=6
                    AND e.kind IN ('calls','callback_calls')""").fetchall()
            self.assertEqual(actual, [tuple(expected)])

    def test_imported_types_and_callback_factory_agree_with_checker(self):
        files = {
            "network.ts": """export namespace Transport {
  export class Queue { send(){} }
}
class Mailbox { send(){} }
export default Mailbox;
export function openMail(): Mailbox { return new Mailbox() }
""",
            "types.ts": "export type { Transport as Net } from './network';",
            "route.ts": """import type { Net } from './types';
import type Box from './network';
import { openMail } from './network';
function route(q: Net.Queue, b: Box, xs: number[]) {
  q.send()
  b.send()
  const box = openMail()
  for (const x of xs) box.send()
  xs.forEach(() => {
    box.send()
  })
}
""",
        }
        lines = [5, 6, 8, 10]
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "route.ts", lines)
            expected = [(line, "network.ts", "send", start)
                        for line, start in zip(lines, (2, 4, 4, 4), strict=True)]
            self.assertEqual([(n, *target) for _, n, target in answers], expected)
            work = base / "probe"
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                actual = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='route.ts' AND e.kind IN
                    ('calls','callback_calls') AND s.name='send' ORDER BY e.line""").fetchall()
            self.assertEqual(actual, expected)

    def test_inherited_accessors_keep_their_declared_contract(self):
        files = {
            "provider.ts": """export interface Port { emit(): number }
export class Writer implements Port {
  emit() { return 7 }
}
export class Provider {
  get service(): Port { return new Writer() }
  get local(): Writer { return new Writer() }
  ordinary(): Writer { return new Writer() }
}
""",
            "consumer.ts": """import { Provider } from './provider';
class Writer { emit() {return 8} }
class Consumer extends Provider {
  contract() { return this.service.emit() }
  concrete() { return this.local.emit() }
  invalid() { return this.ordinary.emit() }
}
""",
        }
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            answers = compiler_calls(base, files, "consumer.ts", [4, 5, 6])
            self.assertEqual(
                answers,
                [
                    ["consumer.ts", 4, ["provider.ts", "emit", 1]],
                    ["consumer.ts", 5, ["provider.ts", "emit", 3]],
                    ["consumer.ts", 6, None],
                ],
            )
            work = base / "probe"
            cli(work, "index")
            for name, target in zip(
                ("contract", "concrete", "invalid"), answers, strict=True
            ):
                hits = cli(work, "callees", "Consumer::" + name)
                actual = [[r["path"], r["name"], r["first"]] for r in hits]
                self.assertEqual(actual, [target[2]] if target[2] else [], name)

    def test_arrow_field_and_anonymous_exclusions(self):
        src = """class A {
  run =
    () => 1;
  static open = () => 2;
  ['hidden'] = () => 3;
  close() {}
}
const a = new A();
a.run();
A.open();
a['hidden']();
a.close();
(() => 4)();
a.missing();
"""
        with TemporaryDirectory() as tmp:
            rows = compiler_calls(
                Path(tmp), {"example.ts": src}, "example.ts", list(range(9, 15))
            )
        self.assertEqual(
            rows,
            [
                ["example.ts", i, t]
                for i, t in enumerate(
                    [
                        ["example.ts", "run", 2],
                        ["example.ts", "open", 4],
                        None,
                        ["example.ts", "close", 6],
                        None,
                        None,
                    ],
                    9,
                )
            ],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    args = parser.parse_args()
    unittest.main(argv=[__file__])
