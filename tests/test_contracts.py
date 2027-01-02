"""Portable workspace, extraction and persistence checks in disposable roots."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

APP = Path(__file__).resolve().parents[1] / "dist/bloodgraph"


def cli(root, *args):
    out = sp.run(
        [APP, *args, "--json"],
        env=dict(os.environ, PATH=""),
        cwd=root,
        capture_output=True,
        text=True,
        timeout=20,
    )
    if out.returncode:
        raise RuntimeError(out.stderr)
    return json.loads(out.stdout)


def canonical(root):
    db = sqlite3.connect(root / ".bloodgraph/index.sqlite")
    try:
        return {
            name: sorted(db.execute("SELECT * FROM " + name))
            for name in (
                "files",
                "symbols",
                "edges",
                "refs",
                "bindings",
                "static_members",
                "next_roots",
                "workspace_entries",
            )
        }
    finally:
        db.close()


class Contract(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def put(self, path, body):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body)

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "requires POSIX denial")
    def test_denied_source_preserves_committed_graph_until_recovery(self):
        self.put("a.ts", "export function stable(){}")
        # Exercise sequential sync and parallel full extraction.
        for i in range(32):
            self.put(f"f{i}.ts", f"export const n{i} = {i}")
        self.put("nested/b.ts", "export function retained(){}")
        cli(self.root, "index")
        initial = canonical(self.root)
        self.put("a.ts", "export function changed(){}")
        target = self.root / "nested/b.ts"
        for path, mode in [(target, 0), (target.parent, 0o111)]:
            old_mode = path.stat().st_mode & 0o777
            try:
                path.chmod(mode)
                with self.assertRaises(PermissionError):
                    if path == target:
                        path.read_bytes()
                    else:
                        list(path.iterdir())
                with self.assertRaises(RuntimeError):
                    cli(self.root, "status", "--changes")
                for action in ("sync", "index"):
                    with self.assertRaises(RuntimeError, msg=(path.name, action)):
                        cli(self.root, action)
                    self.assertEqual(canonical(self.root), initial)
            finally:
                path.chmod(old_mode)
        self.assertEqual(cli(self.root, "sync")["changed"], 1)
        recovered = canonical(self.root)
        self.assertEqual({s[3] for s in recovered["symbols"] if s[2] == "function"},
                         {"changed", "retained"})
        target.unlink()
        self.assertEqual(cli(self.root, "sync")["changed"], 1)
        self.assertNotIn("nested/b.ts", {row[0] for row in canonical(self.root)["files"]})

    def test_status_changes_reads_content_without_publishing(self):
        self.put("a.ts", "export function before(){}")
        self.put("b.ts", "export function removed(){}")
        cli(self.root, "index")
        initial = canonical(self.root)
        def pending():
            return cli(self.root, "status", "--changes")["pendingChanges"]

        empty = dict(added=0, modified=0, removed=0)
        self.assertEqual(pending(), empty)
        meta = (self.root / "a.ts").stat()
        self.put("a.ts", "export function edited(){}")
        os.utime(self.root / "a.ts", ns=(meta.st_atime_ns, meta.st_mtime_ns))
        self.put("new.ts", "export function added(){}")
        (self.root / "b.ts").unlink()
        self.assertEqual(pending(), dict(added=1, modified=1, removed=1))
        self.assertNotIn("pendingChanges", cli(self.root, "status"))
        self.assertEqual(canonical(self.root), initial)
        cli(self.root, "sync")
        self.assertEqual(pending(), empty)
        with self.assertRaises(RuntimeError):
            cli(self.root, "status", "--changes", "--changes")

    def test_sync_unstaged_deletions_obeys_disk_without_changing_git_index(self):
        def git(*args):
            return sp.check_output(
                ["git", "-c", "core.hooksPath=" + os.devnull, *args], cwd=self.root,
                env=dict(HOME=str(self.root), PATH=os.environ["PATH"],
                         GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull),
                timeout=10,
            )

        git("init", "--quiet")
        self.put("a.ts", "export function gone(){}")
        self.put("folder/b.ts", "export function removed(){}")
        self.put("c.ts", "export function survivor(){}")
        git("add", "a.ts", "folder/b.ts", "c.ts")
        staged = git("ls-files", "-s")
        self.assertEqual(cli(self.root, "index")["files"], 3)
        (self.root / "a.ts").unlink()
        (self.root / "folder/b.ts").unlink()
        (self.root / "folder").rmdir()
        self.put("folder", "no longer a directory")
        # Ordinary status is an index summary, not an upstream full scan.
        self.assertEqual(cli(self.root, "status")["files"], 3)
        self.assertEqual(cli(self.root, "status", "--changes")["pendingChanges"],
                         dict(added=0, modified=0, removed=2))
        self.assertEqual(cli(self.root, "sync")["changed"], 2)
        self.assertEqual({row[0] for row in canonical(self.root)["files"]}, {"c.ts"})
        self.assertEqual(cli(self.root, "sync")["changed"], 0)
        self.put("a.ts", "export function gone(){}")
        self.assertEqual(cli(self.root, "sync")["changed"], 1)
        self.assertEqual({row[0] for row in canonical(self.root)["files"]}, {"a.ts", "c.ts"})
        self.assertEqual(git("ls-files", "-s"), staged)

    def test_sparse_index_can_be_added_without_rewriting_semantic_facts(self):
        self.put("a.ts", "export class A { work() {} }")
        self.put("b.ts", """import { A } from './a'
export class B extends A {
  run() { const call = () => this.work(); call(); super.work() }
}
""")
        cli(self.root, "index")
        initial = canonical(self.root)
        self.assertTrue(any(r[3] == "lexical_arrow" for r in initial["refs"]))
        with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
            db.execute("DROP INDEX refs_aux")
            self.assertEqual(cli(self.root, "sync")["changed"], 0)
            self.assertEqual(canonical(self.root), initial)
            self.assertEqual(db.execute(
                "SELECT COUNT(*) FROM sqlite_schema WHERE name='refs_aux'"
            ).fetchone(), (1,))
        self.put("b.ts", "export function plain() {}")
        cli(self.root, "sync")
        after = canonical(self.root)
        self.assertFalse(any(r[3] == "lexical_arrow" for r in after["refs"]))
        cli(self.root, "index")
        self.assertEqual(canonical(self.root), after)

    def test_nested_this_does_not_fall_back_to_lexical_function(self):
        self.put("ops.ts", "export function save() {}")
        self.put("sink.ts", "export class Sink { save() {} }")
        self.put("app.ts", """import type { Sink as Output } from './sink'
class App { public out: Output }
export default App
""")
        self.put("editor.ts", """import type App from './app'
import { save } from './ops'
class Output { save() {} }
export class Editor {
  constructor(private app: App) {}
  run() { this.app.out.save(); save() }
  missing() { this.unknown.out.save() }
  static test() { this.app.out.save() }
  deeper() { this.app.out.other.save() }
}
""")
        cli(self.root, "index")

        def destinations():
            actual = canonical(self.root)
            symbols = {s[0]: s for s in actual["symbols"]}
            return sorted((symbols[src][2], symbols[src][3], symbols[dst][1], symbols[dst][4])
                          for p, src, dst, kind, _, _ in actual["edges"]
                          if p == "editor.ts" and kind == "calls")

        direct = ("method", "run", "ops.ts", "save")
        method = ("method", "run", "sink.ts", "Sink::save")
        self.assertEqual(destinations(), [direct, method])
        self.put("app.ts", "export default class App { static out: Output }")
        cli(self.root, "sync")
        self.assertEqual(destinations(), [direct])
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(synced, canonical(self.root))

    def test_dense_graph_refresh_is_atomic_with_ancestry_and_factory_results(self):
        def source(target):
            self.put("service.ts", f"""export class Base {{ act() {{}} }}
export class A {{ write() {{}} }}
export class B {{ write() {{}} }}
export function create(): {target} {{ return new {target}() }}
""")

        source("A")
        # Force the entire connected component through the dense writer.
        for i in range(40):
            self.put(f"worker{i:02}.ts", f"""import {{Base, create}} from './service'
export class Worker{i} extends Base {{
  run() {{
    const queue = create()
    queue.write()
    queue.write()
    super.act()
  }}
}}
""")
        cli(self.root, "index")
        before = canonical(self.root)
        source("B")
        with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
            db.execute("""CREATE TRIGGER stop_publish BEFORE INSERT ON edges
                WHEN new.path='worker39.ts' AND new.derived IN (1,4)
                BEGIN SELECT RAISE(ABORT,'stop late publication'); END""")
            with self.assertRaises(RuntimeError):
                cli(self.root, "sync")
            self.assertEqual(before, canonical(self.root))
            db.execute("DROP TRIGGER stop_publish")
        cli(self.root, "sync")
        synced = canonical(self.root)
        targets = {s[0]: s[4] for s in synced["symbols"]}
        for i in range(40):
            calls = sorted(targets[dst] for path, _, dst, kind, _, _ in synced["edges"]
                           if path == f"worker{i:02}.ts" and kind == "calls")
            self.assertEqual(calls, ["B::write", "B::write", "Base::act", "create"])
        cli(self.root, "index")
        self.assertEqual(synced, canonical(self.root))

    def test_dense_clean_lexical_inputs_survive_changed_factory_results(self):
        def service(prefix):
            self.put("service.ts", prefix + "export class Service { write() {} }")

        service("")
        for i in range(40):
            self.put(f"worker{i:02}.ts", """import type {Service} from './service'
function create(): Service { throw "offline" }
export function run() {
  const queue = create()
  queue.write()
  const ambiguous = create(); create()
  ambiguous.write()
}
""")
        cli(self.root, "index")
        initial = canonical(self.root)

        def destinations(graph, evidence):
            return sorted(dst for path, _, dst, kind, _, derived in graph["edges"]
                          if path.startswith("worker") and kind == "calls" and derived == evidence)

        # Both initializer calls on the ambiguous line must survive, but
        # only the single-call line may support a result edge.
        self.assertEqual(len(destinations(initial, 4)), 120)
        self.assertEqual(len(destinations(initial, 1)), 40)
        with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
            db.execute("""CREATE TRIGGER keep_lexical BEFORE DELETE ON edges
                WHEN old.derived=4 AND old.path LIKE 'worker%'
                BEGIN SELECT RAISE(ABORT,'unchanged lexical input rewritten'); END""")
            service("// move the declaration to the next line\n")
            cli(self.root, "sync")
            db.execute("DROP TRIGGER keep_lexical")
        actual = canonical(self.root)
        self.assertEqual(destinations(initial, 4), destinations(actual, 4))
        self.assertEqual(len(destinations(actual, 1)), 40)
        self.assertNotEqual(destinations(initial, 1), destinations(actual, 1))
        cli(self.root, "index")
        self.assertEqual(actual, canonical(self.root))

    def test_dense_factory_counts_staged_and_retained_candidates_together(self):
        def base(body):
            self.put("base.ts", f"export class Base {{ {body} }}")

        base("")
        for i in range(40):
            self.put(f"worker{i:02}.ts", """import {Base} from './base'
class Service { write() {} }
function create(): Service { return new Service() }
export class Worker extends Base {
  run() {
    const queue = create(); this.touch()
    queue.write()
  }
}
""")
        cli(self.root, "index")
        for body in ("touch() {}", ""):
            base(body)
            with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
                db.execute("""CREATE TRIGGER keep_local BEFORE DELETE ON edges
                    WHEN old.derived=4 AND old.path LIKE 'worker%'
                    BEGIN SELECT RAISE(ABORT,'unchanged initializer rewritten'); END""")
                cli(self.root, "sync")
                db.execute("DROP TRIGGER keep_local")
            synced = canonical(self.root)
            targets = {s[0]: s[4] for s in synced["symbols"]}
            # This independent method does not change create()'s result.
            # Its resolution changes without restaging the local initializer.
            for i in range(40):
                calls = sorted(targets[dst] for path, _, dst, kind, _, _ in synced["edges"]
                               if path == f"worker{i:02}.ts" and kind == "calls")
                expected = ["Service::write", "create"]
                if body:
                    expected.insert(0, "Base::touch")
                self.assertEqual(calls, expected)
            cli(self.root, "index")
            self.assertEqual(synced, canonical(self.root))

    def test_same_line_factory_needs_distinct_local_and_explicit_receiver(self):
        self.put("entry.ts", """class Service { write() {} }
function create(): Service { return new Service() }
class Worker {
  touch() {}
  create() {}
  run() {
    const queue = create(); this.touch()
    queue.write()
    const doubled = create(); create()
    doubled.write()
    const collision = create(); this.create()
    collision.write()
  }
}
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        targets = {s[0]: s[4] for s in graph["symbols"]}
        self.assertEqual([line for _, _, dst, kind, line, _ in graph["edges"]
                          if kind == "calls" and targets[dst] == "Service::write"], [8])

    def test_dense_bindings_preserve_unchanged_rows_but_retract_and_retarget(self):
        for file in ("lib", "alternate"):
            self.put(file + ".ts", "export function use(){}")
        self.put("bridge.ts", "export {use} from './lib';")
        for i in range(40):
            self.put(f"c{i}.ts", f"import {{use}} from './bridge'; export function c{i}(){{use()}}")
        cli(self.root, "index")
        initial = canonical(self.root)
        self.assertEqual(len(initial["bindings"]), 40)
        with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
            db.execute("""CREATE TRIGGER keep_unchanged BEFORE DELETE ON bindings
                BEGIN SELECT RAISE(ABORT,'unchanged binding rewritten'); END""")
            self.put("bridge.ts", "export {use} from './lib'; // unchanged destinations")
            cli(self.root, "sync")
            self.assertEqual(initial["bindings"], canonical(self.root)["bindings"])
            db.execute("DROP TRIGGER keep_unchanged")
        for entry in ("alternate", None, "lib", "deleted", "alternate"):
            if entry == "deleted":
                (self.root / "bridge.ts").unlink()
            else:
                self.put(
                    "bridge.ts",
                    f"export {{use}} from './{entry}';" if entry else "export const x = 1;",
                )
            cli(self.root, "sync")
            actual = canonical(self.root)
            bound = entry in ("lib", "alternate")
            self.assertEqual(len(actual["bindings"]), 40 if bound else 0)
            if bound:
                self.assertEqual({row[2] for row in actual["bindings"]}, {entry + ".ts"})
            cli(self.root, "index")
            self.assertEqual(actual, canonical(self.root))

    def test_dense_unchanged_binding_tracks_candidate_identity_and_ambiguity(self):
        declaration = "export function work(){}"
        self.put("service.ts", declaration)
        self.put("bridge.ts", "export {work as serve} from './service'")
        for i in range(40):
            self.put(f"c{i}.ts", f"import {{serve as doIt}} from './bridge'; "
                     f"export function run{i}(){{doIt();doIt()}}")
        cli(self.root, "index")
        initial = canonical(self.root)
        self.assertEqual(len(initial["bindings"]), 40)
        for text, expected in (
            ("export const work = Math.abs", 80),
            (declaration + "\n" + declaration, 0),
            (declaration, 80),
        ):
            self.put("service.ts", text)
            cli(self.root, "sync")
            actual = canonical(self.root)
            self.assertEqual(actual["bindings"], initial["bindings"])
            calls = [e for e in actual["edges"] if e[5] == 4]
            self.assertEqual(len(calls), expected)
            if text.startswith("export const"):
                self.assertNotEqual(calls, [e for e in initial["edges"] if e[5] == 4])
            cli(self.root, "index")
            self.assertEqual(actual, canonical(self.root))

    def test_dense_namespace_pick_and_direct_value_share_importer(self):
        for i in range(40):
            self.put(f"c{i}.ts", f"import {{use}} from './lib'; export function c{i}(){{use()}}")
        self.put("lib.ts", "export function use(){}")
        self.put(
            "a.ts",
            "import * as tools from './lib';\n"
            "import {use} from './lib';\n"
            "export import another = tools.use;\n"
            "export function both(){use();another()}",
        )
        cli(self.root, "index")
        self.put("lib.ts", "export function use(){return 3}")
        cli(self.root, "sync")
        synced = canonical(self.root)
        aliases = sorted(b[1] for b in synced["bindings"] if b[0] == "a.ts")
        self.assertEqual(aliases, ["another", "use"])
        cli(self.root, "index")
        self.assertEqual(synced, canonical(self.root))

    def test_same_name_and_recursive_call_neighbors(self):
        self.put(
            "driver.ts",
            "import {Writer} from './impl';\n"
            "export function save(){ Writer.save() }\n"
            "function recurse(){ recurse(); recurse() }\n"
            "function probe(){save()}\n",
        )
        self.put("impl.ts", "export class Writer { static save(){} }\n")
        cli(self.root, "index")

        def names(op, symbol):
            return [hit["qualified"] for hit in cli(self.root, op, symbol)]

        self.assertEqual(names("callees", "save"), ["Writer::save"])
        self.assertEqual(names("callers", "save"), ["save", "probe"])
        self.assertEqual(names("callees", "probe"), ["save"])
        for op in ("callers", "callees"):
            self.assertEqual(names(op, "recurse"), [])
        self.assertEqual(names("impact", "recurse"), [])

    def test_namespace_edges_follow_stable_file_order(self):
        self.put("lib.ts", "export function run() {}")
        # A hash iteration can preserve every answer while changing the
        # SQLite insertion order and page splits from build to build.
        paths = [f"caller{i:02}.ts" for i in range(24)]
        for path in reversed(paths):
            self.put(
                path,
                "import * as api from './lib';\n"
                "export function invoke() { api.run(); }",
            )
        cli(self.root, "index")
        db = sqlite3.connect(self.root / ".bloodgraph/index.sqlite")
        try:
            actual = db.execute(
                "SELECT e.path FROM edges e JOIN symbols s ON s.id=e.dst "
                "WHERE e.kind='calls' AND s.path='lib.ts' AND s.name='run' "
                "ORDER BY e.rowid"
            ).fetchall()
        finally:
            db.close()
        self.assertEqual([p for (p,) in actual], paths)

    def test_implementation_beats_equal_property(self):
        self.put("a.ts", "export interface C { paintCanvas: (n: number) => void; }")
        self.put("b.ts", "function build() { function paintCanvas() {} }")
        cli(self.root, "index")
        hits = cli(self.root, "query", "paintCanvas")
        self.assertEqual([x["kind"] for x in hits], ["function", "property"])

    def test_session_frames_are_read_only(self):
        self.put("a.ts", "export function greenApple() {}")
        cli(self.root, "index")
        before = canonical(self.root)
        requests = [["index", ""], ["sync", ""], ["bad"], ["query", "greenApple"]]
        reply = sp.run(
            [APP.with_name("bloodgraph-worker"), "--session"],
            cwd=self.root,
            input="".join(json.dumps(q) + "\n" for q in requests),
            text=True,
            capture_output=True,
            timeout=10,
            check=True,
        )
        results = list(map(json.loads, reply.stdout.splitlines()))
        self.assertEqual(len(results), 4)
        self.assertTrue(all("error" in row for row in results[:3]))
        self.assertEqual(results[-1][0]["name"], "greenApple")
        self.assertEqual(before, canonical(self.root))

    def test_worktree(self):
        def git(*args):
            sp.run(
                [
                    "git",
                    "-c",
                    "user.name=fixture",
                    "-c",
                    "user.email=test@example.invalid",
                    "-c",
                    "commit.gpgsign=false",
                    "-c",
                    "core.hooksPath=/dev/null",
                    *args,
                ],
                cwd=self.root,
                check=True,
                capture_output=True,
            )

        git("init", "-q")
        self.put("lib.ts", "export function base() {}")
        self.put(".gitignore", "cache/\n*.temp.ts\n")
        git("add", ".gitignore", "lib.ts")
        git("commit", "-qm", "fixture")
        other = self.root / "linked"
        git("worktree", "add", "--quiet", "--detach", str(other))
        self.put("linked/unique.ts", "export function elsewhere() {}")
        for path in [
            "cache/one.ts",
            "other/a.temp.ts",
            ".hidden.rs",
            "node_modules/m.js",
            "build.txt",
            "ts",
        ]:
            self.put(path, "function excluded() {}")
        self.put("local.ts", "export function here() {}")
        cli(self.root, "index")
        cli(other, "index")
        self.assertEqual(
            {r["path"] for r in cli(self.root, "files")}, {"lib.ts", "local.ts"}
        )
        self.assertEqual(
            {r["path"] for r in cli(other, "files")}, {"lib.ts", "unique.ts"}
        )
        self.assertEqual(cli(other, "query", "here"), [])
        self.assertEqual(cli(self.root, "query", "elsewhere"), [])

    def test_ruby_block_parameters_hide_only_bare_reads(self):
        def check(body, expected, first=False):
            self.put("routes.rb", "class Router\n  def route; 1; end\n  def replay(queue)\n"
                     + body + "  end\nend\n")
            self.assertEqual(cli(self.root, "index" if first else "sync")["incomplete"], 0)
            graph = canonical(self.root)
            [target] = [s[0] for s in graph["symbols"] if s[4] == "Router::route"]
            self.assertCountEqual([e[4] for e in graph["edges"]
                                   if e[2] == target and e[3] == "calls"], expected)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

        body = """    route
    queue.each do |route|
      route
      route()
      self.route
      queue.each do |item|
        route
      end
    end
    route
"""
        check(body, [4, 7, 8, 13], first=True)
        check(body.replace("|route|", "|other|"), [4, 6, 7, 8, 10, 13])
        for pattern in ("route", "(route, value)", "*route", "route = fallback", "x; route"):
            check(f"    queue.each do |{pattern}|\n      route\n      route()\n    end\n    route\n",
                  [6, 8])
        check("    queue.each { |route| if queue then route; route() end }\n    route\n",
              [4, 5])

    def test_header_linkage(self):
        for ext, namespace in [("c", ""), ("cpp", ""), ("cpp", "tools")]:
            with self.subTest(ext=ext, namespace=namespace):
                self.check_header_linkage(ext, namespace)

    def check_header_linkage(self, ext, namespace):
        folder = ext + namespace
        caller = f"{folder}/main.{ext}"
        lib = f"{folder}/calc.{ext}"
        other = f"{folder}/other.{ext}"
        header = f"{folder}/ops.h"

        def wrap(code):
            return "namespace tools { " + code + " }" if namespace else code

        name = "tools::rate" if namespace else "rate"
        target = wrap("int rate(void){return 1;}")
        hidden = "static int rate(void){return 2;}"
        decl = wrap("extern int rate(void);")
        src = '#include "ops.h"\nint query(void){return '+name+'() + '+name+'();}'
        self.put("elsewhere/ops.h", decl)
        states = [
            (src, decl, target, hidden, 2),
            (src, decl, '#include "ops.h"\n'+target, hidden, 2),
            (src, decl, '#include "wrong.h"\n'+target, hidden, 0),
            (src, decl, '#include "ops.h"\n'+target.replace("int rate", "double rate"), hidden, 0),
            (src.replace("ops.h", "ops.hpp"), decl, target, hidden, 0),
            (src, None, target, hidden, 0),
            (src, decl.replace("int", "double"), target, hidden, 0),
            (src, decl.replace("void", "int"), target, hidden, 0),
            (src, decl.replace("extern", "static"), target, hidden, 0),
            (src, "#if FEATURE\n"+decl+"\n#endif", target, hidden, 0),
            (src, decl, target, target, 0),
            (src, decl, target, hidden, 2),
            (src.replace("ops.h", "other.h"), decl, target, hidden, 0),
            (src.replace('"ops.h"', '<ops.h>'), decl, target, hidden, 0),
            (src.replace("return ", "return sizeof("+name+"()) + "), decl, target, hidden, 2),
            (src.replace(name+"()", name+"(1)"), decl, target, hidden, 0),
            (src, decl, None, hidden, 0),
            (src, decl.replace("extern ", ""), target, hidden, 2),
            (src.replace('#include "ops.h"', decl), None, target, hidden, 2),
            (src, decl, target, hidden, 2),
        ]
        if namespace:
            states.extend([(src.replace("tools::", "aux::"), decl, target, hidden, 0),
                           (src, decl, target.replace("tools", "aux"), hidden, 0)])
        else:
            states.append((src.replace("query(void)", "query(int (*rate)(void))"),
                           decl, target, hidden, 0))
        for stage, (text, proto, definition, alt, count) in enumerate(states):
            for path, body in [(caller, text), (header, proto), (lib, definition), (other, alt)]:
                if body is None:
                    (self.root / path).unlink(missing_ok=True)
                else:
                    self.put(path, body)
            cli(self.root, "sync" if stage or folder != "c" else "index")
            graph = canonical(self.root)
            symbols = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
            got = [(symbols[x][1], line, *symbols[y]) for path, x, y, kind, line, _ in graph["edges"]
                   if kind == "calls" and path == caller]
            self.assertCountEqual(got, [("query", 2, lib, name)] * count, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_external_linkage_requires_visible_prototype_and_unique_definition(self):
        for ext in ("c", "cpp"):
            with self.subTest(ext=ext):
                self.check_external_linkage(ext)

    def check_external_linkage(self, ext):
        entry = f"{ext}/client.{ext}"
        lib = f"{ext}/math.{ext}"
        alt = f"{ext}/alt.{ext}"
        consumer = """extern int score(int);
int total(int x) { return score(x) + score(3); }
"""
        provider = "int score(int value) { return value; }"
        hidden = "static " + provider
        # The directory also has an unrelated translation unit in the other language.
        self.put(f"{ext}/unused." + ("c" if ext == "cpp" else "cpp"), provider)
        self.put(f"other/alt.{ext}", hidden)
        states = [
            (consumer, provider, hidden, 2),
            (consumer, provider, provider, 0),
            (consumer, "int score(int);\n" + provider, hidden, 2),
            (consumer.replace("int total", "extern int score(int); int total"), provider, hidden, 2),
            (consumer.replace("score(int)", "score(int, ...)"), provider, hidden, 0),
            (consumer, provider, "extern int score(int);\n" + provider, 0),
            (consumer, provider, "static int score(int x);\n" + provider, 0),
            (consumer, provider, hidden, 2),
            (consumer, hidden, hidden, 0),
            (consumer, provider.replace("int value", "char value"), hidden, 0),
            (consumer, provider.replace("int score", "double score"), hidden, 0),
            (consumer, provider[:-1], hidden, 0),
            (consumer, None, hidden, 0),
            (consumer, provider, hidden, 2),
            (consumer.split("\n", 1)[1], provider, hidden, 0),
            (consumer.replace("extern ", "static "), provider, hidden, 0),
            (consumer.replace("score(x)", "score()"), provider, hidden, 1),
            (consumer.replace("int x", "int (*score)(int), int x"), provider, hidden, 0),
            (consumer.replace("return", "int (*score)(int) = 0; return"), provider, hidden, 0),
            (consumer.replace("return", "return sizeof(score(x)) +"), provider, hidden, 2),
            ("#define score(x) 1\n" + consumer, provider, hidden, 0),
            (consumer, "#if FEATURE\n" + provider + "\n#endif", hidden, 0),
            (consumer, provider, None, 2),
            (consumer.replace("extern ", ""), provider, hidden, 2),
        ]
        if ext == "cpp":
            states.extend([
                ("int score(double);\n" + consumer, provider, hidden, 0),
                (consumer.replace("return", "return noexcept(score(x)) +"), provider, hidden, 2),
                (consumer.replace("return", "if constexpr(false) score(x); return"), provider, hidden, 2),
                (consumer.replace("return", "typeid(score(x)); return"), provider, hidden, 2),
                (consumer, "namespace { " + provider + " }", hidden, 0),
                (consumer, 'extern "C" ' + provider, hidden, 0),
                (consumer.replace("score(int)", "score()").replace("score(x)", "score()"),
                 "int score() { return 4; }", hidden, 1),
            ])
        for i, (src, target, decoy, count) in enumerate(states):
            for path, body in [(entry, src), (lib, target), (alt, decoy)]:
                if body is None:
                    (self.root / path).unlink()
                else:
                    self.put(path, body)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[4]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[a][1], line, *sym[b]) for path, a, b, k, line, _ in graph["edges"]
                 if k == "calls" and path == entry and sym[b][0] != entry],
                [("total", 2, lib, "score")] * count, i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_ruby_class_replacement_and_visibility_veto_stale_edges(self):
        src = """module Batch
  class Worker
    def self.start; end
  end
  def self.launch
    Worker.start
  end
end
"""
        self.put("service.rb", src)
        for i, (extra, expected) in enumerate([
            ("", ["calls", "references"]),
            ("::Batch::Worker = replacement", []),
            ("Batch.const_set(:Worker, Class.new)", []),
            ("Batch.send(:remove_const, :Worker)", []),
            ("Batch::Worker.private_class_method :start", ["references"]),
            ("Batch::Worker.define_singleton_method(:start) {}", ["references"]),
            ("Other.const_set(:Worker, Class.new)", ["calls", "references"]),
            ("# Batch.const_set(:Worker, Class.new)", ["calls", "references"]),
        ]):
            with self.subTest(extra=extra):
                self.put("patch.rb", extra or "# no patch")
                cli(self.root, "sync" if i else "index")
                graph = canonical(self.root)
                names = {s[0]: s[4] for s in graph["symbols"]}
                actual = [k for _, a, _, k, _, _ in graph["edges"] if names[a] == "Batch::launch"]
                self.assertCountEqual(actual, expected)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_ruby_scoped_class_and_singleton_evidence_survive_edits(self):
        src = """module Transport
  module Wire; end
end
class Transport::Wire::Packet; end
class SpecialPacket < Transport::Wire::Packet; end
module Service
  class Worker
    def self.start; end
    class << self
      def build(*args); new(*args); end
    end
    def run; end
  end
  def self.execute
    Worker.start
    Worker.start(1)
    Worker.build.run
    Worker.start; Worker.start
  end
end
module Other
  class Worker
    def self.start; end
  end
end
"""
        self.put("shadow.rb", "class Worker\n def self.start; end\nend")
        for i, (body, extra, holds, calls, parent) in enumerate([
            (src, "", True, True, True),
            (src, "class Service::Worker; end", False, False, True),
            (src, "class Transport::Wire::Packet; end", True, True, False),
            (src.replace("class Worker", "class Runner", 1), "", False, False, True),
            (src.replace("Worker", "Runner"), "", True, True, True),
            (src.replace("def self.start", "def start").replace("class << self", "class << other"), "", True, False, True),
            (src.replace("  def self.execute", "  Worker = replacement\n  def self.execute"), "", False, False, True),
            (src.replace("< Transport::Wire::Packet", "< factory()"), "", True, True, False),
            (src.replace("    class << self", "    private_class_method :start, :build; class << self"), "", True, False, True),
            (src, "class ::Service::Worker; end", False, False, True),
            (src, "", True, True, True),
        ]):
            with self.subTest(step=i):
                self.put("scope.rb", body)
                self.put("reopen.rb", extra or "# no other providers")
                cli(self.root, "sync" if i else "index")
                graph = canonical(self.root)
                names = {s[0]: s[4] for s in graph["symbols"]}
                # A replacement constant may itself have a valid variable
                # reference. It must not also bind to the class or method.
                targets = {s[0] for s in graph["symbols"] if s[2] in ("class", "method")}
                actual = [(names[a], k, names[b], n) for path, a, b, k, n, _ in graph["edges"]
                          if path == "scope.rb" and b in targets and k != "contains"
                          and names[a] in ("SpecialPacket", "Service::execute")]
                want = []
                if parent:
                    want.append(("SpecialPacket", "extends", "Transport::Wire::Packet", 5))
                worker = "Service::Runner" if i == 4 else "Service::Worker"
                if holds:
                    want.extend(("Service::execute", "references", worker, n)
                                for n in (15, 16, 17, 18, 18))
                if calls:
                    want.extend(("Service::execute", "calls", worker + "::" + name, n)
                                for name, n in (("start", 15), ("build", 17), ("start", 18), ("start", 18)))
                self.assertCountEqual(actual, want)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_ruby_relative_singleton_uses_only_loaded_constants(self):
        consumer = """require_relative '../lib/store'
def fetch
  Store.load(2)
  Store.load(4)
end
def wrong
  Store.load()
  Alternative.load(3)
end
"""
        provider = """module Store
  def self.load(value)
    value
  end
end
"""
        self.put("app/task.rb", consumer)
        self.put("lib/store.rb", provider)
        self.put("lib/alternate.rb", provider.replace("Store", "Alternative"))
        self.put("lib/decoy.rb", provider)
        self.put("lib/other.rb", "module Store\nend\n")
        for i, (entry, source, expected) in enumerate([
            (consumer, provider, True),
            (consumer.replace("store'", "store.rb'"), provider, True),
            (consumer.replace("require_relative", "require"), provider, False),
            (consumer.replace("../lib/store", "../missing"), provider, False),
            (consumer.replace("'../lib/store'", '"../lib/#{name}"'), provider, False),
            (consumer.replace("require_relative", "loader.require_relative"), provider, False),
            (consumer.replace("require_relative", "if ok then require_relative").replace("store'", "store' end"), provider, False),
            (consumer.replace("def fetch", "require_relative '../lib/other'\ndef fetch"), provider, False),
            (consumer, provider.replace("self.", ""), False),
            (consumer, provider.replace("value)", "a,b)"), False),
            (consumer, provider.replace("end\nend", "end\n  private_class_method :load\nend"), False),
            (consumer, provider[:-4], False),
            (consumer, None, False),
            (consumer, provider, True),
        ]):
            self.put("app/task.rb", entry)
            if source is None:
                (self.root / "lib/store.rb").unlink()
            else:
                self.put("lib/store.rb", source)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[4]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[a][1], line, *sym[b]) for path, a, b, k, line, _ in graph["edges"]
                 if k == "calls" and path == "app/task.rb"],
                [("fetch", n, "lib/store.rb", "Store::load") for n in (3, 4)] if expected else [], i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_ruby(self):
        self.put(
            "example.rb",
            "class Greeter\n  def hello\n    speak\n  end\n  def speak\n    1\n  end\nend\nclass Other\n  def speak\n    2\n  end\nend\n",
        )
        cli(self.root, "index")
        self.assertEqual(
            [x["qualified"] for x in cli(self.root, "callees", "Greeter::hello")],
            ["Greeter::speak"],
        )
        self.assertEqual(cli(self.root, "callers", "Other::speak"), [])

    def test_edit_preserves_identical_symbol_rows(self):
        stable = "export function stay(){ return 1 }\n"
        self.put("a.ts", stable + "export function removeMe(){}")
        self.put("b.ts", stable + "export function alsoRemove(){}")
        cli(self.root, "index")
        with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
            db.executescript("""CREATE TABLE audit(path TEXT);
            CREATE TRIGGER seen_delete AFTER DELETE ON symbols
            WHEN old.name='stay' BEGIN INSERT INTO audit VALUES(old.path); END;""")
        db.close()
        self.put("a.ts", stable + "export function replacement(){stay()}")
        self.put("b.ts", stable + "export function nearby(){}")
        cli(self.root, "sync")
        with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
            self.assertEqual(list(db.execute("SELECT * FROM audit")), [])
            db.execute("INSERT INTO terms(terms,rank) VALUES('integrity-check',1)")
        db.close()
        self.assertFalse(cli(self.root, "query", "removeMe"))
        self.assertFalse(cli(self.root, "query", "alsoRemove"))
        self.assertEqual(
            [x["name"] for x in cli(self.root, "callees", "replacement")], ["stay"]
        )
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_reused_symbols_do_not_survive_bad_input(self):
        for ext in ("ts", "tsx", "js", "jsx"):
            self.put("a." + ext, f"export function previously_{ext}(){{}}")
        cli(self.root, "index")
        for ext in ("ts", "tsx", "js", "jsx"):
            (self.root / ("a." + ext)).write_bytes(b"\xff")
        self.assertEqual(cli(self.root, "sync")["incomplete"], 4)
        self.assertFalse(cli(self.root, "query", "previously"))
        for ext in ("ts", "tsx", "js", "jsx"):
            self.put("a." + ext, f"export function restored_{ext}(){{}}")
        self.assertEqual(cli(self.root, "sync")["incomplete"], 0)
        self.assertEqual(len(cli(self.root, "query", "restored")), 4)
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_export_source(self):
        self.put(
            "inline.ts",
            "/*😀*/ export function red() {} export default function blue() {}\r\n",
        )
        cli(self.root, "index")
        for key, prefix, body in [
            ("red", "/*😀*/ ", "export function red() {}"),
            (
                "blue",
                "/*😀*/ export function red() {} ",
                "export default function blue() {}",
            ),
        ]:
            hit = cli(self.root, "node", key)[0]
            self.assertEqual(hit["body"], body)
            self.assertEqual(hit["body_column"], len(prefix.encode("utf-16-le")) // 2)
            self.assertEqual(hit["column"], hit["body_column"] + body.index("function"))

    def test_precise_source(self):
        self.put(
            "same.ts",
            "/*😀*/ function first() { return 1 } function second() { return 2 }\r\n",
        )
        self.put("long.ts", "function huge() {return '" + ("λ" * 9000) + "'}")
        cli(self.root, "index")
        self.assertEqual(
            cli(self.root, "node", "first")[0]["body"], "function first() { return 1 }"
        )
        self.assertEqual(
            cli(self.root, "node", "second")[0]["body"],
            "function second() { return 2 }",
        )
        clipped = cli(self.root, "node", "huge")[0]["body"]
        self.assertLessEqual(len(clipped.encode()), 12000)
        self.assertTrue(clipped.endswith("[truncated]"))

    def test_rank_and_budget(self):
        self.put("a.ts", "export function read() {}")
        self.put("b.ts", "export function readMore() {} function other(){readMore()}")
        self.put("z.ts", "export function read() {} function caller(){read()}")
        self.put(
            "many.ts", "\\n".join(f"function readItem{i}() {{}}" for i in range(90))
        )
        cli(self.root, "index")
        rows = cli(self.root, "query", "read")
        self.assertEqual(rows[0]["path"], "z.ts")
        self.assertEqual(rows[1]["path"], "a.ts")
        self.assertEqual(rows[0]["matched"], 93)
        self.assertEqual(cli(self.root, "query", "readMo")[0]["name"], "readMore")
        display = sp.check_output([APP, "explore", "read"], cwd=self.root)
        self.assertLessEqual(len(display), 16000)
        self.assertIn(b"73 matches omitted", display)

    def test_language_passes_follow_transaction_not_edits(self):
        self.put("util.ts", "export function helper(){}")
        cli(self.root, "index")
        initial = canonical(self.root)
        for family in ("rust", "blood"):
            for f in (APP.parents[1] / "tests/fixtures" / family / "src").glob("*"):
                if f.is_file():
                    self.put(family + "/src/" + f.name, f.read_text())
        cli(self.root, "sync")
        self.assertEqual(len(cli(self.root, "implementations", "Paint")), 2)
        self.assertTrue(cli(self.root, "needs", "example.total"))
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))
        for f in (self.root / "rust/src").glob("*.rs"):
            f.unlink()
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "implementations", "Paint"))
        self.assertTrue(cli(self.root, "needs", "example.total"))
        for f in (self.root / "blood/src").glob("*.blood"):
            f.unlink()
        cli(self.root, "sync")
        self.assertEqual(initial, canonical(self.root))

    def test_rust_child_alias_scope_is_not_a_file_binding(self):
        self.put("jobs.rs", "pub fn send() {}\n")
        self.put("spare.rs", "pub fn send() {}\n")
        root = "mod jobs;\nmod spare;\npub fn ordinary() { jobs::send(); }\n"
        for i, (body, target) in enumerate([
            ("use spare as jobs; jobs::send();", "spare.rs"),
            ("let _ = jobs::send(); use spare as jobs;", "spare.rs"),
            ("use crate::jobs as tasks; tasks::send();", "jobs.rs"),
            ("use spare as tasks; tasks::send();", "spare.rs"),
            ("use missing as jobs; jobs::send();", None),
            ("use spare as jobs; use spare as jobs; jobs::send();", None),
            ("{ use spare as jobs; jobs::send(); }", None),
            ("#[cfg(any())] use spare as jobs; jobs::send();", None),
            ("jobs::send();", "jobs.rs"),
            ("use spare as jobs; jobs::send();", "spare.rs"),
        ]):
            with self.subTest(body=body):
                self.put("lib.rs", root + "pub fn edited() { " + body + " }\n")
                cli(self.root, "sync" if i else "index")
                graph = canonical(self.root)
                for caller, path in (("ordinary", "jobs.rs"), ("edited", target)):
                    self.assertEqual([x["path"] for x in cli(self.root, "callees", caller)],
                                     [path] if path else [])
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_rust_external_module_requires_visible_function_and_unambiguous_file(self):
        self.put("src/spare.rs", "pub fn send() {}\n")
        self.put("src/jobs.rs", "pub fn send() {}\n")
        call = "pub fn dispatch() { jobs::send(); }\n"
        self.put("src/lib.rs", "mod jobs;\nmod spare;\n" + call)
        for i, (path, body, target) in enumerate([
            ("src/jobs.rs", "pub fn send() {}\n", "src/jobs.rs"),
            ("src/jobs.rs", "fn send() {}\n", None),
            ("src/jobs.rs", "pub(crate) fn send() {}\n", "src/jobs.rs"),
            ("src/jobs/mod.rs", "pub fn send() {}\n", None),
            ("src/jobs.rs", None, "src/jobs/mod.rs"),
            ("src/lib.rs", call, None),
            ("src/lib.rs", '#[path="spare.rs"]\nmod jobs;\n' + call, None),
            ("src/lib.rs", "mod jobs;\n" + call, "src/jobs/mod.rs"),
            ("src/jobs/mod.rs", "#[cfg(any())]\npub fn send() {}\n", None),
            ("src/jobs/mod.rs", "#![cfg(any())]\npub fn send() {}\n", None),
            ("src/jobs/mod.rs", "pub fn send() {}\n", "src/jobs/mod.rs"),
        ]):
            with self.subTest(path=path, body=body):
                if body is None:
                    (self.root / path).unlink()
                else:
                    self.put(path, body)
                cli(self.root, "sync" if i else "index")
                graph = canonical(self.root)
                self.assertEqual([x["path"] for x in cli(self.root, "callees", "dispatch")],
                                 [target] if target else [])
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_rust_receiver_let_order_and_invalidation(self):
        self.put(
            "src/types.rs", "pub struct Other;\nimpl Other { pub fn run(&self) {} }"
        )
        self.put(
            "src/lib.rs",
            """mod types;
use crate::types::Other as Imported;
struct First;
impl First { fn run(&self) {} }
struct Tuple(u32);
impl Tuple { fn run(&self) {} }
struct Named { count: u32 }
impl Named { fn run(&self) {} }
fn both(x: &First) {let x = {x.run(); Imported}; x.run()}
fn before(x: &First) { x.run(); let x = Imported; x.run() }
fn after(x: &First) { let _ = x; let x = Imported; x.run() }
fn unrelated(x: &First) {let _k=1; x.run()}
fn constructor() {let x=Imported; x.run()}
fn tuple_not_unit() {let x=Tuple; x.run()}
fn not_unit() {let x=Named; x.run()}
fn reassign(x: &First) {let x = unknown(); x.run()}
fn nested(x: &First) {{let x = Imported; x.run()}}
fn no_bleed(x: &First) {let x = other; x.run()}
""",
        )
        cli(self.root, "index")

        def targets(name):
            return sorted(x["qualified"] for x in cli(self.root, "callees", name))

        self.assertEqual(targets("before"), ["First::run", "Other::run"])
        self.assertEqual(targets("after"), ["Other::run"])
        self.assertEqual(targets("unrelated"), ["First::run"])
        self.assertEqual(targets("constructor"), ["Other::run"])
        self.assertEqual(targets("both"), ["First::run"])
        for name in ("tuple_not_unit", "not_unit", "reassign", "nested", "no_bleed"):
            self.assertEqual(targets(name), [], name)
        self.put(
            "src/types.rs",
            "pub struct Other(u32);\nimpl Other { pub fn run(&self) {} }",
        )
        cli(self.root, "sync")
        self.assertEqual(targets("after"), [])
        self.assertEqual(targets("before"), ["First::run"])
        updated = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(updated, canonical(self.root))

    def test_rust_trait_bound_is_not_a_concrete_receiver(self):
        self.put(
            "src/lib.rs",
            """trait Read { fn read(&self); }
trait Other {}
fn single<T:Read>(x:&T){x.read()}
fn multi<T:Read+Other>(x:&T){x.read()}
fn unknown<T>(x:&T){x.read()}
fn clause<T>(x:&T) where T:Read {x.read()}
fn not_method<T:Read>(x:&T){x.missing()}
fn same_name<T:Read>(x:&T){let x=other; x.read()}
""",
        )
        cli(self.root, "index")
        for key in ("single", "multi", "unknown", "clause", "not_method", "same_name"):
            actual = [x["qualified"] for x in cli(self.root, "needs", key)]
            self.assertEqual(actual, ["Read::read"] if key == "single" else [], key)
            self.assertFalse(cli(self.root, "callees", key))

    def test_rust_local_type_sites_separate_construction_value_and_call(self):
        self.put("matrix.rs", """struct Part { v: u32 }
struct Boxed { part: Part }
fn handler() {}
fn use_fn(f: fn()) { f() }
fn read(input: &Boxed) -> Option<Part> {
    let _a = Boxed { part: Part { v: 3 } };
    use_fn(handler);
    Some(Part { v: input.part.v })
}
fn shadow(handler: fn()) { use_fn(handler) }
fn local() { let handler = || {}; use_fn(handler) }
fn qualified() { use_fn(other::handler); let _ = other::Part { v: 5 }; }
fn generic<Part>(item: Part) {}
fn nested() { mod m { fn test(b: super::Part){} } }
""")
        cli(self.root, "index")
        data = canonical(self.root)
        def selected(data):
            names = {r[0]:r[4] for r in data["symbols"]}
            return sorted((names[s], k, names[d], n) for _,s,d,k,n,_ in data["edges"]
                          if k in ("references","instantiates","calls") and names.get(d) in ("Boxed","Part","handler"))
        self.assertEqual(selected(data), sorted([
            ("read", "references", "Boxed", 5),
            ("read", "references", "Part", 5),
            ("read", "instantiates", "Boxed", 6),
            ("read", "instantiates", "Part", 6),
            ("read", "references", "handler", 7),
            ("read", "instantiates", "Part", 8),
        ]))
        self.put("matrix.rs", "struct Part {v: u32}\nfn read() { let p = other::Part { v: 2 }; }")
        cli(self.root, "sync")
        changed = canonical(self.root)
        self.assertEqual(selected(changed), [])
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_rust_field_calls_follow_owned_results_and_retarget_after_edits(self):
        src = """struct Config { inner: Host }
struct Host;
struct Channel;
struct Other;
trait Store { fn put(&mut self, key: &str) {} }
impl Host { fn store(&self) -> Channel { Channel } }
impl Channel { fn put(&mut self, key: &str) {} }
impl Other { fn put(&self, key: &str) {} }
fn send(s: &Config) { s.inner.store().put("a"); s.inner.store().put("b"); }
fn first(s: Config) { s.inner.store(); }
fn shadow(s: &Config, alien: &Other) { let s = alien; s.inner.store().put("k"); }
fn generic<Config>(s: &Config) { s.inner.store().put("k"); }
#[cfg(any())]
fn disabled(s: &Config) { s.inner.store().put("k"); }
"""
        for i, (text, host, channel) in enumerate([
            (src, True, "Channel"),
            (src.replace("-> Channel { Channel }", "-> Other { Other }"), True, "Other"),
            (src.replace("-> Channel { Channel }", "-> &Channel { &Channel }"), True, None),
            (src.replace("inner: Host", "other: Host"), False, None),
            (src.replace("store(&self)", "store(&self, n: u32)"), False, None),
            (src.replace("fn store", "async fn store"), True, None),
            ("#![cfg(any())]\n" + src, False, None),
            (src.replace("fn put(&mut self, key:", "fn put(&mut self, n: u32, key:"), True, None),
            (src.replace("struct Host;", "struct Host; impl Store for Host {}"), True, "Channel"),
            (src + "impl Store for Channel {}\n", True, "Channel"),
            (src.replace("trait Store { fn put(&mut self", "trait Store { fn put(&self")
             + "impl Store for Channel {}\n", True, "Store"),
            (src.replace("trait Store { fn put(&mut self", "trait Store { fn put(&self")
             + "impl Store for Channel {}\ntrait Rival { fn put(&self, key: &str) {} }\n"
               "impl Rival for Channel {}\n", True, None),
            (src.replace("fn store", "#[cfg(any())] fn store"), False, None),
            (src, True, "Channel"),
        ]):
            with self.subTest(step=i):
                self.put("lib.rs", text)
                cli(self.root, "sync" if i else "index")
                graph = canonical(self.root)
                names = {s[0]: s[4] for s in graph["symbols"]}
                actual = [(names[a], names[b], n) for _, a, b, k, n, _ in graph["edges"]
                          if k in ("calls", "callback_calls") and names[a] in
                          ("send", "first", "shadow", "generic", "disabled")]
                want = []
                if host:
                    want += [("send", "Host::store", 9)] * 2 + [("first", "Host::store", 10)]
                if channel:
                    want += [("send", channel + "::put", 9)] * 2
                self.assertCountEqual(actual, want)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_rust_variant_construction_requires_the_right_enum_and_scope(self):
        src = """enum Mode { Ready { x: u32 }, Empty }
enum Other { Ready { x: u32 } }
fn build(x: u32) -> Mode { Mode::Ready { x } }
fn pair(x: u32) { let _ = "🚀"; let _ = (Mode::Ready { x }, Mode::Ready { x }); }
fn alt(x: u32) { let _ = Other::Ready { x }; }
fn pattern(v: Mode) { if let Mode::Ready { x } = v {} }
fn shadow(x: u32) { use elsewhere::Mode; let _ = Mode::Ready { x }; }
fn nested(x: u32) { let _ = foreign::Mode::Ready { x }; }
fn hidden<Mode>(x: u32) { let _ = Mode::Ready { x }; }
fn opaque(x: u32) { let _ = Mode::Empty { x }; }
"""
        for i, body in enumerate([src, src.replace("enum Mode", "enum Changed"),
                                  src.replace("Mode::Ready", "Other::Ready", 3), src]):
            self.put("items.rs", body)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            names = {r[0]: r[4] for r in graph["symbols"]}
            got = [(names[s], names[d], n) for _, s, d, k, n, _ in graph["edges"]
                   if k == "instantiates"]
            expected = [("alt", "Other::Ready", 5)]
            if i != 1:
                variant = "Other::Ready" if i == 2 else "Mode::Ready"
                expected += [("build", variant, 3)] + [("pair", variant, 4)] * 2
            self.assertCountEqual(got, expected)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_rust_local_constructor_paths_ignore_patterns_and_shadows(self):
        self.put("types.rs", """struct Ticket { value: u8 }
enum State { Open, Waiting { value: u8 } }
fn show(state: State) {
    if let State::Waiting { value } = state {}
    let _ = State::Open;
    let _ = "🚀"; let _ = Ticket { value: 0 };
}
fn mask() { struct Ticket { value: u8 } let _ = Ticket { value: 4 }; }
fn via_import() { use other::Ticket; let _ = Ticket { value: 2 }; }
mod hidden { fn run() { let _ = Ticket { value: 3 }; } }
""")
        cli(self.root, "index")
        data = canonical(self.root)
        names = {r[0]: r[4] for r in data["symbols"]}
        hits = [(names[s],k,names[d],n) for _,s,d,k,n,_ in data["edges"]
                if k in ("references","instantiates") and names.get(d) in ("Ticket","State","State::Waiting")]
        self.assertIn(("show","references","State",3),hits)
        self.assertIn(("show","instantiates","Ticket",6),hits)
        self.assertFalse([x for x in hits if x[0] != "show" or x[1] == "instantiates" and x[2] != "Ticket"])

    def test_rust_chain_requires_inherent_factory_returning_self(self):
        self.put("open.rs", """struct Device;
impl Device {
  fn build() -> Self { Device }
  fn poll(&self) {}
}
struct Other;
impl Other {
  fn build() -> Device { Device }
  fn poll(&self) {}
}
fn good() { Device::build().poll(); }
fn wrong() { Other::build().poll(); }
fn opaque<Device>() { Device::build().poll(); }
fn foreign() { api::Device::build().poll(); }
fn shadow() { use other::Device; Device::build().poll(); }
""")
        cli(self.root, "index")
        self.assertEqual(sorted(r["qualified"] for r in cli(self.root,"callees","good")), ["Device::build","Device::poll"])
        for name in ("wrong", "opaque", "foreign", "shadow"):
            self.assertFalse([r for r in cli(self.root, "callees", name) if r["name"] == "poll"])
        self.put("open.rs", """struct Device;
impl Device { fn build()->Other { Other } fn poll(&self){} }
struct Other;
fn good() { Device::build().poll(); }
""")
        cli(self.root, "sync")
        self.assertFalse([r for r in cli(self.root, "callees", "good") if r["name"] == "poll"])
        updated = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(updated,canonical(self.root))

    def test_rust_specialized_trait_links_do_not_claim_dispatch(self):
        self.put("service.rs", """trait Emit { fn send(&self); }
struct Out<T>(T);
impl Emit for Out<u16> { fn send(&self){} }
struct Wrap<T>(T);
impl<T> Emit for &mut Wrap<T> { fn send(&self){} }
fn notify(){}
static EVENT: fn() = notify;
""")
        cli(self.root,"index")
        data = canonical(self.root)
        names = {r[0]:r[4] for r in data["symbols"]}
        connections = {(names.get(s),k,names.get(d)) for _,s,d,k,_,_ in data["edges"]
                         if k != "contains"}
        self.assertIn(("Out::send","implements","Emit::send"), connections)
        self.assertIn(("Wrap::send","implements","Emit::send"), connections)
        self.assertIn(("EVENT","references","notify"), connections)
        self.assertFalse([x for x in connections if x[1] == "calls"])
        self.assertFalse([x for x in connections if x[2] == "notify" and x[0] != "EVENT"])

    def test_rust_contracts(self):
        for f in (APP.parents[1] / "tests/fixtures/rust/src").glob("*.rs"):
            self.put("src/" + f.name, f.read_text())
        self.assertEqual(cli(self.root, "index")["incomplete"], 0)

        def names(op, key):
            return sorted(x["qualified"] for x in cli(self.root, op, key))

        self.assertEqual(names("implementations", "Paint"), ["Brush", "Ink"])
        self.assertEqual(
            names("implementations", "Paint::paint"), ["Brush::paint", "Ink::paint"]
        )
        self.assertEqual(names("callees", "apply"), ["Brush::amount", "Brush::paint"])
        self.assertEqual(names("callees", "apply_ink"), ["Ink::paint"])
        self.assertEqual(names("callees", "shadow"), ["Ink::paint"])
        self.assertEqual(names("callees", "render"), [])
        self.assertEqual(
            [x["path"] for x in cli(self.root, "callees", "local")], ["src/lib.rs"]
        )
        self.assertEqual(
            [x["path"] for x in cli(self.root, "callees", "remote")], ["src/painter.rs"]
        )
        for name, expected in [
            ("nested_reader", "painter"),
            ("outer_reader", "lib"),
            ("import_parent", "lib"),
        ]:
            self.assertEqual(
                [x["path"] for x in cli(self.root, "callees", name)],
                [f"src/{expected}.rs"],
                name,
            )
        (self.root / "src/painter.rs").unlink()
        cli(self.root, "sync")
        self.assertEqual(names("implementations", "Paint"), [])
        self.assertEqual(names("callees", "apply_ink"), [])
        self.assertEqual(names("callees", "remote"), [])
        after = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(after, canonical(self.root))

    def test_type_only_imports_are_not_value_bindings(self):
        self.put(
            "real.ts",
            "export class Store { renderDoc() {} }\nexport function helper() {}",
        )
        self.put("barrel.ts", "export type { Store as Widget } from './real';")
        self.put(
            "app.ts",
            """import type{ Store as Remote, helper } from './real';
import { type Widget as Page } from './barrel';
function display(a: Remote) { a.renderDoc() }
function paint(a: Page) { a.renderDoc() }
function invalid() { helper() }
""",
        )
        cli(self.root, "index")
        for key in ["display", "paint"]:
            self.assertEqual(
                [x["qualified"] for x in cli(self.root, "callees", key)],
                ["Store::renderDoc"],
                key,
            )
        self.assertFalse(cli(self.root, "callees", "invalid"))
        (self.root / "real.ts").unlink()
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "paint"))
        after = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(after, canonical(self.root))

    def test_static_class_calls(self):
        self.put(
            "real.ts",
            """export class Engine {
  static send() {}
  close() {}
  start(){ Engine.send() }
  static relay(){ this.send() }
  mismatch(){ this.send() }
  static reverse(){ this.close() }
}""",
        )
        self.put(
            "app.ts",
            """import {Engine as Remote} from "./real";
function invoke(){ Remote.send() }
function adapter(value: Remote, choices: Map<string, number>, cb: (v: number) => string): Remote { Remote.send(); return value }
function nested(options: {v: Remote}, item: Remote){ item.close() }
function destructured({item}: {item: Remote}) { item.close() }
function destructuredStatic({item}: {item: Remote}) { item.send() }
function stale(){ Remote.close() }
function wrong(e: Remote){ e.send() }
function shadow(Remote: unknown){ Remote.send() }
""",
        )
        self.put(
            "other.ts",
            """import type {Engine} from "./real";
function noRuntimeValue(){ Engine.send() }""",
        )
        cli(self.root, "index")
        for key in ["Engine::start", "invoke", "adapter", "Engine::relay"]:
            self.assertEqual(
                [x["qualified"] for x in cli(self.root, "callees", key)],
                ["Engine::send"],
                key,
            )
        for key in [
            "Engine::mismatch",
            "Engine::reverse",
            "wrong",
            "stale",
            "shadow",
            "noRuntimeValue",
            "destructuredStatic",
        ]:
            self.assertFalse(cli(self.root, "callees", key), key)
        self.assertTrue(cli(self.root, "callees", "nested"))
        self.assertEqual(
            [x["qualified"] for x in cli(self.root, "callees", "destructured")],
            ["Engine::close"],
        )
        self.put("real.ts", "export class Engine { send() {} }")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "destructured"))
        self.assertEqual(
            [x["qualified"] for x in cli(self.root, "callees", "destructuredStatic")],
            ["Engine::send"],
        )
        self.assertFalse(cli(self.root, "callees", "invoke"))
        self.assertTrue(cli(self.root, "callees", "wrong"))
        after = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(after, canonical(self.root))

    def test_exact_name_index_keeps_case_distinct(self):
        self.put(
            "a.ts",
            "function scan() {}\nfunction Scan() {}\nfunction lower() {scan()}\nfunction upper() {Scan()}",
        )
        cli(self.root, "index")
        for q, expected in [("scan", "lower"), ("Scan", "upper")]:
            self.assertEqual(
                [x["name"] for x in cli(self.root, "callers", q)], [expected]
            )
            self.assertEqual([x["name"] for x in cli(self.root, "node", q)], [q])

    def test_sibling_and_inaccessible_local(self):
        self.put(
            "lexical.ts",
            """function outer() {
    const api = { lookup: () => lookup() };
    function lookup() {return 1}
    function useLocal() {return lookup()}
    function secret() {return 42}
}
function wrongScope(){ return secret() }
""",
        )
        cli(self.root, "index")
        self.assertEqual(
            [x["qualified"] for x in cli(self.root, "callees", "useLocal")],
            ["outer::lookup"],
        )
        self.assertFalse(cli(self.root, "callees", "wrongScope"))

    def test_scoped_members_do_not_pollute_module_exports(self):
        self.put("real.ts", "export function select(){return 2}")
        self.put(
            "scope.ts",
            """export function createPanel() {
    const panel = {select: () => 3, privateChoice: () => 5};
    return panel;
}
""",
        )
        self.put("barrel.ts", "export * from './real.js'; export * from './scope.js';")
        self.put(
            "consumer.ts",
            """import {select} from './barrel.js';
import * as api from './barrel.js';
export function direct(){return select()}
export function qualified(){return api.select()}""",
        )
        self.put(
            "bad.ts",
            """import {privateChoice} from './scope';
import * as standalone from './scope';
function notPublic(){privateChoice(); standalone.privateChoice()}""",
        )
        cli(self.root, "index")
        for caller in ("direct", "qualified"):
            self.assertEqual(
                [
                    (r["path"], r["qualified"])
                    for r in cli(self.root, "callees", caller)
                ],
                [("real.ts", "select")],
            )
        self.assertFalse(cli(self.root, "callees", "notPublic"))
        self.put("scope.ts", "export function select(){return 3}")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "direct"))
        self.assertFalse(cli(self.root, "callees", "qualified"))
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_sibling_default_does_not_hide_receiver(self):
        self.put("remote.ts", "export class Ledger { post(){} static create(){} }")
        self.put(
            "caller.ts",
            """import {Ledger as Book} from './remote';
enum Mode { Idle, Ready }
function flag(b: Book, mode: Mode = Mode.Ready) { b.post() }
function label(b: Book, op: 'open' | 'close' = 'open') { b.post() }
function opts(b: Book, flags = { first: false, extra: true, }) { b.post() }
function chain(b: Book, body: unknown = Factory.empty().body) { b.post() }
function constructBook(flags = { disabled: false }) { Book.create() }
function withQuote(b: Book, label = "not ), an argument") {b.post()}
function shadow(label = "not ), an argument", Book: unknown) { Book.create() }
function mask(opts = { first: true }, { Book }: any) {Book.create()}
function dynamic(b = Mode.Ready) { b.post() }
function conflict(Book = Factory.empty().body) { Book.create() }
function ambiguous(b: Book | Date, opts = { first:true }) { b.post() }
""",
        )
        cli(self.root, "index")

        def destinations(caller):
            return [
                x["qualified"]
                for x in cli(self.root, "callees", caller)
                if x["path"] == "remote.ts"
            ]

        for caller in ["flag", "label", "opts", "chain", "withQuote"]:
            with self.subTest(caller=caller):
                self.assertEqual(destinations(caller), ["Ledger::post"])
        self.assertEqual(destinations("constructBook"), ["Ledger::create"])
        for caller in ["shadow", "mask", "dynamic", "conflict", "ambiguous"]:
            with self.subTest(caller=caller):
                self.assertFalse(destinations(caller))
        self.put("remote.ts", "export class Ledger { }")
        cli(self.root, "sync")
        self.assertFalse(destinations("chain"))
        self.assertFalse(destinations("constructBook"))
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_receiver_annotation_with_unrelated_defaults_and_comments(self):
        self.put(
            "defaults.ts",
            """class Job { run(){} static active(){} }
class Desk {
  constructor(public job: Job, private flag = false) {}
  open() { this.job.run() }
}
function settings(job: Job, opts: object = {}){job.run()}
function documented(job: Job, /** ), ( and " */ flags?: string){job.run()}
function leading(/* explain, ) */ job: Job){job.run()}
function rest(job: Job, ...flags: string[]){job.run()}
function conflict(Job = {active(){}}){Job.active()}
function shadow(Job = false){Job.active()}
function omitted(job = false){job.run()}
function destructure({Job}: any = {}){Job.active()}
function hidden(job: Job, /* not actually the end ) , */ Job = false){Job.active()}
""",
        )
        cli(self.root, "index")
        for caller in ["Desk::open", "settings", "documented", "leading", "rest"]:
            self.assertEqual(
                [x["qualified"] for x in cli(self.root, "callees", caller)],
                ["Job::run"],
                caller,
            )
        for caller in ("conflict", "shadow", "omitted", "destructure", "hidden"):
            self.assertEqual(cli(self.root, "callees", caller), [], caller)

    def test_explicit_default_identifier_preserves_named_export(self):
        self.put(
            "machine.ts",
            """export class Machine { run(){} static begin(){} }
export default Machine;
""",
        )
        self.put("surface.ts", "export {default as Proxy} from './machine.js';")
        self.put(
            "client.ts",
            """import type Default from './machine';
import {Machine as Named} from './machine';
import {Proxy} from './surface.js';
function useDefault(machine: Default){machine.run()}
function useNamed(machine: Named){machine.run()}
function useAlias(machine: Proxy){machine.run()}
function typeOnly(){Default.begin()}
function value(){Proxy.begin()}
""",
        )
        cli(self.root, "index")

        def outgoing(caller):
            return [x["qualified"] for x in cli(self.root, "callees", caller)]

        for caller in ["useDefault", "useNamed", "useAlias"]:
            self.assertEqual(outgoing(caller), ["Machine::run"], caller)
        self.assertEqual(outgoing("typeOnly"), [])
        self.assertEqual(outgoing("value"), ["Machine::begin"])
        self.put(
            "machine.ts",
            """export class Machine { run(){} static begin(){} }
export default new Machine();
""",
        )
        cli(self.root, "sync")
        self.assertEqual(outgoing("useNamed"), ["Machine::run"])
        for caller in ["useDefault", "useAlias", "value"]:
            self.assertEqual(outgoing(caller), [], caller)

    def test_unions_inside_generic_arguments_do_not_change_the_owner(self):
        self.put("cache.ts", """class Cache<K,V> { fetch(){} }
class Other<T> { fetch(){} }
class Store {
  entries: Cache<string, string | null>
  lookup(){ this.entries.fetch() }
}
function nested(x: Cache<string, Other<number | string> | null>) { x.fetch() }
function competing(x: Cache<string, string> | Other<number>) { x.fetch() }
function outside(x: Cache<string, string | null>[]) { x.fetch() }
""")
        cli(self.root, "index")
        for caller in ("Store::lookup", "nested"):
            self.assertEqual(
                [r["qualified"] for r in cli(self.root, "callees", caller)],
                ["Cache::fetch"], caller,
            )
        for caller in ("competing", "outside"):
            self.assertFalse(cli(self.root, "callees", caller), caller)

    def test_explicit_receiver_precedes_inline_projection_without_losing_callers(self):
        self.put("items.ts", """class Destination { append(){} }
function projected({item}: {item: Destination}) {item.append()}
function direct(item: Destination) {item.append()}
function mixed({a}: {a: Destination}, b: Destination){a.append(); b.append()}
""")
        cli(self.root, "index")
        def callers():
            return [x["name"] for x in cli(self.root,"callers","Destination::append")]
        self.assertEqual(callers(), ["direct", "mixed", "projected"])
        src = self.root / "items.ts"
        src.write_text(src.read_text().replace("a.append(); b.append()", "a.append()"))
        cli(self.root, "sync")
        self.assertEqual(callers(), ["direct", "projected", "mixed"])
        changed = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_constructed_instance_inherits_nearest_nonshadowed_member(self):
        self.put("base.ts", """export class Parent {
  ping(){}
  static build(){}
}
export class Mid extends Parent { ping(){} }
""")
        self.put("use.ts", """import { Mid as Root } from './base'
class Child extends Root {}
class Hidden extends Root { ping = 5 }
class Owner {
  child = new Child()
  call(){ this.child.ping() }
}
function invoke(){ new Child().ping() }
function masked(){ new Hidden().ping() }
function wrong(){ new Child().build() }
""")
        cli(self.root, "index")
        for caller in ("Owner::call", "invoke"):
            self.assertEqual([x["qualified"] for x in cli(self.root, "callees", caller)
                              if x["name"] == "ping"], ["Mid::ping"])
        for caller in ("masked", "wrong"):
            self.assertFalse([x for x in cli(self.root, "callees", caller)
                              if x["name"] in ("ping", "build")])
        self.put("base.ts", "export class Parent { ping(){} }\nexport class Mid extends Parent {}")
        cli(self.root, "sync")
        self.assertIn("Parent::ping", [x["qualified"] for x in cli(self.root, "callees", "invoke")])
        updated = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(updated, canonical(self.root))

    def test_nested_loop_pattern_distinguishes_renames_and_rest(self):
        self.put("loop.ts", """class Channel { flush(){} }
function send(chan: Channel, {mode = true}: {mode?: boolean} = {}) {
  for (const {cfg: {count, ...options}} of entries) {
    chan.flush()
  }
}
function mask(chan: Channel, {mode = true}: {mode?: boolean} = {}) {
  for (const {cfg: {count: chan}} of entries) {
    chan.flush()
  }
}
function rest(chan: Channel, {mode = true}: {mode?: boolean} = {}) {
  for (const {cfg: {count, ...chan}} of entries) {
    chan.flush()
  }
}
""")
        cli(self.root, "index")
        self.assertEqual([x["qualified"] for x in cli(self.root, "callees", "send")], ["Channel::flush"])
        for caller in ("mask", "rest"):
            self.assertFalse(cli(self.root, "callees", caller))

    def test_static_class_is_not_bound_by_disjoint_nested_parameter(self):
        self.put("parse.ts", """class Factory { static make(){} }
class Parser {
  static load({seq, body: {id, data}, meta: {key: k}}: Input) {Factory.make()}
  static mask({body: {id: Factory}}: Input) {Factory.make()}
  static other({body: {id}}: Input) {const Factory = unknown; Factory.make()}
}
""")
        cli(self.root, "index")
        self.assertEqual([x["qualified"] for x in cli(self.root, "callees", "Parser::load")], ["Factory::make"])
        for method in ("mask", "other"):
            self.assertFalse(cli(self.root, "callees", "Parser::"+method))

    def test_flat_this_pattern_resolves_only_bound_instance_fields(self):
        self.put("unit.ts", """class Job { start(){} }
class Owner {
  constructor(private job: Job){}
  direct(){ const {job} = this; job.start() }
  alias(){ const {job: item} = this; item.start() }
  fallback(){ const {job = other} = this; job.start() }
  opaque(){ const {job} = other; job.start() }
  write(){ let {job} = this; job = other; job.start() }
  static wrong(){ const {job} = this; job.start() }
}
""")
        cli(self.root, "index")
        for method in ("direct", "alias"):
            self.assertEqual([x["qualified"] for x in cli(self.root, "callees", "Owner::"+method)], ["Job::start"])
        for method in ("fallback", "opaque", "write", "wrong"):
            self.assertFalse(cli(self.root, "callees", "Owner::"+method))

    def test_explicit_reexport_of_a_named_import_keeps_value_identity(self):
        self.put("ops.ts", "export function read(){}\nexport function write(){}")
        self.put("barrel.ts", """import {read as input, write} from './ops'
export { input as load, write }
""")
        self.put("use.ts", """import {load as receive, write} from './barrel'
function run(){receive(); write()}
""")
        cli(self.root, "index")
        self.assertEqual(sorted(x["qualified"] for x in cli(self.root, "callees", "run")), ["read", "write"])
        self.put("barrel.ts", """import {type read as input, write} from './ops'
export { input as load, type write }
""")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "run"))
        updated = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(updated, canonical(self.root))

    def test_optional_structural_property_retains_its_nominal_owner(self):
        self.put("model.ts", """class Writer { emit(){} }
export type Settings = { output?: Writer; alt?: Writer | Date }
""")
        self.put("use.ts", """import type {Settings} from './model'
class Writer { emit(){} }
function run({output, alt}: Settings) {
  if(output) output.emit()
  if(alt) alt.emit()
}
""")
        cli(self.root, "index")
        self.assertEqual([(x["path"],x["matched"]) for x in cli(self.root, "callees", "run")], [("model.ts",1)])

    def test_projected_indexed_field_needs_its_declaring_module(self):
        self.put("worker.ts", """class Remote { send(){} }
export class Manager { client = new Remote(); static local = new Remote() }
""")
        self.put("types.ts", """import type {Manager as Service} from './worker'
export type Context = {
  client: Service["client"];
  local: Service["local"];
  unknown: Service[keyof Service];
}
""")
        self.put("settings.ts", """import type {Context} from './types'
export type Options = {ctx: Context}
""")
        self.put("host.ts", """import type {Options} from './settings'
class Remote { send(){} }
function run({ctx}: Options){ ctx.client.send() }
function masked({ctx}: Options){ const ctx = other; ctx.client.send() }
function wrong({ctx}: Options){ ctx.local.send(); ctx.unknown.send() }
""")
        cli(self.root, "index")
        self.assertEqual([x["path"] for x in cli(self.root, "callees", "run")], ["worker.ts"])
        for caller in ("wrong", "masked"):
            self.assertFalse(cli(self.root, "callees", caller))
        self.put("worker.ts", "export class Manager { client = factory() }")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "run"))

    def test_cfml_unicode_query_boundaries(self):
        for i, gap in enumerate((" ", "\u200a", "\u200b", "\u2060", "\xa0", "\ufeff", " ")):
            lines = [
                "component {",
                " function readEntries() {",
                '  hello("é🍃"); collect(' + gap + 'queryExecute("SELECT fakeSQL(), #price(/* # */ rate())#", [amount()]));',
                '  queryExecute("SELECT #wrap(' + gap + """QuErYeXeCuTe('select #innerRate(/* # */ arg())#'))#, #tailItem()#");""",
                '  store.' + gap + 'queryExecute("text #item(/* # */ value())#");',
                '  Static::' + gap + 'queryExecute("text #other()#");',
                '  wrap(' + gap + 'queryExecute(sqlText()));',
                '  finish();',
                " }",
                "}",
            ]
            self.put("ledger.cfc", "\r\n".join(lines))
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            owners = {s[0]: s[3] for s in graph["symbols"]}
            expected = {3: ["hello", "collect", "price", "rate", "amount"],
                        4: ["wrap", "innerRate", "arg", "tailItem"],
                        5: ["store.queryExecute", "item", "value"],
                        6: ["Static.queryExecute", "other"],
                        7: ["wrap", "queryExecute", "sqlText"], 8: ["finish"]}
            self.assertCountEqual([(owners.get(a), b, line) for _, a, b, k, line in graph["refs"]
                                   if k == "calls"],
                                  [("readEntries", word, line) for line, words in expected.items()
                                   for word in words], hex(ord(gap)))
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), hex(ord(gap)))

    def test_cfml_identifier_prefix_is_not_a_query_boundary(self):
        prefixes = ["$", "é", "A", "_", "\u200c", "\u2061", "🍃"]
        self.put("prefix.cfc", "component {\n function readEntries() {\n" +
                 "\n".join(f'  {p}queryExecute("value #piece(/* # */ leaf())#");' for p in prefixes) +
                 "\n }\n}")
        cli(self.root, "index")
        graph = canonical(self.root)
        self.assertFalse(any(f[3] for f in graph["files"]))
        self.assertCountEqual([(name, line) for _, _, name, kind, line in graph["refs"]
                               if kind == "calls"], [(name, line) for line, p in enumerate(prefixes, 3)
                                                    for name in (p + "queryExecute", "piece", "leaf")])

    def test_cfml_query_repair_replaces_old_operands_and_preserves_next_method(self):
        def write(argument):
            self.put("panel.cfc", """component {
  function loadRows(){
    queryExecute("SELECT #formatRow(queryExecute('SELECT %s'))#, #totalCount()#");
  }
  function nextPage(){notifyUser();}
}
""" % argument)

        write("#lookup(5)#")
        cli(self.root, "index")
        for expression, expected in (
            ("#outerCall(#lookup('),')#)#", "lookup"),
            ("#outerCall(#label('),')#)#", "label"),
            ("#broken(# FROM data", None),
            ("#outerCall(#lookup('),')#)#", "lookup"),
        ):
            write(expression)
            cli(self.root, "sync")
            graph = canonical(self.root)
            owners = {s[0]: s[3] for s in graph["symbols"]}
            calls = sorted((owners.get(src), name, line)
                           for _, src, name, kind, line in graph["refs"] if kind == "calls")
            self.assertIn(("nextPage", "notifyUser", 5), calls)
            if expected:
                self.assertEqual(calls, sorted([("nextPage", "notifyUser", 5)] +
                    [("loadRows", name, 3) for name in ("formatRow", "outerCall", expected, "totalCount")]))
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_inline_parameter_uses_property_types_not_pattern_keys(self):
        self.put("writer.ts", "export class Stream { write(){} }")
        self.put("use.ts", """import type {Stream as Channel} from './writer'
class ChannelLike {write(){}}
function publish({ a, b: out, keep = true }: {
  a: Channel; b: Channel; keep?: boolean
}) {
  a.write()
  out.write()
}
function shadow<ChannelLike>({a}: {a: ChannelLike}) {a.write()}
function uncertain({a}: {a: Channel | ChannelLike}) {a.write()}
function fallback({a = unknown}: {a: Channel}) {a.write()}
function opaque({a}: {a: Channel} = unknown) {a.write()}
function nested({a:{v}}: {a: {v: Channel}}){ v.write() }
function other(out: Channel, { opts = make(1,2) }: {opts: number}) {
  out.write()
}
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        targets = {s[0]: s[1] for s in graph["symbols"] if s[3] == "write"}
        self.assertEqual(sorted((line, targets[dst]) for path, _, dst, relation, line, _ in graph["edges"]
                                if path == "use.ts" and relation == "calls" and dst in targets),
                         [(6, "writer.ts"), (7, "writer.ts"), (15, "writer.ts")])

    def test_nested_constructor_default_keeps_static_and_instance_dispatch_distinct(self):
        self.put("service.ts", """class Context {}
class Worker {
  constructor(context: Context){}
  static spawn(){}
  execute(){}
  static run(w: Worker = new Worker(new Context())){
    Worker.spawn()
    w.execute()
  }
}
function wrong(w: Worker = new Other(new Context())){w.execute()}
""")
        cli(self.root, "index")
        hits = {row["qualified"] for row in cli(self.root, "callees", "Worker::run")}
        self.assertTrue({"Worker::spawn","Worker::execute"} <= hits, hits)
        self.assertFalse([row for row in cli(self.root, "callees", "wrong") if row["name"]=="execute"])

    def test_dense_leaf_reuses_nonlexical_calls_and_preserves_multiplicity(self):
        for i in range(40):
            self.put(f"c{i}.ts", """import {processPacket} from './lib'
class Task { execute(){} }
function run(t: Task) { t.execute(); processPacket(); processPacket() }
""")
        lib = "class Channel { flush(){} }\nfunction use(c: Channel){c.flush()}\n"
        self.put("lib.ts", lib)
        cli(self.root, "index")
        for declaration, count in [
            ("export function processPacket(){}", 80),
            ("export function sendPacket(){}", 0),
            ("", 0),
            ("export function processPacket(a: number){}", 80),
            ("function processPacket(){}", 0),
        ]:
            with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
                db.execute("""CREATE TRIGGER keep_receiver BEFORE DELETE ON edges
                    WHEN old.path GLOB 'c*.ts' AND old.derived IN (1,3)
                    BEGIN SELECT RAISE(ABORT,'unchanged receiver rewritten'); END""")
                self.put("lib.ts", lib + declaration)
                cli(self.root, "sync")
                db.execute("DROP TRIGGER keep_receiver")
            actual = canonical(self.root)
            calls = [e for e in actual["edges"] if e[3] == "calls"]
            self.assertEqual(sum(e[5] == 4 for e in calls), count)
            self.assertEqual(sum(e[5] == 1 for e in calls), 41)
            cli(self.root, "index")
            self.assertEqual(actual, canonical(self.root))

    def test_dense_leaf_reconsiders_namespaces_factories_and_alias_conflicts(self):
        for i in range(40):
            self.put(f"c{i}.ts", "import * as net from './lib'; function run(){net.openChannel()}")
        self.put("alias.ts", """import {openChannel as connect} from './lib'
function run(){connect()}
""")
        self.put("caller.ts", """import {openChannel} from './lib'
function start(){const c = openChannel(); c.flush()}
""")
        self.put("lib.ts", "export class Channel {flush(){}}")
        cli(self.root, "index")
        decl = "export function openChannel(): Channel {throw 0}"
        for suffix in [decl, decl + "\n" + decl, "", decl, "function openChannel(){}"]:
            self.put("lib.ts", "export class Channel {flush(){}}\n" + suffix)
            cli(self.root, "sync")
            actual = canonical(self.root)
            calls = [e for e in actual["edges"] if e[3] == "calls"]
            self.assertEqual(len(calls), 43 if suffix == decl else 0)
            cli(self.root, "index")
            self.assertEqual(actual, canonical(self.root))

    def test_dense_leaf_retains_type_only_and_namespace_dispatch_without_value_leaks(self):
        for i in range(40):
            self.put(f"c{i}.ts", """import type {Queue} from './api'
import {type hidden, visible} from './api'
import * as net from './api'
import {newPacket} from './lib'
function run(q: Queue){q.flush(); hidden(); visible(); net.visible(); newPacket()}
""")
        self.put("api.ts", "export * from './lib'")
        base = """export class Queue {flush(){}}
export function hidden(){}
export function visible(){}
"""
        self.put("lib.ts", base)
        cli(self.root, "index")
        for extra, expected in [("export function newPacket(){}", 40),
                                ("export function otherPacket(){}", 0), ("", 0)]:
            self.put("lib.ts", base + extra)
            cli(self.root, "sync")
            current = canonical(self.root)
            names = {s[0]: s[3] for s in current["symbols"]}
            targets = [names[e[2]] for e in current["edges"] if e[3] == "calls"]
            self.assertCountEqual(targets, ["flush"] * 40 + ["visible"] * 80 + ["newPacket"] * expected)
            self.assertFalse(any(row[1] in ("Queue", "hidden") for row in current["bindings"]))
            cli(self.root, "index")
            self.assertEqual(current, canonical(self.root))

    def test_dense_leaf_rolls_back_partial_publication_and_retries(self):
        for i in range(40):
            self.put(f"c{i}.ts", "import {submitJob} from './lib'; function run(){submitJob()}")
        lib = "export function stable(){}\n"
        self.put("lib.ts", lib)
        cli(self.root, "index")
        initial = canonical(self.root)
        self.put("lib.ts", lib + "export function submitJob(){}")
        with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
            db.execute("""CREATE TRIGGER stop_job BEFORE INSERT ON edges
                WHEN new.path='c9.ts' AND new.derived=4
                BEGIN SELECT RAISE(ABORT,'interrupted publication'); END""")
            with self.assertRaisesRegex(RuntimeError, "interrupted publication"):
                cli(self.root, "sync")
            self.assertEqual(initial, canonical(self.root))
            db.execute("DROP TRIGGER stop_job")
        cli(self.root, "sync")
        restored = canonical(self.root)
        self.assertEqual(sum(e[5] == 4 for e in restored["edges"]), 40)
        cli(self.root, "index")
        self.assertEqual(restored, canonical(self.root))

    def test_dense_leaf_rechecks_star_ambiguity_and_factory_siblings(self):
        for i in range(40):
            self.put(f"c{i}.ts", "import {dispatchJob} from './barrel'; function run(){dispatchJob()}")
        self.put("barrel.ts", "export * from './lib'; export * from './other'")
        self.put("other.ts", "export function dispatchJob(){}")
        self.put("caller.ts", """import {registerJob} from './lib'
class Queue { flush(){} }
function open(): Queue {throw 0}
function start(){const q = open(); registerJob()
  q.flush()
}
""")
        lib = "export function stable(){}\n"
        self.put("lib.ts", lib)
        cli(self.root, "index")
        for extra in ("dispatchJob", "", "registerJob", ""):
            self.put("lib.ts", lib + (f"export function {extra}(){{}}" if extra else ""))
            cli(self.root, "sync")
            actual = canonical(self.root)
            calls = [e for e in actual["edges"] if e[3] == "calls"]
            imported = [e for e in calls if e[0] != "caller.ts"]
            self.assertEqual(len(imported), 0 if extra == "dispatchJob" else 40)
            flush = next(s[0] for s in actual["symbols"] if s[3] == "flush")
            self.assertEqual(sum(e[2] == flush for e in calls), int(extra != "registerJob"))
            cli(self.root, "index")
            self.assertEqual(actual, canonical(self.root))

    def test_dense_first_and_last_exported_instance_keep_local_calls(self):
        clients = {f"reader{i}.ts" for i in range(40)}
        for path in clients:
            self.put(path, "import {active as queue} from './lib'; function read(){queue.act()}")
        for step, exported in enumerate((False, True, False, True)):
            self.put("lib.ts", "class Queue { act() {} }\n"
                     + ("export " if exported else "")
                     + "const active = new Queue()\nexport function local(){active.act()}")
            cli(self.root, "sync" if step else "index")
            actual = canonical(self.root)
            targets = [s[0] for s in actual["symbols"] if s[3] == "act"]
            self.assertEqual(len(targets), 1)
            callers = [e[0] for e in actual["edges"] if e[2] == targets[0] and e[3] == "calls"]
            self.assertCountEqual(callers, {"lib.ts"} | (clients if exported else set()))
            cli(self.root, "index")
            self.assertEqual(actual, canonical(self.root))

    def test_imported_constant_needs_single_exported_construction(self):
        self.put("lib.ts", """export class Worker { act() {} }
export const defaultWorker = new Worker()
const hidden = new Worker()
""")
        self.put("use.ts", """import {defaultWorker as active, hidden} from './lib'
class Worker { act() {} }
function use(){ active.act() }
function mask(active: any){active.act()}
function unknown(){hidden.act()}
""")
        cli(self.root, "index")
        self.assertEqual([x["path"] for x in cli(self.root, "callees", "use")], ["lib.ts"])
        for name in ("mask", "unknown"):
            self.assertFalse(cli(self.root, "callees", name))
        self.put("lib.ts", "export const defaultWorker = factory()")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "use"))
        changed = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_result_field_requires_unique_instance_evidence(self):
        for module in ("one", "two"):
            self.put(module + ".ts", "export class Stream { write(){} }")
        self.put("use.ts", """import type {Product as Box} from './shapes'
class Channel { write(){} }
class App {
  open(): Box { throw 0 }
  run(){
    const saved = this.open().output
    saved.write()
    this.open().output.write()
    const {output: dest} = this.open()
    dest.write()
    function nested(){ saved.write() }
    function blocked(saved: any){ saved.write() }
    (this.open().output as any).write()
  }
}
class Static {
  static open(): Box { throw 0 }
  static check(){ this.open().output.write() }
}
class Overloaded {
  open(): Channel;
  open(): Box { throw 0 }
  run(){ this.open().output.write() }
}
""")
        for i, (module, declaration, positive) in enumerate([
            ("one", "class Product { constructor(readonly output: Channel){} }", True),
            ("two", "class Product { output: Channel }", True),
            ("two", "class Product { constructor(output: Channel){} }", False),
            ("two", "class Product { static output: Channel }", False),
            ("two", "class Product<Channel = any> { output: Channel }", False),
            ("two", "class Product { output: Channel | Date }", False),
            ("two", "class Product { output: Channel }\nexport interface Product {}", False),
            ("two", "class Product {}", False),
            ("one", "class Product { readonly output: Channel }", True),
        ]):
            with self.subTest(declaration=declaration):
                self.put("shapes.ts", f"import type {{Stream as Channel}} from './{module}'\n"
                         f"export {declaration}\n")
                cli(self.root, "sync" if i else "index")
                graph = canonical(self.root)
                targets = {s[0]: s[1] for s in graph["symbols"] if s[3] == "write"}
                actual = sorted((line, targets[dst]) for path, _, dst, relation, line, _ in graph["edges"]
                                if path == "use.ts" and relation in ("calls", "callback_calls")
                                and dst in targets)
                self.assertEqual(actual, [(n, module + ".ts") for n in (7, 8, 10, 11)] if positive else [])
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_destructured_factory_result_uses_property_declaration_module(self):
        self.put("remote.ts", "export class Stream { write(){} }")
        self.put("shapes.ts", """import type {Stream as Channel} from './remote'
export interface Product { readonly output: Channel; other: string }
export interface Choice { output: Channel | Date }
export interface Param<Channel> { output: Channel }
""")
        self.put("use.ts", """import type {Product as Box, Choice, Param} from './shapes'
class Channel { write(){} }
class App<Message = string> {
  open(): Box { throw 0 }
  select(): Choice { throw 0 }
  generic(): Param<Channel> { throw 0 }
  shadowed<Box>(): Box {throw 0}
  run(){
    const { other, output } = this.open()
    output.write()
    const { output: sink } = this.open()
    sink.write()
    const { output: maybe = fallback } = this.open()
    maybe.write()
    const { output: unknown } = this.select()
    unknown.write()
    const { output: param } = this.generic()
    param.write()
    { const sink = something; sink.write() }
    let { output: mutable } = this.open()
    mutable = fallback
    mutable.write()
    const { output: masked } = this.shadowed()
    masked.write()
    function nested(){ sink.write() }
    function blocked(sink: any){ sink.write() }
  }
}
""")
        cli(self.root, "index")
        def calls():
            graph = canonical(self.root)
            targets = {s[0]: s[1] for s in graph["symbols"] if s[3] == "write"}
            return sorted((line, targets[dst]) for path, _, dst, relation, line, _ in graph["edges"]
                          if path == "use.ts" and relation == "calls" and dst in targets)
        self.assertEqual(calls(), [(10, "remote.ts"), (12, "remote.ts"), (25, "remote.ts")])
        p = self.root / "shapes.ts"
        p.write_text(p.read_text().replace("readonly output: Channel", "readonly output: Date"))
        cli(self.root, "sync")
        self.assertFalse(calls())
        changed = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_guarded_reassignment_needs_all_paths_to_agree(self):
        self.put("service.ts", """export class Worker { act() {} }
export class Other { act() {} }
""")
        self.put("main.ts", """import {Worker as Client, Other} from './service'
class Store {
  constructor(readonly preferred: Client | null, readonly spare: Other | null) {}
  make(): Client {return new Client()}
  choose(){
    let current = this.make()
    if (this.preferred && current !== this.preferred) {
      try { if (shouldSwitch()) current = this.preferred } catch {}
    }
    current.act()
  }
  conflict(){
    let current = this.make()
    if (this.spare) current = this.spare
    current.act()
  }
  unsafe(){
    let current = this.make()
    current = this.preferred
    current.act()
  }
  captured(){
    let current = this.make()
    if (this.preferred) current = this.preferred
    function replace(){current = unknown}
    replace()
    current.act()
  }
  partial(){
    let current = this.make()
    if (this.preferred) current = this.preferred
    ;[current] = other
    current.act()
  }
  wrongBranch(){
    let current = this.make()
    if (this.preferred) {} else current = this.preferred
    current.act()
  }
  switched(){
    let current = this.make()
    if (this.preferred) current = this.preferred
    for (current of items) {}
    current.act()
  }
}
""")
        cli(self.root, "index")
        def actions():
            graph = canonical(self.root)
            targets = {s[0]: s[4] for s in graph["symbols"] if s[3] == "act"}
            return [(line, targets[dst]) for path, _, dst, relation, line, _ in graph["edges"]
                    if path == "main.ts" and relation == "calls" and dst in targets]
        self.assertEqual(actions(), [(10, "Worker::act")])
        p = self.root / "main.ts"
        p.write_text(p.read_text().replace("preferred: Client", "preferred: Other"))
        cli(self.root, "sync")
        self.assertEqual(actions(), [])
        changed = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_module_let_respects_lexical_shadowing_and_retargets_on_sync(self):
        self.put("types.ts", """export class Primary { load() {} }
export class Replica { load() {} }
""")
        consumer = """import type { Primary as Cache, Replica } from './types'
export let store: Cache | undefined;
function read() { store?.load() }
function closure() { return () => store?.load() }
function parameter(store: any) { store.load() }
function local() { const store = other(); store.load() }
function destructured({store}: any) { store.load() }
function shadow() { if (flag) { var store = other() } store.load() }
function caught() { try {} catch (store) { store.load() } }
function loop() { for (const store of xs) { store.load() } }
function capture(store: any) { return () => store.load() }
function later() { store.load(); let store = other() }
function masked() { const {slot: store} = other(); store.load() }
function nested() { const store = other(); return () => store.load() }
function unrelated() { var count = 0; store?.load() }
function maskedVar() { for (var store of xs) {} store.load() }
function childVar() { function inner() { var store = other() } store?.load() }
function extracted() { if (flag) { var {slot: store} = other() } store.load() }
function simple() { if (flag) { var {store: value} = other() } store?.load() }
"""
        for i, (src, owner) in enumerate([
            (consumer, "Primary"),
            (consumer.replace("Cache | undefined", "Replica | null"), "Replica"),
            (consumer.replace("Cache | undefined", "Cache | Replica"), None),
            (consumer.replace("export let store: Cache | undefined;", ""), None),
            (consumer.replace("export let", "let"), "Primary"),
            (consumer + "let store: Replica;\n", None),
            (consumer, "Primary"),
        ]):
            self.put("client.ts", src)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            names = {s[0]: (s[1], s[4]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(line, *names[dst]) for path, _, dst, relation, line, _ in graph["edges"]
                 if path == "client.ts" and relation in ("calls", "callback_calls")
                 and names[dst][1].endswith("::load")],
                [(n, "types.ts", owner + "::load") for n in (3, 4, 15, 17, 19)] if owner else [], i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_namespace_parameter_uses_lexical_type_not_file_namesake(self):
        src = """class Driver { open() {} }
namespace Tasks {
  class Driver { open() {} }
  export function run(d: Driver) {
    d.open(); d.open();
    const later = () => d.open();
    try {} catch (d) { d.open() }
    return later;
  }
  function generic<Driver>(d: Driver) { d.open() }
  function nested(d: Driver) { function hide(d: any) { d.open() } }
}
namespace Logs {
  export interface Sink { open(): void }
  export function send(s: Sink) { s.open() }
}
namespace Other {
  export function start(d: Driver) { d.open() }
}
namespace Logs {
  export function missing(s: Local) { s.open() }
}
namespace Logs {
  class Local { open() {} }
}
namespace Queue {
  class Item { open() {} }
  function schedule(item: Item) { enqueue(() => item.open()) }
}
"""
        for i, declaration in enumerate(["class Driver { open() {} }", "class Driver { static open() {} }",
                                         "class Driver { open() {} }"]):
            self.put("task.ts", src.replace("  class Driver { open() {} }", "  " + declaration))
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            names = {s[0]: s[4] for s in graph["symbols"]}
            self.assertCountEqual(
                [(line, names[dst]) for path, _, dst, relation, line, _ in graph["edges"]
                 if path == "task.ts" and relation == "calls" and names[dst].endswith("::open")],
                [(15, "Logs::Sink::open"), (18, "Driver::open")] +
                ([(n, "Tasks::Driver::open") for n in (5, 5, 6)] if i != 1 else []), i)
            self.assertEqual(
                [(line, relation) for _, _, dst, relation, line, _ in graph["edges"]
                 if names[dst] == "Queue::Item::open" and relation in ("calls", "callback_calls")],
                [(28, "callback_calls")])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_catch_receivers_respect_exception_bindings(self):
        self.put("service.ts", """export class Lease { close(){} }
export class Other { close(){} }
""")
        source = """import {Lease} from './service'
export class Task {
  static run(){
    const token = new Lease()
    try {} catch (error) { token.close() }
    try {} catch { token.close() }
    try {} catch ({code: kind}) { token.close() }
    try {} catch (token) { token.close() }
    try {} catch ({code: token}) { token.close() }
    try {} catch ([token]) { token.close() }
    try {} catch (error) { const token = source(); token.close() }
  }
}
function use(token: Lease) {
  try {} catch (token) { token.close() }
  try {} catch (other) { token.close() }
}
function create() {
  try {} catch (Lease) { const t = new Lease(); t.close() }
  try {} catch (Lease) { new Lease().close() }
  try {} catch (err) { const v = new Lease(); v.close() }
  try {} catch (err) { new Lease().close() }
  try {} catch ({cause: Lease}) { if (ok) { const v = new Lease(); v.close() } }
  const created = new Lease()
  try {} catch (Lease) { created.close() }
}
"""
        for i, binding in enumerate(("error", "token", "error")):
            self.put("task.ts", source.replace("catch (error)", f"catch ({binding})", 1))
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            names = {s[0]: s[4] for s in graph["symbols"]}
            self.assertCountEqual(
                [(line, names[dst]) for path, _, dst, relation, line, _ in graph["edges"]
                 if path == "task.ts" and relation == "calls" and names[dst].endswith("::close")],
                [(n, "Lease::close") for n in ([5] if binding == "error" else []) + [6, 7, 16, 21, 22, 25]])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_arrow_construction_crosses_only_disjoint_loop_bindings(self):
        self.put("items.ts", """class Store { add(){} }
export const visit = (rows: any[]) => {
  const sink = new Store()
  for (const {key, value} of rows) sink.add()
  for (const [k,v] of rows) sink.add()
  for (let i=0; i<rows.length; i++) sink.add()
  for (const {sink} of rows) sink.add()
  for (const [sink] of rows) sink.add()
  for (const {a:sink} of rows) sink.add()
  for (const [v = sink] of rows) sink.add()
}
const mask = (Store: any) => {
  const sink = new Store()
  for (const item of entries) sink.add()
}
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        targets = {s[0] for s in graph["symbols"] if s[4] == "Store::add"}
        self.assertEqual(sorted(line for _, _, dst, relation, line, _ in graph["edges"]
                                if relation == "calls" and dst in targets), [4,5,6])

    def test_parameter_chains_follow_class_fields_and_constructor_properties(self):
        self.put("remote.ts", "export class Stream { write(){} }")
        self.put("schema.ts", """import type {Stream as Output} from './remote'
export class Service {
  channel: Output
  static unrelated: Output
  constructor(readonly io: Output, ordinary: Output) {}
}
export class Generic<Output> { channel: Output }
""")
        self.put("use.ts", """import type {Service as Host, Generic} from './schema'
class Output { write() {} }
function use(host: Host){
  host.channel.write()
  function nested(){ host.io.write() }
  function shadow(host: any){ host.channel.write() }
  host.ordinary.write()
  host.unrelated.write()
  return nested
}
function wrong(host: Generic<Output>){ host.channel.write() }
function masked<Host>(host: Host){ host.channel.write() }
function conflict(host: Host){ {const host = foreign; host.io.write()} }
""")
        cli(self.root, "index")
        def calls():
            graph = canonical(self.root)
            targets = {s[0]: s[1] for s in graph["symbols"] if s[3] == "write"}
            return sorted((line, targets[dst]) for path, _, dst, relation, line, _ in graph["edges"]
                          if path == "use.ts" and relation == "calls" and dst in targets)
        self.assertEqual(calls(), [(4, "remote.ts"), (5, "remote.ts")])
        self.put("remote.ts", "export class Stream { close(){} }")
        cli(self.root, "sync")
        self.assertEqual(calls(), [])
        changed = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_constant_alias_of_an_instance_field_uses_its_owner(self):
        self.put("writer.ts", "export class Stream { write(){} }")
        self.put("sink.ts", """import {Stream as Channel} from './writer'
class Sink {
  constructor(private output: Channel) {}
  send(){ const receiver = this.output; receiver.write() }
  static wrong(){ const receiver = this.output; receiver.write() }
  indirect(){ function other(){ const receiver = this.output; receiver.write() } }
  mutable(){ let receiver = this.output; receiver = foreign; receiver.write() }
  shadow(){ const receiver = this.output; { const receiver = foreign; receiver.write() } }
}
""")
        cli(self.root, "index")
        self.assertEqual([r["qualified"] for r in cli(self.root, "callees", "send")], ["Stream::write"])
        for owner in ("wrong", "other", "indirect", "mutable", "shadow"):
            self.assertFalse(cli(self.root, "callees", owner), owner)
        self.put("writer.ts", "export class Stream { close(){} }")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "send"))
        changed = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_closed_over_factory_evidence_belongs_to_outer_function(self):
        self.put("service.ts", """export class Worker { act() {} }
export function build(): Worker {return new Worker()}
""")
        self.put("task.ts", """import {build} from './service'
function outer(){
  const local = build()
  function run(build: any){local.act()}
  function shadow(local: any){local.act()}
  function mask(){ const local = unknown(); local.act() }
  return run
}
function other(build: any){
  const local = build()
  function blocked(){local.act()}
}
""")
        cli(self.root, "index")
        self.assertEqual([r["qualified"] for r in cli(self.root, "callees", "run")], ["Worker::act"])
        for owner in ("shadow", "mask", "blocked"):
            self.assertEqual(cli(self.root, "callees", owner), [])
        self.put("service.ts", "export function build(){ return null }")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "run"))
        changed = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_awaited_overload_body_and_thenable_are_not_payload_proof(self):
        self.put("app.ts", """class Result { save(){} }
class Deferred { then(){} save(){} }
function open(x: number): Promise<number>
function open(x: string): Promise<Result>
// Do not mistake the implementation signature for the selected overload.
async function open(x: any): Promise<Result> {return new Result()}
async function make(): Promise<Deferred> {return new Deferred()}
async function use(){
  const pending = await make()
  pending.save()
  const item = await open(1)
  item.save()
}
""")
        cli(self.root, "index")
        self.assertEqual(sorted(r["name"] for r in cli(self.root, "callees", "use")), ["make", "open"])

    def test_async_factory_needs_await_and_an_unambiguous_concrete_payload(self):
        self.put("open.ts", """export class Report { save(){} }
export class Other { save(){} }
export async function make(): Promise<Report> {return new Report()}
export async function choose(): Promise<Report | Other> {return new Report()}
export async function generic<Report>(v: Report): Promise<Report> {return v}
""")
        self.put("use.ts", """import {make, choose, generic} from './open'
async function publish(){
  const output = await make()
  output.save()
  const pending = make()
  pending.save()
  const uncertain = await choose()
  uncertain.save()
  const shadow = await generic(null)
  shadow.save()
}
""")
        cli(self.root, "index")
        def saves():
            rows = canonical(self.root)
            targets = {s[0]: s[4] for s in rows["symbols"] if s[3] == "save"}
            return [(line, targets[dst]) for path, _, dst, relation, line, _ in rows["edges"]
                    if path == "use.ts" and relation == "calls" and dst in targets]
        self.assertEqual(saves(), [(4,"Report::save")])
        self.put("open.ts", """export class Report { save(){} }
export interface Channel { save(): void }
export async function make(): Promise<Channel> {return new Report()}
""")
        cli(self.root, "sync")
        self.assertEqual(saves(), [])
        changed = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(changed, canonical(self.root))

    def test_accessor_is_not_a_factory_step(self):
        self.put("accessor.ts", """class Box { send(){} }
class Registry { get current(): Box { return new Box() } }
function load(): Registry { return new Registry() }
function misuse(){
  const item = load().current()
  item.send()
}
""")
        cli(self.root, "index")
        self.assertEqual(
            [r["qualified"] for r in cli(self.root, "callees", "misuse")],
            ["load"],
        )

    def test_one_step_factory_uses_return_type_at_each_declaration(self):
        self.put("items.ts", """export class Bag { pop(){} }
export class Index { clone(): Bag { return new Bag() } }
export function build(): Index { return new Index() }
""")
        self.put("consumer.ts", """import {build} from './items'
class Bag { pop(){} }
function take(){
  const local = build().clone()
  local.pop()
  local.pop()
}
function shadow(build: any){
  const local = build().clone()
  local.pop()
}
function collision(){
  const local = build().clone(); build()
  local.pop()
}
""")
        cli(self.root, "index")
        with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
            rows = db.execute("""SELECT e.line,t.path,t.q FROM edges e
                JOIN symbols t ON e.dst=t.id WHERE e.path='consumer.ts'
                AND e.kind='calls' AND t.name IN ('clone','pop') ORDER BY e.line""")
            self.assertEqual(list(rows), [
                (4, "items.ts", "Index::clone"),
                (5, "items.ts", "Bag::pop"),
                (6, "items.ts", "Bag::pop"),
            ])
        self.put("items.ts", """export class Bag { pop(){} }
export class Index { clone(): Bag | Other { return new Bag() } }
export function build(): Index { return new Index() }
""")
        cli(self.root, "sync")
        self.assertNotIn("Bag::pop", [r["qualified"] for r in cli(self.root, "callees", "take")])
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(synced, canonical(self.root))

    def test_captured_construction_keeps_creation_scope(self):
        self.put("items.ts", "export class Stream<T> { read(){} }")
        self.put("client.ts", """import { Stream as Pipe } from "./items";
class Other { read(){} }
export function install() {
  const x = new Pipe<string>()
  function inner(Pipe: new () => Other){ x.read() }
  function shadow(x: any){ x.read() }
  function local(){ const x = unresolved(); x.read() }
  return inner
}
function injected(Pipe: new () => Other) {
  const x = new Pipe()
  function unsafe(){ x.read() }
}
function rebound() {
  const Pipe = Other
  const x = new Pipe()
  function alsoUnsafe(){ x.read() }
}
""")
        cli(self.root, "index")
        self.assertEqual(
            [r["qualified"] for r in cli(self.root, "callees", "inner")],
            ["Stream::read"],
        )
        for name in ("unsafe", "alsoUnsafe", "shadow", "local"):
            self.assertFalse(cli(self.root, "callees", name), name)
        self.put("items.ts", "export class Stream<T> { write(){} }")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "inner"))
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(synced, canonical(self.root))

    def test_factory_results_across_loops_and_inline_callbacks(self):
        self.put(
            "loops.ts",
            """class Channel { send(){} }
class Decoy { send(){} }
function openPipe(): Channel { return new Channel() }
function route(items: number[]) {
  const pipe = openPipe()
  for (let i=0; i<items.length; ++i) {
    for (const n of items) { pipe.send() }
  }
  items.forEach(() => pipe.send())
}
function shadow(items: Decoy[]) {
  const pipe = openPipe()
  for (const pipe of items) pipe.send()
  for (let pipe=items[0]; pipe; ) { pipe.send(); break }
  items.forEach(pipe => pipe.send())
}
function hidden(items: {pipe: Decoy}[]) {
  const pipe = openPipe()
  for (const {pipe} of items) pipe.send()
}
""",
        )
        cli(self.root, "index")
        with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
            rows = db.execute(
                """SELECT s.q, t.q, e.kind, e.line FROM edges e
                   JOIN symbols s ON s.id=e.src JOIN symbols t ON t.id=e.dst
                   WHERE t.name='send' AND e.kind IN ('calls','callback_calls') ORDER BY e.line"""
            ).fetchall()
        self.assertEqual(rows, [
            ("route", "Channel::send", "calls", 7),
            ("route", "Channel::send", "callback_calls", 9),
        ])

    def test_namespace_type_through_barrel_and_private_member(self):
        api = """export namespace Transport {
  export class Queue { send(){} static open(){} }
  class Internal {send(){}}
  export namespace Mail {export class Inbox { send(){} }}
}
"""
        self.put("api.ts", api)
        self.put("barrel.ts", "export * from './api.js';")
        self.put(
            "client.ts",
            """import type {Transport as Net} from "./barrel";
import type * as Api from "./api";
class Queue { send(){} }
function direct(q: Net.Queue){ q.send() }
function deep(q: Api.Transport.Mail.Inbox){ q.send() }
function hidden(q: Net.Internal){ q.send() }
function wrong(q: Net.Queue){ q.open() }
function noRuntime(){ Net.Queue.open() }
""",
        )
        cli(self.root, "index")
        for caller, target in (
            ("direct", "Transport::Queue::send"),
            ("deep", "Transport::Mail::Inbox::send"),
        ):
            self.assertEqual(
                [
                    (r["path"], r["qualified"])
                    for r in cli(self.root, "callees", caller)
                ],
                [("api.ts", target)],
                caller,
            )
        for caller in ("hidden", "wrong", "noRuntime"):
            self.assertFalse(cli(self.root, "callees", caller), caller)
        self.put(
            "api.ts",
            api.replace("export class Queue", "class Queue").replace(
                "export namespace Mail", "namespace Mail"
            ),
        )
        cli(self.root, "sync")
        for caller in ("direct", "deep"):
            self.assertFalse(cli(self.root, "callees", caller), caller)
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(synced, canonical(self.root))

    def test_default_only_class_is_not_a_named_export(self):
        model = "class Channel { send(){} static open(){} }\nexport default Channel;"
        self.put("model.ts", model)
        self.put("barrel.ts", "export {default as Stream} from './model';")
        self.put(
            "client.ts",
            """import type Pipe from "./model";
import type {Channel} from "./model";
import type {Stream} from "./barrel";
class Editor {
  constructor(private pipe: Pipe) {}
  dispatch(){ this.pipe.send() }
}
function forward(s: Stream) { s.send() }
function hidden(s: Channel) { s.send() }
function noRuntime() { Pipe.open() }
""",
        )
        cli(self.root, "index")
        for caller in ("Editor::dispatch", "forward"):
            self.assertEqual(
                [
                    (r["path"], r["qualified"])
                    for r in cli(self.root, "callees", caller)
                ],
                [("model.ts", "Channel::send")],
                caller,
            )
        for caller in ("hidden", "noRuntime"):
            self.assertFalse(cli(self.root, "callees", caller), caller)
        self.put("model.ts", model.replace("default Channel", "default new Channel()"))
        cli(self.root, "sync")
        for caller in ("Editor::dispatch", "forward"):
            self.assertFalse(cli(self.root, "callees", caller), caller)
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(synced, canonical(self.root))

    def test_namespace_qualified_receiver_type_is_not_a_runtime_import(self):
        self.put(
            "impl.ts",
            """export class Worker {
  run(){return 1}
  static create(){return new Worker()}
}
export function other(){return 2}
class Private { run(){return 3} }
""",
        )
        self.put("barrel.ts", "import * as jobs from './impl.js'; export { jobs };")
        self.put("nested.ts", "export * as tools from './barrel.js';")
        self.put(
            "client.ts",
            """import type * as Local from './impl.js';
import { jobs as pipeline } from './barrel.js';
import type { tools } from './nested.js';
class Worker {run(){return 4}}
class Panel {
  constructor(private work: Local.Worker) {}
  show(){return this.work.run()}
}
function invoke(x: pipeline.Worker){return x.run()}
function deeply(x: tools.jobs.Worker){return x.run()}
function viaType(x: Local.Worker){return x.run()}
function denied(){return Local.other()}
function staticDenied(x: Local.Worker){return x.create()}
function hidden(x: Local.Private){return x.run()}
function absent(x: Other.Worker){return x.run()}
function conflict(x: Local.Worker | Worker){return x.run()}
function runtime(){return pipeline.other()}
""",
        )
        cli(self.root, "index")

        def destinations(name):
            return sorted(
                (x["path"], x["qualified"]) for x in cli(self.root, "callees", name)
            )

        for caller in ("Panel::show", "invoke", "deeply", "viaType"):
            self.assertEqual(destinations(caller), [("impl.ts", "Worker::run")], caller)
        self.assertEqual(destinations("runtime"), [("impl.ts", "other")])
        for caller in ("denied", "staticDenied", "hidden", "absent", "conflict"):
            self.assertEqual(destinations(caller), [], caller)
        self.put("second.ts", "export class Worker {run(){return 5}}")
        self.put("barrel.ts", "import * as jobs from './second.js'; export { jobs };")
        cli(self.root, "sync")
        for caller in ("invoke", "deeply"):
            self.assertEqual(destinations(caller), [("second.ts", "Worker::run")])
        self.assertEqual(destinations("runtime"), [])
        self.assertEqual(destinations("viaType"), [("impl.ts", "Worker::run")])
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_namespace_member_and_module_function_share_name(self):
        self.put(
            "impl.ts",
            """namespace Internal {
    export function paint(){ return helper() }
    function helper(){return 2}
}
export function paint(){ return Internal.paint() }
export namespace PublicApi {
    export function render(){return 7}
    function hidden(){return 8}
}
export function front(){return PublicApi.render()}
function denied(){return PublicApi.hidden()}
function shadow(Internal: any){return Internal.paint()}
""",
        )
        self.put("barrel.ts", "export * from './impl.js';")
        self.put(
            "client.ts",
            """import {paint,render,PublicApi} from './barrel.js';
function usePaint(){return paint()}
function useApi(){return PublicApi.render()}
function notExported(){return render()}
""",
        )
        cli(self.root, "index")

        def outgoing(name):
            return sorted(x["qualified"] for x in cli(self.root, "callees", name))

        self.assertEqual(outgoing("usePaint"), ["paint"])
        self.assertEqual(outgoing("Internal::paint"), ["Internal::helper"])
        self.assertEqual(outgoing("front"), ["PublicApi::render"])
        self.assertEqual(outgoing("useApi"), ["PublicApi::render"])
        for name in ("denied", "shadow", "notExported"):
            self.assertEqual(outgoing(name), [])
        self.assertEqual(
            [x["qualified"] for x in cli(self.root, "callers", "Internal::paint")],
            ["paint"],
        )
        self.put("impl.ts", "namespace Internal {export function paint(){return 3}}")
        cli(self.root, "sync")
        self.assertFalse(outgoing("usePaint"))
        self.assertFalse(outgoing("useApi"))
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_property_is_not_a_recursive_function_binding(self):
        self.put("real.ts", "export function parse(){return 1}")
        self.put(
            "client.ts",
            """import {parse} from './real';
export function createBox(){
   const api={parse:()=>parse()};
   const methods={parse(){return parse()}};
   return {api,methods};
}""",
        )
        cli(self.root, "index")
        for owner in ("api", "methods"):
            self.assertEqual(
                [
                    x["path"]
                    for x in cli(self.root, "callees", f"createBox::{owner}::parse")
                ],
                ["real.ts"],
            )

    def test_nested_namespace_and_type_position_do_not_leak(self):
        self.put(
            "panel.ts",
            """export namespace Group {
    export type Result = number;
    namespace Nested { export function read(){return 1} }
    export function run(){return Nested.read()}
}
function outside(){return Nested.read()}
""",
        )
        self.put(
            "screen.ts",
            """import {Group} from './panel';
function display(): Group.Result {return Group.run()}
function convert(x: Group.Result) {return Group.run()}
function shadow(Group: any): Group.Result {return Group.run()}
function block(){const Group={run:()=>42};return Group.run()}
function invalid(){return Nested.read()}
""",
        )
        cli(self.root, "index")
        for caller, callee in (
            ("display", "Group::run"),
            ("convert", "Group::run"),
            ("Group::run", "Group::Nested::read"),
        ):
            self.assertEqual(
                [x["qualified"] for x in cli(self.root, "callees", caller)], [callee]
            )
        for caller in ("outside", "invalid", "shadow", "block"):
            self.assertFalse(cli(self.root, "callees", caller))

    def test_typed_namespace_requires_value_evidence(self):
        module = """export let actions: typeof Enabled | undefined;
export namespace Enabled {
    export function send() {return 1}
    function hidden() {return 2}
    export function start(){actions=Enabled}
    export function stop(){actions=undefined}
}
export function local(){return actions?.send()}
"""
        self.put("impl.ts", module)
        self.put("barrel.ts", "export * from './impl.js';")
        self.put(
            "client.ts",
            """import {actions as gateway} from './barrel.js';
function use(){return gateway?.send()}
function hiddenCall(){return gateway?.hidden()}
function shadow(gateway: any){return gateway?.send()}
""",
        )
        self.put(
            "types.ts",
            "import type {actions} from './impl'; function erased(){actions?.send()}",
        )
        cli(self.root, "index")
        for caller in ("use", "local"):
            self.assertEqual(
                [x["qualified"] for x in cli(self.root, "callees", caller)],
                ["Enabled::send"],
            )
        for caller in ("hiddenCall", "shadow", "erased"):
            self.assertFalse(cli(self.root, "callees", caller))
        for changed in (
            module.replace("actions=Enabled", ""),
            module + "function override(next: typeof Enabled){actions=next}",
            module.replace("start()", "start(Enabled: any)"),
            module.replace("typeof Enabled", "typeof Enabled | Other"),
        ):
            self.put("impl.ts", changed)
            cli(self.root, "sync")
            self.assertFalse(cli(self.root, "callees", "use"))
        self.put("impl.ts", module)
        cli(self.root, "sync")
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_type_alias_export_and_lexical_precedence(self):
        self.put("lib.ts", "export function build(){return 1}")
        self.put(
            "bridge.ts",
            """import * as tools from './lib'
export import make = tools.build
export function render(){return make()}
""",
        )
        self.put(
            "main.ts",
            """import * as api from './bridge'
import {build} from './lib'
function run(){return api.make()}
function parse({count, id}: api.Options){return api.render()}
function hidden({api}: api.Options){return api.render()}
function outer(){
    function build(){return 2}
    function inner(){
        function build(){return 3}
        return build()
    }
    function sibling(){return build()}
    return inner()
}
function moduleScope(){return build()}
""",
        )
        cli(self.root, "index")
        for caller, callee in [
            ("run", "build"),
            ("render", "build"),
            ("parse", "render"),
            ("outer::inner", "outer::inner::build"),
            ("outer::sibling", "outer::build"),
            ("moduleScope", "build"),
        ]:
            self.assertEqual(
                [x["qualified"] for x in cli(self.root, "callees", caller)],
                [callee],
                caller,
            )
        self.assertFalse(cli(self.root, "callees", "hidden"))
        self.put(
            "bridge.ts",
            "import type * as tools from './lib'; export import make = tools.build",
        )
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "run"))

    def test_namespace_reexports_and_nested_chains(self):
        self.put(
            "api.ts",
            """export function read(){return 1}
export namespace Cache {
    export function flush(){return 2}
    export namespace Pages { export function clear(){return 3} }
    namespace Hidden { export function internal(){return 4} }
    function privateMethod(){return 5}
}
export function local(){return Cache.Pages.clear()}
""",
        )
        self.put(
            "forward.ts", "import * as items from './api'; export { items as library };"
        )
        self.put("barrel.ts", "export * from './forward';")
        self.put(
            "client.ts",
            """import {library as kit} from './barrel'
import * as api from './api'
import * as group from './barrel'
function readItem(){return kit.read()}
function cleanup(){return kit.Cache.Pages.clear()}
function reset(){return api.Cache.flush()}
function chained(){return group.library.Cache.flush()}
function privateMember(){return api.Cache.privateMethod()}
function hidden(){return kit.Cache.Hidden.internal()}
function shadow(kit: any){return kit.read()}
""",
        )
        self.put(
            "erased.ts",
            "import type {library} from './barrel'; function typeOnly(){library.read()}",
        )
        cli(self.root, "index")
        for caller, callee in (
            ("readItem", "read"),
            ("cleanup", "Cache::Pages::clear"),
            ("reset", "Cache::flush"),
            ("chained", "Cache::flush"),
            ("local", "Cache::Pages::clear"),
        ):
            self.assertEqual(
                [x["qualified"] for x in cli(self.root, "callees", caller)],
                [callee],
                caller,
            )
        for caller in ["hidden", "typeOnly", "privateMember", "shadow"]:
            self.assertFalse(cli(self.root, "callees", caller), caller)
        for new in [
            "export type {items as library}",
            "export {type items as library}",
            "/* export {items as library} */",
        ]:
            self.put("forward.ts", "import * as items from './api'; " + new)
            cli(self.root, "sync")
            for caller in ["readItem", "cleanup", "chained"]:
                self.assertFalse(cli(self.root, "callees", caller), caller)
        self.put("forward.ts", "export * as library from './api'")
        cli(self.root, "sync")
        self.assertEqual(
            [x["name"] for x in cli(self.root, "callees", "readItem")], ["read"]
        )
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_namespace_reexport_calls(self):
        self.put("lib.ts", "export function read() {}\nfunction write() {}")
        self.put("index.ts", "export * from './lib.js';")
        self.put(
            "client.ts",
            """import * as api from "./index.js";
function run(){api.read(); api.write()}
function shadow(api: unknown){api.read()}
function nested(){api.other.read()}
""",
        )
        self.put(
            "only.ts",
            """import type * as api from "./index.js";
function invalid(){api.read()}""",
        )
        cli(self.root, "index")
        self.assertEqual(
            [x["name"] for x in cli(self.root, "callees", "run")], ["read"]
        )
        self.assertEqual(
            [x["name"] for x in cli(self.root, "callers", "read")], ["run"]
        )
        self.put("other.ts", "export function read() {}")
        self.put("index.ts", "export * from './lib.js';\nexport * from './other.js';")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "run"))
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_isolated_change_preserves_unrelated_edges(self):
        self.put("a.ts", "function first() { second() } function second() {}")
        cli(self.root, "index")
        with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
            db.execute(
                "CREATE TRIGGER forbid_churn BEFORE DELETE ON edges WHEN old.derived IN (1,4) BEGIN SELECT RAISE(ABORT,'unrelated edge rewritten'); END"
            )
        self.put("solo.ts", "export function local() {return 1}")
        cli(self.root, "sync")
        (self.root / "solo.ts").rename(self.root / "moved.ts")
        cli(self.root, "sync")
        (self.root / "moved.ts").unlink()
        cli(self.root, "sync")
        self.assertEqual(cli(self.root, "callees", "first")[0]["name"], "second")
        before = canonical(self.root)
        with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
            db.execute("DROP TRIGGER forbid_churn")
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_component_sync_does_not_rewrite_unrelated_calls(self):
        self.put("other.ts", "function unrelated(){helper()} function helper(){}")
        self.put(
            "feature/main.ts",
            "import * as app from './barrel'; export function show(){app.draw()}",
        )
        self.put("feature/barrel.ts", "export {draw} from './impl.js';")
        self.put("feature/impl.js", "export function draw() {}")
        cli(self.root, "index")
        for destination in ("impl.ts", "impl.js", None):
            with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
                db.execute(
                    "CREATE TRIGGER keep_other BEFORE DELETE ON edges WHEN old.derived IN (1,4) AND old.path='other.ts' BEGIN SELECT RAISE(ABORT,'unrelated edge rewritten'); END"
                )
            if destination == "impl.ts":
                self.put(
                    "feature/impl.ts",
                    "export function draw(){local()} function local(){}",
                )
            elif destination == "impl.js":
                (self.root / "feature/impl.ts").unlink()
            else:
                (self.root / "feature/impl.js").rename(self.root / "feature/renamed.js")
            cli(self.root, "sync")
            self.assertEqual(
                [x["path"] for x in cli(self.root, "callees", "show")],
                ["feature/" + destination] if destination else [],
            )
            with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
                db.execute("DROP TRIGGER keep_other")
            before = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_component_changes_match_full_rebuild(self):
        self.put("separate.js", "export function external() { return 12 }")
        self.put("src/model.ts", "export class Text { print(){} }")
        self.put("src/transit.ts", "export type { Text as Page } from './model'")
        self.put(
            "src/entry.ts",
            """import type {Page} from './transit';
import { visit } from './child';
export function start(doc:Page) {doc.print();visit()}
""",
        )
        self.put(
            "src/child.ts",
            "import {start} from './entry'; export function visit(){start()}",
        )
        cli(self.root, "index")
        for stage in range(5):
            if stage == 0:
                self.put("src/model.ts", "export class Text { redraw(){} }")
            elif stage == 1:
                self.put("src/model.ts", "export class Text { print(){} }")
                self.put(
                    "src/child.ts",
                    "export function visit(){second()} function second(){}",
                )
            elif stage == 2:
                (self.root / "src/transit.ts").unlink()
            elif stage == 3:
                self.put(
                    "src/transit.ts", "export type { Text as Page } from './model'"
                )
                # Force the global path: the changed group exceeds the fast-path cap.
                for n in range(34):
                    self.put(
                        f"c{n}.ts",
                        "import { start } from './src/entry'; export function outside(){start()}",
                    )
            else:
                (self.root / "src/entry.ts").rename(self.root / "src/moved.ts")
            cli(self.root, "sync")
            expected = ["Text::print", "visit"] if stage in [1, 3, 4] else ["visit"]
            self.assertEqual(
                sorted(x["qualified"] for x in cli(self.root, "callees", "start")),
                expected,
            )
            before = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root), stage)

    def test_retarget_import_after_add_and_remove(self):
        self.put("a.ts", "import { first } from './api'; function run() { first() }")
        self.put("api/index.ts", "export function first() {}")
        cli(self.root, "index")
        for present in [True, False]:
            if present:
                self.put("api.ts", "export function first() {}")
            else:
                (self.root / "api.ts").unlink()
            cli(self.root, "sync")
            self.assertEqual(
                [x["path"] for x in cli(self.root, "callees", "run")],
                ["api.ts" if present else "api/index.ts"],
            )
            before = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_python_value_references_are_not_calls(self):
        def verify(events):
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[2], s[3]) for s in graph["symbols"]}
            got = [(sym[e[1]][2], *sym[e[2]], e[3], e[4]) for e in graph["edges"]
                   if e[3] in ("references", "calls", "callback_calls")]
            self.assertCountEqual(got, events)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

        body = """def grüßen(): pass
class Größe: pass
class Service:
    def connect(self): subscribe(self.handle)
    def handle(self): pass
    def other(self, obj): subscribe(obj.handle)
    def hidden(self):
        self = unknown
        subscribe(self.handle)
def handlers():
    registry = {"c": Größe, "g": grüßen}
def shadow(grüßen): subscribe(grüßen)
@route
def view(): pass
callbacks = [view, view]
"""
        expected = [("connect", "app.py", "method", "handle", "references", 4),
                    ("handlers", "app.py", "class", "Größe", "references", 11),
                    ("handlers", "app.py", "function", "grüßen", "references", 11),
                    ("callbacks", "app.py", "function", "view", "references", 15),
                    ("callbacks", "app.py", "function", "view", "references", 15)]
        self.put("other.py", "def view(): pass\n")
        self.put("app.py", body)
        cli(self.root, "index")
        verify(expected)
        self.put("app.py", body.replace("def handle(self)", "def renamed(self)"))
        cli(self.root, "sync")
        verify(expected[1:])
        self.put("app.py", body.replace("def handlers()", "def handlers(Größe)"))
        cli(self.root, "sync")
        verify(expected[:1] + expected[2:])

    def test_python_value_references_survive_partial_trees_and_repair(self):
        body = """def handler(): pass
def register():
    return [handler]
"""
        self.put("app.py", "from . import\n" + body)
        damaged = cli(self.root, "index")
        self.assertEqual(damaged["incomplete"], 1)
        # An unfinished import can swallow the following declaration. Never
        # fabricate an endpoint. A bounded error leaves both definitions.
        for prefix in ("from . import\n", "", "bad = )\n", "", "from . import\n", ""):
            self.put("app.py", prefix + body)
            self.assertEqual(cli(self.root, "sync")["incomplete"], int(bool(prefix)))
            graph = canonical(self.root)
            sym = {s[0]: s[3] for s in graph["symbols"]}
            self.assertIn("register", sym.values())
            if prefix != "from . import\n":
                self.assertIn("handler", sym.values())
            expected = ([("register", "handler", "references", 3 + bool(prefix))]
                        if "handler" in sym.values() else [])
            self.assertEqual([(sym[e[1]], sym[e[2]], e[3], e[4]) for e in graph["edges"]
                              if e[3] != "contains"], expected)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_php_import_order_and_load_collisions(self):
        self.put("fees.php", "<?php namespace Fees; function sum(){} function tax(){}")
        self.put("call.php", """<?php
use function Fees\\sum as cost, Fees\\tax as levy;
cost(); require_once __DIR__ . '/fees.php'; cost();
require_once __DIR__ . '/fees.php';
function after() { return levy(); }
function firstClass() { return cost(...); }
""")
        self.put("invalid.php", """<?php
require_once __DIR__ . '/fees.php';
use function Fees\\sum as cost;
function cost() { return 7; }
function collide(){return cost();}
""")
        self.put("local.php", """<?php
namespace App;
function f(){ return 1;}
function check(){ return \\App\\f(); }
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual(
            [(*sym[x], *sym[y], line) for _, x, y, kind, line, _ in graph["edges"] if kind == "calls"],
            [("call.php", "call.php", "fees.php", "sum", 3),
             ("call.php", "after", "fees.php", "tax", 5),
             ("local.php", "check", "local.php", "f", 4)])

    def test_php_explicit_function_imports_follow_the_required_namespace(self):
        php = """<?php
require_once __DIR__ . '/amount.php';
use function Rates\\price;
use function Rates\\units as size;
function total() { return price() * size() + price(); }
function read($price) { return $price; }
"""
        provider = """<?php
namespace Rates;
function price() { return 12; }
function units() { return 5; }
"""
        self.put("app/other.php", provider.replace("Rates", "Other"))
        self.put("other/amount.php", provider.replace("Rates", "Distant"))
        for stage, (entry, library, wanted) in enumerate([
            (php, provider, ["price", "units", "price"]),
            (php, None, []),
            (php, provider.replace("Rates", "Updated"), []),
            (php, provider, ["price", "units", "price"]),
            (php.replace("'/amount.php'", "'/other.php'"), provider, []),
            (php.replace("require_once", "if ($maybe) require_once"), provider, []),
            (php, provider.replace("function price() { return 12; }", "if ($maybe) { function price() { return 12; } }"), ["units"]),
            (php, provider, ["price", "units", "price"]),
        ]):
            self.put("app/client.php", entry)
            if library is None:
                (self.root / "app/amount.php").unlink()
            else:
                self.put("app/amount.php", library)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
                [("total", "app/amount.php", name) for name in wanted], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_php_import_authority_and_call_sites(self):
        library = """<?php
namespace App\\Fees;
function charge() { return 7; }
function subtotal() { return 10; }
"""
        self.put("lib/fees.php", library)
        self.put("lib/decoy.php", library.replace("Fees", "Legacy"))
        src = """<?php
namespace Client;
require_once(__DIR__ . '/../lib/fees.php');
require_once __DIR__ . '/../lib/decoy.php';
use function App\\Fees\\{charge as bill, subtotal};
function total() { return BILL() + subtotal(); }
function explicit() { return \\App\\Fees\\charge(); }
function callback() { return bill(...); }
function dynamic($bill) { return $bill(); }
function prop($x) { return $x->bill(); }
"""
        self.put("app/client.php", src)
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
            [("total", "lib/fees.php", "charge"), ("total", "lib/fees.php", "subtotal"),
             ("explicit", "lib/fees.php", "charge")])
        self.put("lib/decoy.php", library)
        cli(self.root, "sync")
        self.assertFalse([e for e in canonical(self.root)["edges"] if e[3] == "calls"])
        self.put("lib/decoy.php", library.replace("Fees", "Legacy"))
        cli(self.root, "sync")
        self.assertEqual(graph, canonical(self.root))

    def test_php_namespace_alias_is_not_a_global_name_search(self):
        self.put("fees.php", "<?php namespace Rates; function cost() { return 1; }")
        head = "<?php\nrequire __DIR__ . '/fees.php';\n"
        use = "use function Rates\\cost as amount;\n"
        call = "function quote() { return amount(); }\n"
        for stage, src in enumerate([
            head + call + use,
            head + use.replace("function ", "") + call,
            head + use + "use function Other\\cost as Amount;\n" + call,
            head.replace("__DIR__", "$dir") + use + call,
            head + use.replace("Rates", "Other") + call,
            head + use + call.replace("amount()", "amount(...)"),
            head + use + call.replace("amount()", "$amount()"),
            head + use + call.replace("amount()", "new amount()"),
            head + use + call,
        ]):
            self.put("client.php", src)
            cli(self.root, "sync" if stage else "index")
            self.assertEqual([x["name"] for x in cli(self.root, "callers", "cost")],
                             ["quote"] if stage == 8 else [], stage)
            graph = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_bash_visible_functions_and_source_edits(self):
        main = """#!/usr/bin/env bash
source ./library/provider.sh
echo_local() { echo main; }
variable_only() { local charge=42; echo "$charge"; }
run() {
  local sum=$(local_total)
  echo_local
  charge
  variable_only
  echo "$sum"
}
"""
        library = "local_total() { echo 13; }\ncharge() { echo provider; }\n"
        self.put("other.sh", "charge() { echo wrong; }\n")
        self.put("shared.sh", ". './library/provider.sh'\n")
        self.put("never.sh", "echo script-executed > BG_NOT_EXECUTED\n")
        for stage, (caller, provider, remote) in enumerate([
            (main, library, ["local_total", "charge"]),
            (main.replace("./library/provider.sh", "./shared.sh"), library, ["local_total", "charge"]),
            (main.replace("source ./library/provider.sh", ""), library, []),
            (main.replace("./library/provider.sh", "$provider"), library, []),
            (main.replace("./library/provider.sh", "../provider.sh"), library, []),
            (main, library.replace("charge", "changed"), ["local_total"]),
            (main, None, []),
            (main, library, ["local_total", "charge"]),
        ]):
            self.put("entry.sh", caller)
            if provider is None:
                (self.root / "library/provider.sh").unlink()
            else:
                self.put("library/provider.sh", provider)
            cli(self.root, "sync" if stage else "index")
            self.assertFalse((self.root / "BG_NOT_EXECUTED").exists())
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
                [("run", "entry.sh", "echo_local"), ("run", "entry.sh", "variable_only")] +
                [("run", "library/provider.sh", name) for name in remote], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_bash_command_positions_and_dynamic_words(self):
        self.put("main.bash", """cost() { echo 3; }
function ask {
  cost
  MODE=dev cost arg
  echo 'cost'
  echo "$cost"
  command cost
  builtin cost
  ./cost
  "$fn"
  cost"$suffix"
  echo "$(cost)"
  # cost
  inner() { cost; }
}
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: s[3] for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[x], sym[y], line) for _, x, y, kind, line, _ in graph["edges"] if kind == "calls"],
            [("ask", "cost", line) for line in (3, 4, 12)])

    def test_bash_load_boundaries_and_repair(self):
        main = "source ./fees.sh\nquote() { price; price; }\n"
        lib = "price() { echo 7; }\n"
        self.put("other.sh", lib)
        self.put("other.tcl", "proc price {} {return 1}\n")
        for stage, (app, provider, count) in enumerate([
            (main, lib, 2),
            (main.replace("./fees", "fees"), lib, 0),  # PATH-dependent
            ("cd subdir\n" + main, lib, 0),
            (main.replace("fees.sh", "fees.sh &"), lib, 0),
            (main.replace("source ./fees.sh", "if ok; then source ./fees.sh; fi"), lib, 0),
            (main + "source ./other.sh\n", lib, 0),
            (main.replace("fees.sh", "other.tcl"), lib, 0),
            (main + "unset -f price\n", lib, 0),
            (main, lib[:-2], 0),
            (main, lib, 2),
        ]):
            self.put("app.sh", app)
            self.put("fees.sh", provider)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x], sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
                [(("app.sh", "quote"), ("fees.sh", "price"))] * count, stage)
            self.assertEqual([r[0] for r in graph["files"] if r[3]],
                             ["fees.sh"] if stage == 8 else [], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_r_script_calls_cannot_bind_to_later_assignments(self):
        for i, body in enumerate([
            "abs(-2); abs <- function(x) x; abs(-3)",
            "abs(-2)\nabs <- function(x) x\nabs(-3)",
            "abs <- function(x) x; abs(-3)",
        ]):
            self.put("script.R", body + "\n")
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {r[0]: r[4] for r in graph["symbols"]}
            self.assertEqual([(sym[a], sym[b], line) for _, a, b, k, line, _ in
                              graph["edges"] if k == "calls"],
                             [("script.R", "abs", 3 if i == 1 else 1)], i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_r_environment_paths_and_members_follow_sync(self):
        tree = Path(__file__).parent / "fixtures/r"
        entry = (tree / "entry.R").read_text()
        provider = (tree / "lib/billing.R").read_text()
        self.put("backup.R", (tree / "backup.R").read_text())
        self.put("billing.R", provider)
        for i, contents in enumerate([provider, provider.replace("tax <-", "other <-"),
                                      None, provider, provider + "total <- 4\n", provider,
                                      provider + "bad <- function(\n", provider]):
            if contents is None:
                (self.root / "lib/billing.R").unlink()
            else:
                self.put("lib/billing.R", contents)
            self.put("entry.R", entry.replace("lib/billing.R", "backup.R") if i == 3 else entry)
            state = cli(self.root, "sync" if i else "index")
            self.assertEqual(state["incomplete"], int(i == 6), i)
            graph = canonical(self.root)
            self.assertEqual([r[0] for r in graph["files"] if r[3]],
                             ["lib/billing.R"] if i == 6 else [])
            sym = {r[0]: (r[1], r[4], r[5]) for r in graph["symbols"]}
            expected = [("fallback", 7, "backup.R", "tax", 1),
                        ("shadow", 10, "backup.R", "total", 2)]
            path = "backup.R" if i == 3 else "lib/billing.R"
            if i not in (2, 4, 6):
                expected += [("duplicate", 6, path, "total", 2)] * 2
                if i != 1:
                    expected.append(("charge", 5, path, "tax", 1))
            self.assertCountEqual([(sym[a][1], line, *sym[b]) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_r_source_requires_a_stable_explicit_environment(self):
        self.put("tools.R", "cost <- function() 3\n")
        self.put("nested/tools.R", "cost <- function() 5\n")
        prefix = "fees <- new.env()\n"
        load = "sys.source('tools.R', envir = fees)\n"
        for i, setup in enumerate([
            prefix + load, load + prefix, prefix + load + load, prefix + load + prefix,
            prefix + load + "fees$cost <- function() 42\n",
            prefix + load + "rm(cost, envir=fees)\n",
            prefix + load.replace("'tools.R'", "path"),
            prefix + load.replace("tools.R", "../tools.R"),
            prefix + load.replace("sys.source", "other::sys.source"),
            prefix + load.replace("envir", "wrong"),
            prefix + load + "sys.source <- function(...) NULL\n",
            prefix + load.replace(", envir = fees", ""),
            prefix + load.replace("envir = ", ""),
        ]):
            self.put("nested/use.R", setup + "apply_cost <- function() fees$cost()\n")
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
            self.assertEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in
                              graph["edges"] if k == "calls"],
                             [("apply_cost", "tools.R", "cost")] if i in (0, 10, 12) else [], i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_solidity_partial_trees_and_shadowed_state_do_not_bind(self):
        provider = "library Rates { function fee() internal pure returns (uint) { return 7; } }"
        caller = """import {Rates} from "./Rates.sol";
interface IX { function fee() external view returns (uint); }
contract Trial {
    function valid() external pure returns (uint) { return Rates.fee(); }
}
contract WithState {
    IX Rates;
    function shadow() external view returns (uint) { return Rates.fee(); }
}
"""
        for i, bad in enumerate([None, "Rates.sol", "User.sol", None]):
            for name, text in [("Rates.sol", provider), ("User.sol", caller)]:
                self.put(name, text.replace("return ", "return ( ") if name == bad else text)
            summary = cli(self.root, "sync" if i else "index")
            self.assertEqual(summary["incomplete"], int(bool(bad)), i)
            graph = canonical(self.root)
            self.assertEqual([r[0] for r in graph["files"] if r[3]], [bad] if bad else [])
            names = {r[0]: r[4] for r in graph["symbols"]}
            self.assertIn("Rates::fee", names.values())
            self.assertCountEqual([(names[a], names[b]) for _, a, b, k, _, _ in
                                   graph["edges"] if k == "calls"],
                                  [] if bad else [("Trial::valid", "Rates::fee")], i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_solidity_library_and_interface_imports_follow_sync(self):
        tree = Path(__file__).parent / "fixtures/solidity"
        caller = (tree / "shop/Cart.sol").read_text()
        provider = (tree / "lib/Rates.sol").read_text()
        self.put("other/Rates.sol", provider)
        for stage, source in enumerate([
            provider, provider.replace("fee() internal", "fee() private"),
            provider.replace("library Rates", "library Different"),
            None, provider, provider, provider,
        ]):
            if source is None:
                (self.root / "lib/Rates.sol").unlink()
            else:
                self.put("lib/Rates.sol", source)
            self.put("shop/Cart.sol", caller.replace("../lib/", "../other/") if stage == 4 else
                     caller.replace("Rates as Charges", "Rates as Pay") if stage == 5 else caller)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[4], r[5]) for r in graph["symbols"]}
            path = "other/Rates.sol" if stage == 4 else "lib/Rates.sol"
            expected = [("Cart::indirect", 19, "shop/Cart.sol", "IFees::fee", 6),
                        ("Cart::result", 23, "shop/Cart.sol", "IFees::fee", 6)]
            if stage != 3:
                expected.append(("Cart::base", 16, path, "Units::base", 5))
            if stage in (0, 1, 4, 6):
                expected += [("Cart::total", 10, path, "Rates::extra", 10),
                             ("Cart::total", 10, path, "Rates::fee", 8)]
            if stage in (0, 4, 6):
                expected += [("Cart::twice", 13, path, "Rates::fee", 9)] * 2
            self.assertCountEqual([(sym[a][1], line, *sym[b]) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_solidity_ambiguous_imports_overloads_and_local_shadows(self):
        rates = """library Rates {
    function fee(uint n) internal pure returns (uint) { return n; }
    function fee(bytes32 n) internal pure returns (uint) { return 9; }
    function tax() internal pure returns (uint) { return 2; }
}
"""
        self.put("Rates.sol", rates)
        self.put("alt/Rates.sol", rates)
        body = """contract Audit {
    function only() public pure returns (uint) { return Rates.tax(); }
    function value() public pure { Rates.tax; }
    function args() public pure returns (uint) { return Rates.tax(1); }
    function ambiguous() public pure returns (uint) { return Rates.fee(5); }
    function local() public pure returns (uint) { uint Rates = 1; return Rates.tax(); }
}
"""
        for i, imports in enumerate([
            'import {Rates} from "./Rates.sol";', '',
            'import {Rates} from "./Rates.sol"; import {Rates} from "./alt/Rates.sol";',
            'import {Rates} from "../Rates.sol";', 'import {Rates} from "Rates.sol";',
            'import {Rates} from "./Rates.sol";',
        ]):
            self.put("Audit.sol", imports + "\n" + body)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
            self.assertEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in graph["edges"] if k == "calls"],
                             [("Audit::only", "Rates.sol", "Rates::tax")] if i in (0, 5) else [], i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_dotnet_escaped_bindings_still_shadow_type_names(self):
        tree = Path(__file__).parent / "fixtures/dotnet"
        for name in ("Rates.cs", "Hidden.cs", "Rates.vb", "Hidden.vb"):
            self.put(name, (tree / name).read_text())
        cli(self.root, "index")
        graph = canonical(self.root)
        self.assertFalse(any(f[3] for f in graph["files"]))
        self.assertFalse([e for e in graph["edges"] if e[3] == "calls"])

    def test_dotnet_razor_embedded_methods_keep_component_ownership(self):
        self.put("Cart.razor", "@code { public int Get() { return Rates.Fee(); } }\n")
        self.put("Order.cshtml", "@functions { public int Get() { return Rates.Fee(); } }\n")
        cli(self.root, "index")
        graph = canonical(self.root)
        self.assertFalse(any(f[3] for f in graph["files"]))
        self.assertCountEqual([r[4] for r in graph["symbols"] if r[2] == "method"],
                              ["Cart::Get", "Order::Get"])
        self.assertFalse([r for r in graph["refs"] if r[3].startswith("net_")])

    def test_dotnet_static_members_share_namespace_not_language_or_directory(self):
        tree = Path(__file__).parent / "fixtures/dotnet"
        for ext in ("cs", "vb"):
            for name in ("Cart", "Rates"):
                self.put(f"{name}.{ext}", (tree / f"{name}.{ext}").read_text())
            self.put(f"sub/Rates.{ext}", (tree / f"Rates.{ext}").read_text())
        for stage in range(7):
            for ext in ("cs", "vb"):
                provider = (tree / f"Rates.{ext}").read_text()
                if stage == 1:
                    provider = provider.replace("public static int Fee", "private static int Fee")
                    provider = provider.replace("Public Function Fee", "Private Function Fee")
                elif stage == 2:
                    provider = provider.replace("Billing", "Different")
                elif stage == 3:
                    provider = provider.replace("Fee()", "fee()")
                elif stage == 4:
                    self.put(f"Conflict.{ext}", provider.replace("Tax", "Other"))
                elif stage == 5:
                    (self.root / f"Conflict.{ext}").unlink()
                    provider = provider.replace("Fee()", "Fee(int x)" if ext == "cs" else
                                                "Fee(ByVal x As Integer)")
                self.put(f"Rates.{ext}", provider)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
            expected = []
            for ext, total, twice in [("cs", 3, 4), ("vb", 4, 7)]:
                if stage in (2, 4):
                    continue
                def call(owner, name, line):
                    return (f"Cart.{ext}", "Billing::Cart::" + owner,
                            f"Rates.{ext}", "Billing::Rates::" + name, line)
                expected.append(call("Total", "Tax", total))
                if stage in (0, 6) or (stage == 3 and ext == "vb"):
                    name = "fee" if stage == 3 else "Fee"
                    expected.append(call("Total", name, total))
                    expected += [call("Twice", name, twice)] * 2
            self.assertCountEqual([(*sym[a], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_dotnet_receiver_shadowing_alias_and_instance_block_static_binding(self):
        self.put("Store.cs", """public class Store {
    public static int Read() => 3;
    public int Open() => 2;
}""")
        self.put("Api.cs", """public class Api {
    public static int Good() => Store.Read();
    public static int Wrong() => Store.Open();
    public static int Local() { var Store = new Other(); return Store.Read(); }
    public static int WrongCase() => store.Read();
}""")
        self.put("Alias.cs", "using Store = Other; public class Alias { public int Get() => Store.Read(); }")
        self.put("Field.cs", "public class Field { Other Store; public int Get() => Store.Read(); }")
        self.put("Main.vb", """Public Module Main
    Public Function Read() As Integer
        Dim Store As Other
        Return Store.Read()
    End Function
End Module
""")
        self.put("Store.vb", """Public Module Store
    Public Function Read() As Integer
        Return 7
    End Function
End Module
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
        self.assertEqual([(sym[a], sym[b]) for _, a, b, k, _, _ in graph["edges"] if k == "calls"],
                         [(("Api.cs", "Api::Good"), ("Store.cs", "Store::Read"))])

    def test_pascal_mode_objfpc_unit_visibility(self):
        tree = Path(__file__).parent / "fixtures/pascal/mode"
        rates = (tree / "rates.pas").read_text()
        orders = (tree / "orders.pas").read_text()
        self.put("other.pas", rates.replace("unit rates;", "unit other;"))
        for stage, source in enumerate([
            rates, rates.replace("function Fee(): Integer;", "", 1),
            rates.replace("{$mode objfpc}", "{$mode objfpc}\n{$ifdef ACTIVE}\n{$endif}"),
            rates.replace("{$mode objfpc}", "{$mode objfpcX}"),
            rates.replace("{$mode objfpc}", "{$mode  ObjFPC }"), rates, rates,
        ]):
            self.put("rates.pas", source)
            self.put("orders.pas", orders.replace("uses rates;", "uses other;") if stage == 5 else orders)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = []
            if stage in (0, 1, 4, 6):
                expected.append(("Total", "rates.pas", "Tax", 10))
            if stage in (0, 4, 6):
                expected.append(("Total", "rates.pas", "Fee", 10))
                expected += [("Pair", "rates.pas", "Fee", 14)] * 2
            self.assertCountEqual([(sym[a][1], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_erlang_remote_calls_follow_module_exports_and_exact_arity(self):
        tree = Path(__file__).parent / "fixtures/erlang"
        provider = (tree / "rates.erl").read_text()
        self.put("cart.erl", (tree / "cart.erl").read_text())
        self.put("other.erl", provider.replace("rates", "other"))
        for stage, source in enumerate([
            provider, provider.replace("fee/1, ", ""), provider.replace("rates", "renamed"),
            None, provider, provider, provider,
        ]):
            if source is None:
                (self.root / "rates.erl").unlink()
            else:
                self.put("rates.erl", source)
            if stage == 5:
                self.put("alt/rates.erl", "-module(rates).\n-export([x/0]).\nx() -> 9.\n")
            if stage == 6:
                (self.root / "alt/rates.erl").unlink()
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
            expected = [("cart::price/1", "cart.erl", "cart::fee/0", 5)]
            if stage in (0, 1, 4, 6):
                expected += [("cart::price/1", "rates.erl", "rates::fee/2", 5),
                             ("cart::price/1", "rates.erl", "rates::tax/1", 5)]
            if stage in (0, 4, 6):
                expected += [("cart::twice/1", "rates.erl", "rates::fee/1", 6)] * 2
            self.assertCountEqual([(sym[a][1], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_erlang_reject_private_ambiguous_and_noncall_targets(self):
        self.put("a.erl", "-module(a).\n-export([f/1]).\nf(N) -> N.\ng() -> ok.\n")
        self.put("b.erl", "-module(b).\n-export([f/1]).\nf(N) -> N.\n")
        self.put("c.erl", """-module(c).
-import(a, [f/1]).
-import(b, [f/1]).
run() -> {f(2), a:f(), a:g(), fun a:f/1, unknown:f(1)}.
""")
        cli(self.root, "index")
        self.assertFalse([e for e in canonical(self.root)["edges"] if e[3] == "calls"])

    def test_fsharp_ordered_bindings_pipes_and_visibility(self):
        tree = Path(__file__).parent / "fixtures/fsharp"
        provider = (tree / "Fees.fs").read_text()
        self.put("Cart.fs", (tree / "Cart.fs").read_text())
        self.put("R.fs", "module R\nlet fee x = x - 20\n")
        self.put("Other.fs", "module Other\nlet fee x = x + 5\n")
        for stage, source in enumerate([
            provider, provider.replace("let fee", "let private fee"),
            provider.replace("Billing.Fees", "Renamed"), provider + "let invalid = (\n",
            None, provider, provider,
        ]):
            if source is None:
                (self.root / "Fees.fs").unlink()
            else:
                self.put("Fees.fs", source)
            cart = (tree / "Cart.fs").read_text()
            self.put("Cart.fs", cart.replace("R = Billing.Fees", "R = Other") if stage == 5 else cart)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertEqual([f[0] for f in graph["files"] if f[3]], ["Fees.fs"] if stage == 3 else [])
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = [("local", "Cart.fs", "baseRate", 5), ("total", "Cart.fs", "baseRate", 6)]
            expected += [("twice", "Cart.fs", "baseRate", 7)] * 2
            if stage not in (3, 4):
                expected.append(("fee", "Fees.fs", "offset", 3))
            if stage in (0, 1, 5, 6):
                expected += [("total", "Fees.fs", "tax", 6), ("total", "Fees.fs", "combine", 6)]
            if stage in (0, 5, 6):
                expected.append(("baseRate", "Other.fs" if stage == 5 else "Fees.fs", "fee", 4))
            self.assertCountEqual([(sym[a][1], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_fsharp_duplicate_modules_partial_application_and_value_reads(self):
        fees = "module Prices\nlet price a b = a + b\nlet private hidden () = 8\n"
        self.put("Prices.fs", fees)
        self.put("Orders.fs", """module Orders
open Prices
let run x = price 1 x
let wrong () = Prices.hidden ()
let partial x = price x
let value = Prices.price
let callback f = List.map (fun price -> price 1 4) f
let forward x = x |> price 3
let price a b = a - b
let local x = price x 1
""")
        for stage, duplicate in enumerate([False, True, False]):
            self.put("alt/Prices.fs", fees if duplicate else fees.replace("Prices", "Other"))
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = [("local", "Orders.fs", "price")]
            if not duplicate:
                expected += [("run", "Prices.fs", "price"), ("forward", "Prices.fs", "price")]
            self.assertCountEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_haskell_qualified_exports_and_shadowing(self):
        tree = Path(__file__).parent / "fixtures/haskell"
        source = (tree / "Billing/Rates.hs").read_text()
        provider = "Billing/Rates.hs"
        self.put("Cart.hs", (tree / "Cart.hs").read_text())
        self.put("Decoy.hs", source.replace("Billing.Rates", "Decoy"))
        for stage, rates in enumerate([
            source, source.replace("fee, combine", "combine"),
            source.replace("Billing.Rates", "Renamed"), source + "oops x = (\n",
            None, source,
        ]):
            if rates is None:
                (self.root / provider).unlink()
            else:
                self.put(provider, rates)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertEqual([f[0] for f in graph["files"] if f[3]], [provider] if stage == 3 else [])
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = [("twice", "Cart.hs", "base", 7)] * 2
            expected += [("total", "Cart.hs", "base", 6), ("fee", "Decoy.hs", "offset", 4)]
            if stage not in (3, 4):
                expected.append(("fee", provider, "offset", 4))
            if stage in (0, 1, 5):
                expected += [("total", provider, "tax", 6), ("total", provider, "combine", 6)]
            if stage in (0, 5):
                expected += [("base", provider, "fee", 5), ("closures", provider, "fee", 13)]
            self.assertCountEqual([(sym[a][1], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_haskell_visibility_conflicts_before_application(self):
        rates = "module Rates where\nfee x = x + 1\ntax x = x + 3\n"
        self.put("Rates.hs", rates)
        self.put("Other.hs", "module Other where\nfee x y = x + y\n")
        self.put("Main.hs", """module Client where
import Rates hiding (tax)
import Other
import qualified Rates as R (fee)
bad x = tax x + R.tax x + Other.tax x
good x = R.fee x
unqualified x = fee x
stored = R.fee
""")
        for stage, duplicate in enumerate([False, True, False]):
            self.put("vendor/Rates.hs", rates if duplicate else rates.replace("Rates", "Archive"))
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            self.assertCountEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in
                                   graph["edges"] if k == "calls"],
                                  [] if duplicate else [("good", "Rates.hs", "fee")])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_julia_module_include_and_shadowing(self):
        tree = Path(__file__).parent / "fixtures/julia"
        rates = (tree / "lib/fees.jl").read_text()
        cart = (tree / "cart.jl").read_text()
        alt, lib = "alt/fees.jl", "lib/fees.jl"
        self.put(alt, (tree / alt).read_text())
        for stage, source in enumerate([
            rates, rates, rates.replace("module Rates", "module Other"),
            rates[:-5], None, rates, rates,
        ]):
            text = cart
            if stage == 1:
                text = text.replace(lib, alt)
            if stage == 5:
                text = text.replace("using .Rates", 'include("alt/fees.jl")\nusing .Rates')
            self.put("cart.jl", text)
            if source is None:
                (self.root / lib).unlink()
            else:
                self.put(lib, source)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertEqual([f[0] for f in graph["files"] if f[3]], [lib] if stage == 3 else [])
            sym = {r[0]: (r[1], r[3], r[5]) for r in graph["symbols"]}
            shift = int(stage == 5)
            expected = [("twice", "cart.jl", "base", 6 + shift, 10 + shift)] * 2
            expected.append(("total", "cart.jl", "base", 6 + shift, 8 + shift))
            if stage not in (3, 4):
                expected.append(("fee", lib, "offset", 5, 4))
            if stage in (0, 1, 6):
                path = alt if stage == 1 else lib
                expected += [("base", path, "fee", 3, 6), ("base", path, "fee", 4, 6),
                             ("total", path, "tax", 5 if stage == 1 else 6, 8),
                             ("total", path, "fee", 4, 8)]
            self.assertCountEqual([(sym[a][1], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_julia_resolves_imported_name_before_dispatch(self):
        tree = Path(__file__).parent / "fixtures/julia"
        for name in ("conflict.jl", "first.jl"):
            self.put(name, (tree / name).read_text())
        provider = (tree / "second.jl").read_text()
        for stage, clash in enumerate([True, False, True]):
            self.put("second.jl", provider if clash else provider.replace("export cost", ""))
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = [("specific", "first.jl", "cost")]
            if not clash:
                expected.append(("ambiguous", "first.jl", "cost"))
            self.assertCountEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_julia_export_selection_and_ambiguous_dispatch(self):
        self.put("src/client.jl", """module Client
include("../lib.jl")
using .Provider
include("helpers.jl")
run(x) = value(x) + helper(x)
other(x) = Provider.value(x)
bad(x) = value() + hidden(x) + Missing.value(x)
stored() = Provider.value
quoted() = :(Provider.value(2))
scoped(x) = let value = identity; value(x) end
end
""")
        self.put("src/helpers.jl", "helper(x) = x + 3\n")
        self.put("decoy.jl", "module Missing\nvalue(x) = x\nend\n")
        for stage, (export, extra) in enumerate([
            ("export value", ""), ("", ""), ("export value", "value(x::String) = 2"),
            ("export value", ""),
        ]):
            self.put("lib.jl", f"module Provider\n{export}\nvalue(x::Int) = x\n{extra}\nhidden(x) = x\nend\n")
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = [("run", "src/helpers.jl", "helper")]
            if not extra:
                expected.append(("other", "lib.jl", "value"))
                if export:
                    expected.append(("run", "lib.jl", "value"))
            self.assertCountEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_elixir_visibility_aliases_pipe_and_capture(self):
        tree = Path(__file__).parent / "fixtures/elixir"
        rates = (tree / "rates.ex").read_text()
        cart = (tree / "cart.ex").read_text()
        self.put("other.ex", "defmodule Other do\n def fee(x), do: x\nend\n")
        for stage, source in enumerate([
            rates, rates.replace("def fee(x)", "defp fee(x)"),
            rates.replace("Billing.Rates", "Changed"), rates[:-5], None, rates, rates,
        ]):
            self.put("cart.ex", cart if stage != 5 else cart.replace("alias Billing.Rates", "alias Other"))
            if source is None:
                (self.root / "rates.ex").unlink()
            else:
                self.put("rates.ex", source)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertEqual([f[0] for f in graph["files"] if f[3]], ["rates.ex"] if stage == 3 else [])
            sym = {r[0]: (r[1], r[3], r[5]) for r in graph["symbols"]}
            expected = [("pair", "cart.ex", "net", 4, 9)] * 2
            expected.append(("total", "cart.ex", "charge", 5, 7))
            if stage not in (3, 4):
                expected.append(("fee", "rates.ex", "adjust", 4, 2))
            if stage in (0, 1, 6):
                expected.append(("net", "rates.ex", "fee", 3, 4))
            if stage in (0, 5, 6):
                expected += [("net", "rates.ex", "fee", 2, 4)] * 2
                path, start = ("other.ex", 2) if stage == 5 else ("rates.ex", 2)
                expected += [("charge", path, "fee", start, 5), ("total", path, "fee", start, 7)]
            self.assertCountEqual([(sym[a][1], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_elixir_duplicate_module_import_and_quoted_syntax(self):
        provider = "defmodule Provider do\n def get(x), do: x\n defp secret(), do: 1\nend\n"
        self.put("provider.ex", provider)
        self.put("client.exs", """defmodule Client do
  alias Provider, as: P
  def run(), do: P.get(1)
  def hidden(), do: P.secret()
  def wrong(), do: P.get()
  def bare(), do: get(2)
  def quoted(), do: quote(do: P.get(3))
  def variable(p), do: p.get(4)
end
""")
        for stage, dup in enumerate([False, True, False]):
            self.put("duplicate.ex", provider if dup else provider.replace("Provider", "Different"))
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            self.assertCountEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in
                                   graph["edges"] if k == "calls"],
                                  [] if dup else [("run", "provider.ex", "get")])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_fortran_module_procedures_and_incremental_visibility(self):
        tree = Path(__file__).parent / "fixtures/fortran"
        rates = (tree / "rates.f90").read_text()
        self.put("cart.f90", (tree / "cart.f90").read_text())
        self.put("alt.f90", rates.replace("Rates", "Other"))
        for stage, source in enumerate([
            rates, rates.replace("Fee, Apply", "Apply"), rates.replace("Rates", "Changed"),
            rates.replace("end module", "integer function oops("), None, rates,
        ]):
            if source is None:
                (self.root / "rates.f90").unlink()
            else:
                self.put("rates.f90", source)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertEqual([f[0] for f in graph["files"] if f[3]], ["rates.f90"] if stage == 3 else [])
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = [("cart.f90", "reduced", "cart.f90", "total", 13),
                        ("cart.f90", "nested", "cart.f90", "fee", 26)]
            for path in ["alt.f90"] + ([] if stage in (3, 4) else ["rates.f90"]):
                expected += [(path, "Fee", path, "Offset", 8), (path, "Apply", path, "Fee", 16)]
            if stage in (0, 1, 5):
                expected.append(("cart.f90", "total", "rates.f90", "Apply", 8))
            if stage in (0, 5):
                expected += [("cart.f90", "total", "rates.f90", "Fee", 7)] * 2
                expected.append(("cart.f90", "reduced", "rates.f90", "Fee", 13))
            self.assertCountEqual([(*sym[a], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_fortran_import_conflicts_and_non_calls(self):
        provider = (Path(__file__).parent / "fixtures/fortran/rates.f90").read_text()
        self.put("rates.f95", provider)
        self.put("other.f90", provider.replace("Rates", "Other"))
        self.put("driver.f90", """module driver
use Rates
contains
integer function go()
go = fee(1) + offset(1)
end function
integer function wrong()
call Fee(2)
wrong = fee() + apply(2) + obj%fee(3)
end function
integer function local()
integer :: fee(5)
local = fee(2)
end function
integer function ambiguous()
use rates, only: p => fee
use other, only: p => fee
ambiguous = p(1)
end function
end module
""")
        for stage, dup in enumerate([False, True, False]):
            self.put("shadow.f90", provider if dup else "module empty\nend module\n")
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            self.assertCountEqual([(sym[a][1], *sym[b]) for p, a, b, k, _, _ in
                                   graph["edges"] if k == "calls" and p == "driver.f90"],
                                  [] if dup else [("go", "rates.f95", "Fee")])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_zig_module_visibility_and_alias_recovery(self):
        tree = Path(__file__).parent / "fixtures/zig"
        for path in tree.rglob("*.zig"):
            self.put(str(path.relative_to(tree)), path.read_text())
        provider = "billing/price.zig"
        body = (tree / provider).read_text()
        api = "billing/api.zig"
        export = (tree / api).read_text()
        for stage, (fee, bridge, visible) in enumerate([
            (body, export, True),
            (body.replace("pub fn fee", "fn fee"), export, False),
            (body, export.replace("pub const", "const"), True),
            (body, export.replace("price.zig", "../alt/price.zig"), True),
            (body[:-3], export, False),
            (None, export, False),
            (body, export, True),
        ]):
            self.put(api, bridge)
            if fee is None:
                (self.root / provider).unlink()
            else:
                self.put(provider, fee)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertEqual([f[0] for f in graph["files"] if f[3]], [provider] if stage == 4 else [])
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = [("basket", "main.zig", "base", 5), ("local", "alt/price.zig", "fee", 9)]
            if stage not in (4, 5):
                expected += [("fee", provider, "offset", 2), ("basket", provider, "combine", 5)]
            if visible:
                expected += [("basket", provider, "fee", 5), ("inlineFee", provider, "fee", 11)]
                expected += [("twice", provider, "fee", 6)] * 2
                if stage != 2:
                    expected.append(("viaApi", "alt/price.zig" if stage == 3 else provider, "fee", 12))
            self.assertCountEqual([(sym[a][1], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_zig_conflicts_arity_and_cycles(self):
        self.put("lib.zig", "pub fn run() u8 { return 7; }\n")
        self.put("repeat.zig", 'pub const run = @import("repeat.zig").run;\n')
        self.put("tool.zig", """const alias = lib;
const lib = @import("./lib.zig");
fn go() u8 { return alias.run( // zero arguments
); }
fn wrong() u8 { return lib.run(1); }
fn unknown() u8 { return @import("lib").run(); }
fn recursive() u8 { return @import("repeat.zig").run(); }
fn outside() u8 { return @import("../lib.zig").run(); }
fn nested() u8 { const t = struct { fn inside() u8 { return lib.run(); } }; return t.inside(); }
fn mutable() u8 { var v = lib.run; return v(); }
fn bare() u8 { return run(); }
fn escaped() u8 { return @import("lib.zig").run(); }
""")
        self.put("peer.py", "def run(): return 42\n")
        for stage, dup in enumerate([False, True, False]):
            self.put("lib.zig", "pub fn run() u8 { return 7; }\n" * (2 if dup else 1))
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            self.assertCountEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in
                                   graph["edges"] if k == "calls"], [] if dup else [
                                       ("go", "lib.zig", "run"), ("escaped", "lib.zig", "run")])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_clojure_qualified_aliases_and_lexical_parameters(self):
        tree = Path(__file__).parent / "fixtures/clojure"
        provider = "src/ledger/fee_table.clj"
        main = "src/ledger/cart.clj"
        cart = (tree / main).read_text()
        body = (tree / provider).read_text()
        self.put("other.clj", "(ns other) (defn charge [x] x) (defn floor-price [] 77)")
        for i, (caller, src, charge, floor) in enumerate([
            (cart, body, 2, 2),
            (cart.replace(":as fees", ":as costs"), body, 0, 1),
            (cart, body.replace("defn charge", "defn- charge"), 0, 2),
            (cart, body.replace("defn floor-price", "defn ^:private floor-price"), 2, 0),
            (cart, body.replace("ledger.fee-table", "another"), 0, 0),
            (cart, body[:-2], 0, 0),
            (cart, None, 0, 0),
            (cart, body, 2, 2),
        ]):
            self.put(main, caller)
            if src is None:
                (self.root / provider).unlink()
            else:
                self.put(provider, src)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            self.assertEqual([f[0] for f in graph["files"] if f[3]], [provider] if i == 5 else [])
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            expected = [("quote-total", main, "subtotal", 5), ("shadow", main, "subtotal", 8)]
            expected += [("quote-total", provider, "charge", line) for line in (5, 6)[:charge]]
            expected += [("pair", provider, "floor-price", 7)] * floor
            if i not in (5, 6):
                expected.append(("charge", provider, "tax", 3))
            self.assertCountEqual([(sym[a][1], *sym[b], line) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_clojure_ambiguous_names_and_data_are_not_calls(self):
        src = """(ns app (:require [shop :as s] [other :as o]))
(defn fee [] 2)
(defn direct [] (s/fee))
(defn full [] (shop/fee))
(defn ignored [] (quote (s/fee)) (comment (fee)) '(fee) #_(fee) "fee()")
(defn run [fee] (fee))
(defn read-value [] s/fee)
(defn local [] (fee))
"""
        self.put("shop.clj", "(ns shop) (defn fee [] 3)")
        self.put("other.clj", "(ns other) (defn fee [] 4)")
        for i, (form, duplicate, external) in enumerate([
            (src, False, ["direct", "full"]),
            (src, True, []),
            (src.replace(":as o", ":as s"), False, ["full"]),
            (src.replace("[shop :as s]", "[shop :as-alias s]"), False, []),
            (src, False, ["direct", "full"]),
        ]):
            self.put("app.clj", form)
            if duplicate:
                self.put("src/shop.clj", "(ns shop) (defn fee [] 0)")
            else:
                (self.root / "src/shop.clj").unlink(missing_ok=True)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {r[0]: (r[1], r[3]) for r in graph["symbols"]}
            self.assertCountEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in
                                   graph["edges"] if k == "calls"],
                                  [("local", "app.clj", "fee")] +
                                  [(n, "shop.clj", "fee") for n in external], i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_perl_package_scopes_and_static_loads(self):
        tree = Path(__file__).parent / "fixtures/perl"
        module = "lib/Market/Cost.pm"
        body = (tree / module).read_text()
        main = (tree / "basket.pl").read_text()
        self.put("other/Market/Cost.pm", body)
        self.put("names.py", "def net(): pass\n")
        for stage, (caller, provider, clash, count) in enumerate([
            (main, body, False, 3),
            (main.replace("use Market::Cost ();", ""), body, False, 0),
            (main.replace("use Market::Cost ();", "require $module;"), body, False, 0),
            (main, body, True, 0),
            (main, body.replace("Market::Cost", "Fake"), False, 0),
            (main, body + "sub broken {", False, 0),
            (main, None, False, 0),
            (main, body, False, 3),
        ]):
            self.put("basket.pl", caller)
            if provider is not None:
                self.put(module, provider)
            else:
                (self.root / module).unlink()
            if clash:
                self.put("Market/Cost.pm", body)
            else:
                (self.root / "Market/Cost.pm").unlink(missing_ok=True)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
            expected = [("Cart::total", "basket.pl", "Cart::cents"),
                        ("Refund::fee", "basket.pl", "Refund::cents")]
            expected += [("Cart::total", module, "Market::Cost::net"),
                         ("Cart::pair", module, "Market::Cost::cents"),
                         ("Cart::pair", module, "Market::Cost::cents")][:count]
            for f in graph["files"]:
                if f[0].endswith(".pm") and not f[3]:
                    name = "Fake" if f[0] == module and stage == 4 else "Market::Cost"
                    expected.append((name + "::net", f[0], name + "::cents"))
            self.assertCountEqual([(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in
                                   graph["edges"] if kind == "calls"], expected, stage)
            self.assertEqual([r[0] for r in graph["files"] if r[3]], [module] if stage == 5 else [])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_perl_explicit_call_and_file_scope(self):
        self.put("lib/Fees.pm", "package Fees; sub rate { 11 } 1;\n")
        self.put("other/Fees.pm", "package Fees; sub rate { 12 } 1;\n")
        main = """use lib 'lib';
use Fees ();
package Port;
sub quote { return &Fees::rate() }
sub val { return \\&Fees::rate }
sub ptr { my $cb = shift; return &$cb() }
sub local_run { my sub rate { 2 } return rate(); }
sub rate { 4 }
sub fixed { rate() }
my sub rate { 3 }
sub later { rate() }
1;
"""
        for i, inc in enumerate(["'lib'", "'other'", "$folder", "'lib'", "'../lib'"]):
            self.put("ports.pl", main.replace("'lib'", inc))
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            self.assertFalse(any(f[3] for f in graph["files"]))
            sym = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
            self.assertCountEqual([(sym[a][1], *sym[b]) for _, a, b, k, _, _ in graph["edges"]
                                   if k == "calls"], [("Port::fixed", "ports.pl", "Port::rate")] +
                                  ([("Port::quote", ("other" if i == 1 else "lib") + "/Fees.pm",
                                     "Fees::rate")] if i in (0, 1, 3) else []))
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_perl_lexicals_and_non_calls(self):
        self.put("app.pm", r"""package App;
use Fees ();
sub charge { 2 }
sub hidden { my sub charge { 3 } return charge(); }
sub alias { return \&charge }
sub delayed { return sub { charge() } }
sub data { return "charge()" }
sub method { return Fees->charge() }
sub imp { return missing() }
sub local_call { return charge() }
sub explicit { return Fees::charge() }
""")
        self.put("Fees.pm", """package Fees;
BEGIN { die "must not run project code" }
sub charge { 4 }
sub missing { 5 }
1;
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {r[0]: r[4] for r in graph["symbols"]}
        self.assertCountEqual([(sym[a], sym[b]) for _, a, b, k, _, _ in graph["edges"]
                               if k == "calls"], [("App::explicit", "Fees::charge"),
                                                  ("App::local_call", "App::charge")])
        self.assertFalse(any(f[3] for f in graph["files"]))

    def test_perl_conflicting_packages_and_loading_cycles(self):
        self.put("A.pm", "package A; use B (); sub go { C::sum() } 1;\n")
        self.put("B.pm", "package B; use A (); use C (); 1;\n")
        self.put("C.pm", "package C; sub sum { 12 } 1;\n")
        for i, extra in enumerate(["", "use D ();", ""]):
            self.put("D.pm", "package C; sub sum { 13 } 1;\n")
            self.put("B.pm", f"package B; use A (); use C (); {extra} 1;\n")
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {r[0]: (r[1], r[4]) for r in graph["symbols"]}
            self.assertEqual([(sym[a], sym[b]) for _, a, b, k, _, _ in graph["edges"]
                              if k == "calls"], [] if extra else [(("A.pm", "A::go"), ("C.pm", "C::sum"))])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_tcl_final_command_without_newline(self):
        main = "source real.tcl\nproc quote {} {return [cost]}"
        body = "proc cost {} {return 7}"
        self.put("other.tcl", body)
        for stage, (command, source, hits, errors) in enumerate([
            (main, body, 1, []),
            (main, body + "\n", 1, []),
            (main, body[:-1], 0, ["real.tcl"]),
            (main[:-2], body, 0, ["app.tcl"]),
            ("cd subdir\n" + main, body, 0, []),
            (main.replace("real.tcl", "../real.tcl"), body, 0, []),
            (main, body, 1, []),
        ]):
            self.put("app.tcl", command)
            self.put("real.tcl", source)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            self.assertEqual([r[0] for r in graph["files"] if r[3]], errors, stage)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertEqual([(sym[x], sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                              if kind == "calls"],
                             [(("app.tcl", "quote"), ("real.tcl", "cost"))] * hits, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_tcl_semicolon_commands_keep_physical_positions(self):
        src = """proc amber {} {return 1}
proc both {} {set t [amber]; return [amber]}
proc text {} {puts "a;β"; return [amber]}; proc direct {} {amber}
proc data {} {return {[amber]; data}}
"""
        self.put("panel.tcl", src)
        cli(self.root, "index")
        graph = canonical(self.root)
        self.assertFalse([r[3] for r in graph["files"] if r[3]])
        sym = {s[0]: s[3] for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[x], sym[y], line) for _, x, y, kind, line, _ in graph["edges"] if kind == "calls"],
            [("both", "amber", 2)] * 2 + [("text", "amber", 3), ("direct", "amber", 3)])
        direct, = [s for s in graph["symbols"] if s[3] == "direct"]
        line = src.splitlines()[2]
        self.assertEqual((direct[5], direct[6], direct[7], direct[10]),
                         (3, 3, line.index("proc direct"), len(line)))
        self.put("panel.tcl", src + "proc broken {} {amber; return [amber]\n")
        cli(self.root, "sync")
        broken = canonical(self.root)
        self.assertTrue(broken["files"][0][3])
        self.assertFalse([r for r in broken["edges"] if r[3] == "calls"])
        self.put("panel.tcl", src)
        cli(self.root, "sync")
        self.assertEqual(canonical(self.root), graph)

    def test_lua_conflicting_provider_retraction_and_recovery(self):
        self.put("sub/check.lua", 'local m=require("rates")\nfunction use() return m.tax() end\n')
        self.put("sub/check.luau", 'local m=require("./rates")\nlocal function use() return m.tax() end\n')
        valid = "local function fee() return 1 end\nreturn {tax=fee}\n"
        self.put("rates.lua", valid)
        self.put("sub/rates.luau", valid)
        for stage, conflicts, expected in [
            ("initial", (), 2),
            ("ambiguous", ("rates/init.lua", "sub/rates.lua"), 0),
            ("other-init", ("sub/rates/init.luau",), 1),
            ("remove-init", (), 2),
            ("computed", (), 0),
            ("repair", (), 2),
        ]:
            for path in ("rates/init.lua", "sub/rates.lua", "sub/rates/init.luau"):
                if path in conflicts:
                    self.put(path, valid)
                else:
                    (self.root / path).unlink(missing_ok=True)
            for path in ("rates.lua", "sub/rates.luau"):
                self.put(path, valid.replace("tax=", "[tax]=") if stage == "computed" else valid)
            cli(self.root, "index" if stage == "initial" else "sync")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            edges = [(*sym[x], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"]
            self.assertCountEqual(edges, [
                ("sub/check.lua", "use", "rates.lua", "fee"),
                ("sub/check.luau", "use", "sub/rates.luau", "fee")][:expected], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_lua_luau_reserved_init_and_directory_ambiguity(self):
        module = "local function total() return 7 end\nreturn {fee=total}\n"
        source = 'local m=require("./tax")\nlocal function use() return m.fee() end\n'
        self.put("panel.luau", source)
        self.put("tax.luau", module)
        self.put("app/init.luau", source)
        self.put("app/tax.luau", module)
        self.put("lib/load.luau", source.replace("./tax", "./init"))
        self.put("lib/init.luau", module)
        for stage in ("conflict", "clear", "restore"):
            if stage == "clear":
                (self.root / "tax/detail.luau").unlink()
                (self.root / "tax").rmdir()
            else:
                self.put("tax/detail.luau", "return 0\n")
            cli(self.root, "index" if stage == "conflict" else "sync")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertEqual([(*sym[x], *sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                              if kind == "calls"],
                             [("panel.luau", "use", "tax.luau", "total")] if stage == "clear" else [])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_jvm_objects_comments_are_not_arguments_and_shadowing_is_not_static(self):
        for path in (APP.parents[1] / "tests/fixtures/jvm").glob("*/*"):
            self.put(path.name, path.read_text())
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3], s[5]) for s in graph["symbols"]}
        observed = [(sym[x][0], sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                    if kind == "calls" and sym[y][1] == "rate"]
        self.assertCountEqual(observed, [
            (src+"."+ext, caller, "Prices."+ext, "rate", line)
            for ext in ("kt", "scala") for src, caller, line in (
                ("Use", "live", 3), ("Use", "counted", 4), ("Alias", "quote", 3),
                ("Use", "shadow", 7), ("Use", "masked", 7), ("Use", "bill", 7))])

    def test_jvm_objects_instance_provider_changes_and_aliases(self):
        for suffix, fn, rename in [("kt", "fun", "io.Reader as Input"),
                                   ("scala", "def", "io.{Reader => Input}")]:
            self.put("Use."+suffix, f"""package report
import {rename}
object Runner {{
    {fn} run(x: Input): Int = x.read()
}}
""")
        for stage in ("initial", "moved", "absent", "competing", "private", "restore"):
            for suffix, fn in (("kt", "fun"), ("scala", "def")):
                (self.root / ("Copy."+suffix)).unlink(missing_ok=True)
                name = "Reader."+suffix
                if stage == "absent":
                    (self.root / name).unlink()
                    continue
                pkg = "other" if stage == "moved" else "io"
                private = "private " if stage == "private" else ""
                body = f"package {pkg}\nclass Reader {{\n    {private}{fn} read(): Int = 0\n}}\n"
                self.put(name, body)
                if stage == "competing":
                    self.put("Copy."+suffix, body.replace("read(", "write("))
            cli(self.root, "index" if stage == "initial" else "sync")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            edges = [(*sym[x], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"]
            self.assertCountEqual(edges, [("Use."+s, "run", "Reader."+s, "read")
                for s in ("kt", "scala")] if stage in ("initial", "restore") else [], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_jvm_objects_immutable_receiver_retargets_after_field_change(self):
        for stage in ("initial", "new", "missing", "ambiguous", "restore"):
            target = "New" if stage == "new" else "Old"
            for ext, fn in (("kt", "fun"), ("scala", "def")):
                for kind in ("Old", "New"):
                    self.put(kind+"."+ext, f"package api\nclass {kind} {{\n    {fn} run(): Int = 1\n}}\n")
                if ext == "kt":
                    member = f"class Config(val client: {target})"
                    use = "fun Config.start(): Int = client.run()"
                else:
                    member = f"trait Config {{ val client = new {target}() }}"
                    use = "object Runner extends Config { def start(): Int = client.run() }"
                self.put("Use."+ext, "package api\n"+use+"\n")
                self.put("Config."+ext, "package api\n"+(member.replace("client", "other")
                         if stage == "missing" else member)+"\n")
                self.put("Also."+ext, "package api\n"+(member if stage == "ambiguous" else "")+"\n")
            cli(self.root, "index" if stage == "initial" else "sync")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            edges = [(*sym[x], *sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                     if kind == "calls" and sym[y][1] == "run"]
            self.assertCountEqual(edges, [("Use."+s, "start", target+"."+s, "run")
                for s in ("kt", "scala")] if stage not in ("missing", "ambiguous") else [], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_jvm_objects_ambiguous_types_and_mutable_values_do_not_bind(self):
        for ext, fn in (("kt", "fun"), ("scala", "def")):
            self.put("Reader."+ext, f"""package app
class Reader {{
    {fn} read(): Int = 0
}}
class Other {{
    {fn} read(): Int = 1
}}
""")
        self.put("Use.kt", """package app
fun choice(a: Reader, b: Other, flag: Boolean): Int {
    val r = if (flag) a else b
    return r.read()
}
fun change(x: Reader): Int { var r = x; r = Reader(); return r.read() }
fun <Reader> unknown(x: Reader): Int = x.read()
class Box(var r: Reader)
fun Box.loose(): Int = r.read()
""")
        self.put("Use.scala", """package app
trait Box { var r = new Reader() }
object Use extends Box {
    def choice(a: Reader, b: Other, flag: Boolean): Int = {
        val x = if (flag) a else b
        x.read()
    }
    def change(a: Reader): Int = { var b = a; b = new Reader(); b.read() }
    def unknown[Reader](a: Reader): Int = a.read()
    def loose(): Int = r.read()
}
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: s[3] for s in graph["symbols"]}
        self.assertFalse([(sym[x], sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                          if kind == "calls" and sym[y] == "read"])

    def test_jvm_objects_keep_language_package_and_receiver_identity(self):
        for suffix, fn in (("kt", "fun"), ("scala", "def")):
            def provider(package, name):
                return (f"package {package}\nobject {name} {{\n"
                        f"    {fn} rate(): Int = 7\n"
                        f"    {fn} rate(x: Int): Int = x\n}}\n")
            self.put("remote/Prices." + suffix, provider("billing.eu", "Prices"))
            self.put("decoy/Prices." + suffix, provider("billing.us", "Prices"))
            self.put("local/Other." + suffix, provider("billing.eu", "Other"))
            body = ("{ val Prices = newItem(); return Prices.rate() }" if suffix == "kt"
                    else "= { val Prices = newItem(); Prices.rate() }")
            self.put("local/Use." + suffix, f"""package billing.eu
object Display {{
    {fn} pair(): Int = Prices.rate() + Prices.rate()
    {fn} single(): Int = Prices.rate(10)
    {fn} also(): Int = Other.rate()
    {fn} shadow(Prices: Item): Int = Prices.rate()
    {fn} variable(): Int {body}
}}
""")
            imp = "billing.eu.Prices as Book" if suffix == "kt" else "billing.eu.{Prices => Book}"
            self.put("reader/Read." + suffix, f"""package sales
import {imp}
object Read {{
    {fn} quote(): Int = Book.rate()
}}
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3], s[5]) for s in graph["symbols"]}
        observed = [(sym[x][0], sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                    if kind == "calls" and sym[y][1] == "rate"]
        expected = []
        for ext in ("kt", "scala"):
            expected.extend([("local/Use."+ext, "pair", "remote/Prices."+ext, "rate", 3)] * 2)
            expected.extend([("local/Use."+ext, "single", "remote/Prices."+ext, "rate", 4),
                             ("local/Use."+ext, "also", "local/Other."+ext, "rate", 3),
                             ("reader/Read."+ext, "quote", "remote/Prices."+ext, "rate", 3)])
        self.assertCountEqual(observed, expected)

    def test_jvm_bridge_requires_the_singleton_and_exact_package_owners(self):
        kotlin = """package billing
@Reviewed
class Invoice(val amount: Int)
object Book {
    fun post(entry: Invoice) {}
}
"""
        java = 'package billing; @interface Reviewed { String by() default ""; }'
        scala = """package billing
class Batch {
    def send(): Unit = Book.INSTANCE.post(new Invoice(2))
    def invalid(): Unit = Book.post(new Invoice(2))
    def shadow(Book: Other): Unit = Book.INSTANCE.post(new Invoice(2))
}
"""
        self.put("Batch.scala", scala)
        self.put("Reviewed.java", java)
        self.put("Book.kt", kotlin)
        good = [("send", "references", "Book"), ("send", "calls", "post"),
                ("send", "instantiates", "Invoice")]
        annotation = [("Invoice", "decorates", "Reviewed")]

        def verify(operation, expected):
            cli(self.root, operation)
            data = canonical(self.root)
            symbols = {row[0]: (row[1], row[3]) for row in data["symbols"]}
            observed = [(symbols[src][1], kind, symbols[dst][1])
                        for _, src, dst, kind, _, _ in data["edges"]
                        if Path(symbols[src][0]).suffix != Path(symbols[dst][0]).suffix]
            self.assertCountEqual(observed, expected)
            if operation == "sync":
                cli(self.root, "index")
                self.assertEqual(data, canonical(self.root))

        verify("index", good + annotation)
        for state, source in (
            ("other-package", kotlin.replace("billing", "accounts")),
            ("private", kotlin.replace("fun post", "private fun post")),
            ("wrong-type", kotlin.replace("entry: Invoice", "entry: String")),
            ("wrong-constructor", kotlin.replace("amount: Int", "amount: String")),
            ("overloaded", kotlin.replace("fun post", "fun post() {}\n    fun post")),
        ):
            with self.subTest(state=state):
                self.put("Book.kt", source)
                verify("sync", [] if state == "other-package" else annotation)
        self.put("Book.kt", kotlin)
        self.put("Again.kt", "package billing\nobject Book {}\n")
        verify("sync", annotation)
        (self.root / "Again.kt").unlink()
        verify("sync", good + annotation)
        self.put("Reviewed.java", 'package billing; interface Reviewed {}')
        verify("sync", good)
        self.put("Reviewed.java", java.replace(' default ""', ''))
        verify("sync", good)
        self.put("Reviewed.java", java)
        (self.root / "Book.kt").unlink()
        verify("sync", [])
        self.put("Book.kt", kotlin)
        verify("sync", good + annotation)

    def test_jvm_objects_retract_ambiguous_missing_or_hidden_targets(self):
        for suffix, fn in (("kt", "fun"), ("scala", "def")):
            self.put("Caller."+suffix, f"""package report
import tools.Sink
object Caller {{
    {fn} log(): Int = Sink.count()
}}
""")
        for stage in ("initial", "moved", "removed", "private", "owner", "hidden",
                      "competing", "overload", "default", "restored"):
            for suffix, fn in (("kt", "fun"), ("scala", "def")):
                path = "Sink."+suffix
                (self.root / ("Also."+suffix)).unlink(missing_ok=True)
                if stage == "removed":
                    (self.root / path).unlink()
                    continue
                src = f"package tools\nobject Sink {{\n    {fn} count(): Int = 0\n}}\n"
                if stage == "moved":
                    src = src.replace("tools", "other")
                if stage == "private":
                    src = src.replace("object", "private object")
                if stage == "owner":
                    src = src.replace("object", "class")
                if stage == "hidden":
                    src = src.replace(fn+" count", "private "+fn+" count")
                if stage == "competing":
                    self.put("Also."+suffix, src.replace("count", "other"))
                if stage in ("overload", "default"):
                    param = "" if stage == "overload" else "x: Int = 1"
                    src = src.replace("}", f"    {fn} count({param}): Int = 1\n}}")
                self.put(path, src)
            cli(self.root, "index" if stage == "initial" else "sync")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            edges = [(*sym[x], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"]
            self.assertCountEqual(edges, [("Caller."+s, "log", "Sink."+s, "count")
                for s in ("kt", "scala")] if stage in ("initial", "restored") else [], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_lua_returned_table_member_identity(self):
        self.put("load.lua", """local m = require("tax")
function charge() return m.fee(), m.fee() end
function saved() return m.fee end
""")
        self.put("app/load.luau", """local m = require("./tax")
local function charge(): number return m.fee() end
local function saved() return m.fee end
return {charge,saved}
""")
        provider = """local function first() return 7 end
local function second() return 8 end
return {fee=first}
"""
        self.put("decoy.lua", provider)
        self.put("app/tax.luau", provider)
        self.put("tax.luau", provider)
        self.put("tax.lua", provider)
        for stage, src, dest in [
            ("initial", provider, "first"),
            ("retarget", provider.replace("fee=first", "fee=second"), "second"),
            ("broken", provider[:-2], None),
            ("removed", None, None),
            ("duplicate", provider.replace("fee=first", "fee=first,fee=second"), None),
            ("restore", provider, "first"),
        ]:
            for path in ("tax.lua", "app/tax.luau"):
                if src is None:
                    (self.root / path).unlink()
                else:
                    self.put(path, src)
            cli(self.root, "index" if stage == "initial" else "sync")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            expected = [] if not dest else [
                ("load.lua", "charge", "tax.lua", dest),
                ("load.lua", "charge", "tax.lua", dest),
                ("app/load.luau", "charge", "app/tax.luau", dest)]
            self.assertCountEqual([(*sym[x], *sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                                   if kind == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_lua_dynamic_loaders_and_mutable_tables(self):
        self.put("tax.lua", "local function cost() return 4 end\nreturn {fee=cost}\n")
        for i, body in enumerate([
            'local m = require("tax" .. suffix)',
            'local m = require("tax")\nm.fee = alternate',
            'local require = other\nlocal m = require("tax")',
            'local m = require("tax")\nm = other',
            'local m = require("tax")\nmodify(m)',
            'local m = require("tax")\nlocal n = require("tax")\nn.fee = alternate',
            'local m = require("tax")\npackage.loaded.tax = other',
        ]):
            self.put(f"use{i}.lua", body + "\nfunction charge() return m.fee() end\n")
        self.put("shadow.lua", 'local m = require("tax")\nfunction calc(m) return m.fee() end\n')
        self.put("before.lua", 'function calc() return m.fee() end\nlocal m=require("tax")\n')
        self.put("foreign.luau", 'local m = require("./tax")\nfunction calc() return m.fee() end\n')
        cli(self.root, "index")
        graph = canonical(self.root)
        self.assertFalse([r for r in graph["edges"] if r[3] == "calls"])

    def test_tcl_literal_sources_namespaces_and_recovery(self):
        main = """source {lib/chain.tcl}
proc amber {} {return 1}
proc here {} {return [amber]}
proc there {} {return [::paint::mix [amber]]}
proc same {} {return "[paint::mix] [paint::mix]"}
proc quiet {amber} {return $amber}
proc literal {} {return {[amber]}}
proc indirect {name} {return [$name]}
proc composite {suffix} {return [amber$suffix]}
proc comment {} {
    # [amber]
    return 0
}
"""
        library = """namespace eval paint {
    proc mix {args} {return 7}
}
"""
        self.put("panel.tcl", main)
        self.put("lib/paint.tcl", library)
        self.put("lib/decoy.tcl", library)
        self.put("lib/chain.tcl", 'source "./lib/paint.tcl"\n')
        # Source paths start at the assumed working directory, not the
        # directory of the script that contains the source command.
        self.put("lib/lib/paint.tcl", library)
        for stage, (caller, provider, count) in enumerate([
            (main, library, 3),
            (main.replace("source {lib/chain.tcl}", ""), library, 0),
            (main.replace("{lib/chain.tcl}", "$file"), library, 0),
            (main + "source lib/decoy.tcl\n", library, 0),
            (main, library.replace("paint", "other"), 0),
            (main, library.replace("mix", "tint"), 0),
            (main, library[:-3], 0),
            (main, None, 0),
            (main, library, 3),
        ]):
            self.put("panel.tcl", caller)
            if provider is None:
                (self.root / "lib/paint.tcl").unlink()
            else:
                self.put("lib/paint.tcl", provider)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
                [("here", "panel.tcl", "amber"), ("there", "panel.tcl", "amber")] +
                [(name, "lib/paint.tcl", "mix") for name in ("there", "same", "same")[:count]],
                stage)
            self.assertEqual([r[0] for r in graph["files"] if r[3]],
                             ["lib/paint.tcl"] if stage == 6 else [])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_tcl_namespace_precedence_and_no_project_execution(self):
        self.put("api.tcl", """proc get {} {return 1}
proc fallback {} {return 9}
namespace eval outer {
    proc get {} {return 4}
    proc local {} {return [get]}
    proc absolute {} {return [::get]}
    proc globalcall {} {return [fallback]}
    namespace eval inner {
        proc nested {} {return [get]}
    }
}
proc ::outer::direct {} {get}
""")
        self.put("unused.tcl", "proc get {} {return 0}\n")
        self.put("side.tcl", "set f [open BG_NOT_EXECUTED w]\nclose $f\n")
        cli(self.root, "index")
        self.assertFalse((self.root / "BG_NOT_EXECUTED").exists())
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3], s[5]) for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[x][1], sym[y][0], sym[y][2]) for _, x, y, kind, _, _ in graph["edges"]
             if kind == "calls"],
            [("local", "api.tcl", 4), ("absolute", "api.tcl", 1),
             ("globalcall", "api.tcl", 2), ("nested", "api.tcl", 1), ("direct", "api.tcl", 4)])

    def test_ocaml_compilation_unit_visibility_and_sync(self):
        self.put("panel.ml", """let amber () = 11
let nearcase () = amber ()
let farcase () = Paints.cobalt ()
let twincase () = Paints.violet () + Paints.violet ()
let quietcase amber = amber
let saved = Paints.violet
let noise () = "Paints.violet ()" (* amber () *)
""")
        self.put("archive.ml", "let violet () = 19\n")
        self.put("other/paints.ml", "let cobalt () = 0\n")
        provider = "let cobalt () = 13\nlet violet () = 17\n"
        public = "val cobalt : unit -> int\n"
        for stage, (impl, interface, cobalt, violet) in enumerate([
            (provider, None, 1, 2),
            (provider, public, 1, 0),
            (provider, public + "val violet : unit -> int\n", 1, 2),
            (provider, "val cobalt : (", 0, 0),
            (provider, None, 1, 2),
            (provider.replace("violet", "other"), None, 1, 0),
            (provider + "let violet = 1\n", None, 1, 0),
            (None, public, 0, 0),
            (provider, None, 1, 2),
        ]):
            for name, text in [("paints.ml", impl), ("paints.mli", interface)]:
                if text is None:
                    (self.root / name).unlink(missing_ok=True)
                else:
                    self.put(name, text)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x][1], *sym[y], line) for _, x, y, kind, line, _ in graph["edges"]
                 if kind == "calls"],
                [("nearcase", "panel.ml", "amber", 2)] +
                [("farcase", "paints.ml", "cobalt", 3)] * cobalt +
                [("twincase", "paints.ml", "violet", 4)] * violet, stage)
            self.assertEqual([r[0] for r in graph["files"] if r[3]],
                             ["paints.mli"] if stage == 3 else [])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_ocaml_local_scopes_and_unit_rename(self):
        self.put("paints.ml", "let shade () = 5\n")
        self.put("use.ml", """let shade () = 3
let hidden () = let unused () = shade () in 0
let masks arg = match arg with Some shade -> shade () | _ -> 0
let local () = let open Paints in shade ()
let via_parens () = (shade) ()
module Art = Paints
let via_alias () = Art.shade ()
let direct () = Paints.shade ()
module Paints = struct let shade () = 1 end
let shadow () = Paints.shade ()
let saved () = Art.shade ()
""")
        for stage in range(3):
            if stage == 1:
                (self.root / "paints.ml").rename(self.root / "other.ml")
            if stage == 2:
                (self.root / "other.ml").rename(self.root / "paints.ml")
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
                [("via_parens", "use.ml", "shade")] + ([] if stage == 1 else [
                    (name, "paints.ml", "shade") for name in ("via_alias", "direct", "saved")]))
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_ocaml_lexical_identity_and_module_shadowing(self):
        self.put("paints.ml", "let shade () = 5\n")
        self.put("use.ml", """let shade () = 1
let param shade = shade ()
let local () = let shade () = 2 in shade ()
let nested () = (fun shade -> shade ()) (fun () -> 5)
let shade () = shade ()
let alias = fun () -> shade ()
let rec even n = if n then odd false else true
and odd n = if n then even false else false
let yes () = Paints.shade ()
module Paints = struct let shade () = 8 end
let no () = Paints.shade ()
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[5]) for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
            [(5, "use.ml", 1), (6, "use.ml", 5), (7, "use.ml", 8),
             (8, "use.ml", 7), (9, "paints.ml", 1)])

    def test_objc_selector_preserves_unlabelled_argument_positions(self):
        self.put("Meter.h", """__attribute__((objc_root_class))
@interface Meter
+ (int)rate:(int)x;
+ (int)rate:(int)x :(int)y;
+ (int)rate:(int)x :(int)y zone:(int)z;
@end
""")
        self.put("Provider.m", """#import "Meter.h"
@implementation Meter
+ (int)rate:(int)x { return x; }
+ (int)rate:(int)x :(int)y { return x+y; }
+ (int)rate:(int)x :(int)y zone:(int)z { return x+y+z; }
@end
""")
        caller = """#import "Meter.h"
int one(void) { return [Meter rate:1]; }
int two(void) { return [Meter rate:1 :2]; }
int three(void) { return [Meter rate:1 :2 zone:3]; }
"""
        for stage, args in enumerate(["rate:1 :2", "rate:2", "rate:1 :2"]):
            self.put("Use.m", caller.replace("rate:1 :2]", args + "]"))
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[3], s[5]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x][0], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
                [("one", "rate:", 3), ("two", "rate:", 3) if stage == 1 else ("two", "rate::", 4),
                 ("three", "rate::zone:", 5)], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_objc_class_receivers_respect_local_lifetimes(self):
        header = """__attribute__((objc_root_class))
@interface Meter
+ (int)rate;
- (int)rate;
@end
"""
        self.put("Provider.m", """#import "Meter.h"
@implementation Meter
+ (int)rate { return 12; }
- (int)rate { return 11; }
@end
""")
        self.put("Use.m", """#import "Meter.h"
int readLoop(id list) {
    for (id Meter in list) { return [Meter rate]; }
    return [Meter rate];
}
int readCatch(void) {
    @try { return [Meter rate]; }
    @catch(id Meter) { return [Meter rate]; }
}
int readBlock(void) {
    { Meter *Meter = 0; [Meter rate]; }
    return [Meter rate];
}
int readArg(Meter *Meter) { return [Meter rate]; }
""")
        for stage, prefix in enumerate(["", "#pragma once\n", "#define Meter Other\n", ""]):
            self.put("Meter.h", prefix + header)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3], s[5]) for s in graph["symbols"]}
            expected = [] if stage == 2 else [
                ("readLoop", 4, "Provider.m", "rate", 3),
                ("readCatch", 7, "Provider.m", "rate", 3),
                ("readBlock", 12, "Provider.m", "rate", 3),
            ]
            self.assertCountEqual(
                [(sym[x][1], line, *sym[y]) for _, x, y, kind, line, _ in graph["edges"]
                 if kind == "calls"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_objc_class_messages_require_visible_header_and_implementation(self):
        header = """__attribute__((objc_root_class))
@interface Meter
+ (int)rate;
@end
"""
        source = """#import "Meter.h"
int report(void) { return [Meter rate] + [Meter rate]; }
"""
        provider = """#import "Meter.h"
@implementation Meter
+ (int)rate { return 12; }
@end
"""
        self.put("Other.m", header.replace("Meter", "Other") +
                 provider[provider.index("@implementation"):].replace("Meter", "Other"))
        for stage, (decl, body, caller, expected) in enumerate([
            (header, provider, source, 2),
            (None, provider, source, 0),
            (header.replace("+ (int)", "- (int)"), provider, source, 0),
            (header, provider.replace("+ (int)", "- (int)"), source, 0),
            (header, provider, source.replace("report(void)", "report(id Meter)"), 0),
            (header, None, source, 0),
            (header, provider, source, 2),
        ]):
            for name, text in [("Meter.h", decl), ("Meter.m", body), ("Report.m", caller)]:
                if text is not None:
                    self.put(name, text)
                else:
                    (self.root / name).unlink()
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"] if kind == "calls"],
                [("report", "Meter.m", "rate")] * expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_objc_selector_signature_and_build_boundaries(self):
        header = """__attribute__((objc_root_class))
@interface Ledger
+ (int)fee:(int)base zone:(int)zone;
+ (int)fee:(int)base;
@end
"""
        impl = """#import "Ledger.h"
@implementation Ledger
+ (int)fee:(int)x zone:(int)y { return x + y; }
+ (int)fee:(int)x { return x; }
@end
"""
        caller = """#import "Ledger.h"
int outer(void) { return [Ledger fee:1 zone:2]; }
int shortFee(void) { return [Ledger fee:4]; }
int local(void) { id Ledger = 0; return [Ledger fee:3]; }
"""
        self.put("second/Ledger.h", header)
        self.put("second/Impl.m", impl)
        self.put("app/Ledger.h", header)
        self.put("app/Impl.m", impl)
        ok = [("outer", "app/Impl.m", "fee:zone:"), ("shortFee", "app/Impl.m", "fee:")]
        category = """#import "Ledger.h"
@implementation Ledger (Override)
+ (int)fee:(int)x { return x; }
@end
"""
        for stage, (extra, src, decl, expected) in enumerate([
            ("", caller, header, ok),
            (impl, caller, header, []),
            (category, caller, header, []),
            ("", caller.replace('#import "Ledger.h"', ''), header, []),
            ("", caller.replace('#import "Ledger.h"', '#import <Ledger.h>'), header, []),
            ("", caller, header.replace("zone:(int)", "zone:(long)"), ok[1:]),
            ("", caller, header.replace("+ (int)fee:(int)base;", ""), ok[:1]),
            ("", caller, header, ok),
        ]):
            self.put("app/Extra.m", extra)
            self.put("app/Report.m", src)
            self.put("app/Ledger.h", decl)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[x][1], *sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                 if kind == "calls" and sym[x][0] == "app/Report.m"], expected, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), stage)

    def test_python_aliases_resolve_at_each_read(self):
        import ast
        import symtable

        self.put("pkg/__init__.py", "")
        self.put("pkg/east.py", "def find(): return 1\n")
        self.put("pkg/west.py", "def find(): return 2\n")
        code = """from . import east, west
from .east import find
global_find = west.find

def direct():
    return global_find()

def series():
    f = find
    f()
    keep = f
    f = west.find
    f()
    return keep()

def modules():
    mod = east
    original = mod
    mod = west
    return mod.find(), original.find()

def many():
    f = east.find
    f = west.find
    f = east.find
    return f()

def inert():
    f = east.find
    f = west.find
    return f
"""
        tree = ast.parse(code)
        scopes = symtable.symtable(code, "use.py", "exec").get_children()
        self.assertTrue(scopes[0].lookup("global_find").is_global())
        self.assertTrue(scopes[1].lookup("f").is_local())
        expected = {"direct": ["west"], "series": ["east", "west", "east"],
                    "modules": ["west", "east"], "many": ["east"], "inert": []}
        sites = []
        for fn in (node for node in tree.body if isinstance(node, ast.FunctionDef)):
            calls = sorted((n.lineno, n.col_offset) for n in ast.walk(fn) if isinstance(n, ast.Call))
            for (line, _), target in zip(calls, expected[fn.name], strict=True):
                sites.append((fn.name, line, target))
        for stage, swap in enumerate([False, True, False]):
            text = code.replace("west", "x").replace("east", "west").replace("x", "east") if swap else code
            self.put("pkg/use.py", text)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            other = {"west": "east", "east": "west"}
            self.assertCountEqual(
                [(sym[x][1], line, *sym[y]) for _, x, y, kind, line, _ in graph["edges"]
                 if kind == "calls"],
                [(fn, line, "pkg/" + (other[t] if swap else t) + ".py", "find")
                 for fn, line, t in sites], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_python_rebinding_does_not_override_dynamic_or_captured_writes(self):
        self.put("a.py", "def find(): pass\n")
        self.put("b.py", "def find(): pass\n")
        self.put("dynamic.py", """import a, b
alias = a.find
globals().update(alias=b.find)
def run():
    return alias()
""")
        self.put("member.py", """import a, b
saved_module = a
def ask():
    saved_module.find = b.find
    return saved_module.find()
""")
        self.put("nonlocal_case.py", """import a, b
def outer():
    alias = a.find
    alias = b.find
    def inner():
        nonlocal alias
        alias = a.find
    inner()
    return alias()
""")
        self.put("branch.py", """import a, b
def choice(flag):
    f = a.find
    if flag:
        f = b.find
    saved = f
    return saved()
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertEqual([(sym[x], sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                          if kind == "calls" and sym[y][1] == "find"], [])

    def test_python_alias_history_rejects_unproven_targets(self):
        self.put("provider.py", "def find(): pass\n")
        self.put("other.py", "def find(): pass\n")
        self.put("app.py", """import provider, other
alias = provider.find
def conflict():
    global alias
    alias = other.find
def call_global():
    return alias()
def conditional(flag):
    f = provider.find
    if flag:
        f = other.find
    return f()
def deferred():
    f = provider.find
    def callback():
        return f()
    f = other.find
    return callback
def deleted():
    f = provider.find
    f = other.find
    del f
    return f()
def dynamic(unknown):
    f = provider.find
    f = unknown
    return f()
def before():
    chosen = f
    f = provider.find
    f = other.find
    return chosen()
def loop(items):
    f = provider.find
    for f in items:
        pass
    return f()
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: s[3] for s in graph["symbols"]}
        self.assertEqual([(sym[x], sym[y]) for _, x, y, kind, _, _ in graph["edges"]
                          if kind == "calls"], [])

    def test_python_assigned_import_scope_and_rebinding(self):
        import ast
        import symtable

        self.put("pair/__init__.py", "")
        self.put("pair/left.py", "def ping(): return 11\n")
        self.put("pair/right.py", "def ping(): return 22\n")
        source = """from .right import ping
from . import left
import pair.left as mod
import pair.right
def use_named():
    use = ping
    return use(), use()
def use_field():
    ping = left.ping
    return ping()
def use_module():
    mod = pair.right
    return mod.ping()
def use_chain():
    owner = mod
    read = owner.ping
    invoke = read
    return invoke()
def outer():
    saved = ping
    def inner():
        return saved()
    return inner
def conditional(ok):
    if ok:
        use = ping
    return use()
def changed():
    use = ping
    use = other
    return use()
def not_yet():
    use()
    use = ping
def cyclic():
    a = b
    b = a
    return a()
def shadow(ping):
    use = ping
    return use()
def nested():
    saved = ping
    def replace():
        nonlocal saved
        saved = other
    return saved()
def dynamic():
    fn = choose(ping)
    return fn()
def masked():
    mod = pair.right
    mod.ping = other
    return mod.ping()
def delayed():
    def before():
        return later()
    later = ping
    return before
def local():
    from .left import ping
    call = ping
    return call()
"""
        functions = {s.get_name(): s for s in symtable.symtable(source, "client.py", "exec").get_children()}
        self.assertTrue(functions["use_field"].lookup("ping").is_local())
        self.assertTrue(functions["use_module"].lookup("mod").is_local())
        self.assertTrue(functions["outer"].get_children()[0].lookup("saved").is_free())
        self.assertTrue(functions["local"].lookup("ping").is_imported())
        sites = {n.name: n.body[-1].lineno for n in ast.walk(ast.parse(source))
                 if isinstance(n, ast.FunctionDef)}
        self.put("pair/client.py", source)
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[x][1], line, *sym[y]) for _, x, y, kind, line, _ in graph["edges"]
             if kind == "calls" and sym[y][1] == "ping"],
            [(name, sites[name], f"pair/{target}.py", "ping") for name, target in [
                ("use_named", "right"), ("use_named", "right"), ("use_field", "left"),
                ("use_module", "right"), ("use_chain", "left"), ("inner", "right"),
                ("local", "left")]])

    def test_python_assigned_import_rejects_mutated_members(self):
        self.put("lib.py", "def start(): return 1\n")
        self.put("client.py", """import lib
def saved():
    alias = lib
    def inner():
        lib.start = other
        return alias.start()
    return inner
def competing():
    alias = lib
    other_alias = lib
    other_alias.start = other
    return alias.start()
def reflected():
    alias = lib
    setattr(lib, 'start', other)
    return alias.start()
def removed():
    alias = lib
    del lib.start
    return alias.start()
def unpacked(other):
    alias = lib
    twin = lib
    twin.start, val = other, 2
    return alias.start()
def deleted():
    alias = lib
    twin = lib
    del twin.start, twin.work
    return alias.start()
def nested_write(other):
    alias = lib
    twin = lib
    [val, (twin.start, flag)] = [2, (other, True)]
    return alias.start()
def unrelated(other):
    alias = lib
    twin = lib
    twin.work, val = other, 2
    return alias.start()
def untouched():
    alias = lib
    lib.version = 2
    return alias.start()
""")
        cli(self.root, "index")
        self.assertCountEqual([x["name"] for x in cli(self.root, "callers", "start")],
                              ["untouched", "unrelated"])

    def test_python_assigned_import_relinks_on_provider_and_alias_changes(self):
        self.put("left.py", "def ping(): return 1\n")
        src = "from right import ping\ndef run():\n    call = ping\n    return call()\n"
        provider = "def ping(): return 2\n"
        for stage, (text, body, expected) in enumerate([
            (src, provider, "right.py"),
            (src, None, None),
            (src, "def pong(): pass\n", None),
            (src, "from left import ping\n", "left.py"),
            (src, provider, "right.py"),
            (src.replace("call = ping", "call = other"), provider, None),
            (src.replace("call = ping", "call = ping\n    del call"), provider, None),
            (src.replace("call = ping", "call = ping\n    if flag: call = other"), provider, None),
            (src.replace("from right", "from left"), provider, "left.py"),
            (src, provider, "right.py"),
        ]):
            self.put("client.py", text)
            if body is None:
                (self.root / "right.py").unlink()
            else:
                self.put("right.py", body)
            result = cli(self.root, "index" if not stage else "sync")
            self.assertFalse(result["callCoverage"]["exhaustive"])
            self.assertEqual(result["callCoverage"]["unresolvedPythonImportCalls"],
                             int(stage in (1, 2)), stage)
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertEqual([(sym[x][1], *sym[y]) for _, x, y, k, _, _ in graph["edges"]
                              if k == "calls"], [("run", expected, "ping")] if expected else [], stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_python_imports_january_review_variants(self):
        # Same eight spellings and same-line local calls as import_probe.py.
        expected = []
        for suffix, statement, call in [
            ("a", "from dep_a import task_a", "task_a()"),
            ("b", "from dep_b import task_b as renamed_b", "renamed_b()"),
            ("c", "import dep_c", "dep_c.task_c()"),
            ("d", "import dep_d as renamed_d", "renamed_d.task_d()"),
            ("e", "from dep_e import task_e as renamed_e", "local_e() + renamed_e()"),
            ("f", "from dep_f import task_f", "local_f() + task_f()"),
            ("g", "from .dep_g import task_g", "task_g()"),
            ("h", "from .dep_h import task_h as renamed_h", "renamed_h()"),
        ]:
            folder = "pkg/" if suffix in "gh" else ""
            dep, entry = f"{folder}dep_{suffix}.py", f"{folder}entry_{suffix}.py"
            self.put(dep, f"def task_{suffix}(): return 1\n")
            self.put(entry, f"{statement}\n\ndef local_{suffix}(): return 7\n\n"
                     f"def entry_{suffix}(): return {call}\n")
            expected.append((entry, f"entry_{suffix}", dep, f"task_{suffix}", 5))
            if suffix in "ef":
                expected.append((entry, f"entry_{suffix}", entry, f"local_{suffix}", 5))
        self.put("pkg/__init__.py", "")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual([(*sym[e[1]], *sym[e[2]], e[4]) for e in graph["edges"]
                               if e[3] in ("calls", "callback_calls")], expected)

    def test_python_comprehension_targets_do_not_escape_or_mask_first_iterable(self):
        import ast
        import symtable

        self.put("lib.py", "def visit(): return []\n")
        body = """from lib import visit
def collect(xs):
    before = visit()
    values = [visit() for visit in visit() if visit()]
    mapping = {key: visit() for key, visit in xs}
    unique = {visit() for visit in xs}
    deferred = (visit() for visit in xs)
    nested = [visit() for visit in xs for item in visit()]
    return visit()
def assign(xs):
    values = [(visit := other) for other in xs]
    return visit()
def local(xs):
    from lib import visit
    def inner():
        return [visit() for visit in xs], visit()
    return inner
"""
        tree = ast.parse(body)
        comps = [node for node in ast.walk(tree) if isinstance(node, ast.ListComp)]
        self.assertEqual(comps[0].generators[0].iter.func.id, "visit")
        functions = {t.get_name(): t for t in symtable.symtable(body, "consumer.py", "exec").get_children()}
        self.assertTrue(functions["collect"].lookup("visit").is_global())
        self.assertTrue(functions["assign"].lookup("visit").is_local())
        self.assertTrue(functions["local"].get_children()[0].lookup("visit").is_free())
        self.put("consumer.py", body)
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[e[1]][1], e[4], *sym[e[2]]) for e in graph["edges"] if e[3] == "calls"],
            [(caller, line, "lib.py", "visit") for caller, line in
             [("collect", 3), ("collect", 4), ("collect", 9), ("inner", 16)]],
        )

    def test_python_nonlocal_rebinding_invalidates_captured_import_not_siblings(self):
        import symtable

        self.put("lib.py", "def visit(): pass\n")
        self.put("other.py", "def visit(): pass\n")
        body = """from other import visit
def original():
    from lib import visit
    def replace(callback):
        nonlocal visit
        visit = callback
    def captured(): visit()
    return replace, captured
def sibling():
    from lib import visit
    def reader():
        nonlocal visit
        visit()
    def explicit():
        global visit
        visit()
    return reader, explicit
def ordinary(): visit()
"""
        outer, sibling, _ = symtable.symtable(body, "consumer.py", "exec").get_children()
        changed = outer.get_children()[0].lookup("visit")
        self.assertTrue(changed.is_nonlocal() and changed.is_assigned())
        reader, explicit = sibling.get_children()
        self.assertTrue(reader.lookup("visit").is_nonlocal())
        self.assertFalse(reader.lookup("visit").is_assigned())
        self.assertTrue(explicit.lookup("visit").is_declared_global())

        def verify(operation, text, expected):
            self.put("consumer.py", text)
            cli(self.root, operation)
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[e[1]][1], sym[e[2]][0]) for e in graph["edges"]
                 if e[3] == "calls" and sym[e[2]][1] == "visit"], expected)
            if operation == "sync":
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

        stable = [("reader", "lib.py"), ("explicit", "other.py"), ("ordinary", "other.py")]
        verify("index", body, stable)
        verify("sync", body.replace("visit = callback", "pass"), stable + [("captured", "lib.py")])
        verify("sync", body.replace("visit = callback", "del visit"), stable)
        verify("sync", body.replace("nonlocal visit\n        visit = callback", "global visit\n        visit = callback"),
               [("reader", "lib.py"), ("captured", "lib.py")])

    def test_python_directives_follow_defining_scopes_not_declaration_order(self):
        self.put("ops.py", "def visit(): pass\n")
        self.put("backup.py", "def visit(): pass\n")
        self.put("consumer.py", """def early():
    global visit
    visit()
def outer():
    from backup import visit
    def middle():
        nonlocal visit
        def setter(new):
            nonlocal visit
            visit = new
        return setter
    def shadow():
        from ops import visit
        def deep(): visit()
        return deep
    def dynamic(): visit()
    return dynamic, middle, shadow
from ops import visit
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[e[1]][1], sym[e[2]][0]) for e in graph["edges"]
             if e[3] == "calls" and sym[e[2]][1] == "visit"],
            [("early", "ops.py"), ("deep", "ops.py")],
        )

    def test_python_sibling_module_imports_are_not_competing_aliases(self):
        import ast
        import symtable

        for name in ("red", "blue", "green", "redmore"):
            self.put(f"palette/{name}.py", "def paint(): pass\n")
        self.put("other.py", "def paint(): pass\n")
        body = """import palette.red
import palette.blue
def drawing():
    palette.red.paint()
    palette.blue.paint()
    palette.green.paint()
    palette.redmore.paint()
def shadow(palette):
    palette.blue.paint()
def local():
    import palette.green, palette.blue
    palette.red.paint()
    palette.green.paint()
    def sketch(): palette.blue.paint()
    return sketch
def ordered():
    import palette.red
    palette.blue.paint()
    palette.red.paint()
    import palette.blue
    palette.blue.paint()
def collision():
    import palette.red
    import other as palette
    palette.red.paint()
def rebound():
    import palette.red, palette.blue
    palette = None
    palette.blue.paint()
"""
        statements = ast.parse(body).body
        self.assertEqual([stmt.names[0].name for stmt in statements[:2]],
                         ["palette.red", "palette.blue"])
        scopes = symtable.symtable(body, "consumer.py", "exec")
        self.assertTrue(scopes.lookup("palette").is_imported())
        local = next(t for t in scopes.get_children() if t.get_name() == "local")
        self.assertTrue(local.lookup("palette").is_imported())
        self.assertTrue(local.get_children()[0].lookup("palette").is_free())
        self.put("consumer.py", body)
        self.put("repeated.py", "import palette.red\nimport palette.red\ndef twice(): palette.red.paint()\n")
        self.put("conditional.py", "import palette.red\nif enabled: import palette.blue\ndef skip(): palette.red.paint()\n")
        self.put("masked.py", "import palette.red\nimport palette.blue\nfrom other import paint as palette\ndef skip(): palette.red.paint()\n")
        expected = [("drawing", 4, "red"), ("drawing", 5, "blue"),
                    ("local", 13, "green"), ("sketch", 14, "blue"),
                    ("ordered", 19, "red"), ("ordered", 21, "blue"),
                    ("twice", 3, "red")]

        def verify(operation, wanted):
            cli(self.root, operation)
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(sym[e[1]][1], e[4], *sym[e[2]]) for e in graph["edges"] if e[3] == "calls"],
                [(caller, line, f"palette/{name}.py", "paint") for caller, line, name in wanted])
            if operation == "sync":
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

        verify("index", expected)
        (self.root / "palette/blue.py").unlink()
        verify("sync", [row for row in expected if row[-1] != "blue"])
        self.put("palette/blue.py", "def paint(): pass\n")
        verify("sync", expected)
        self.put("palette.py", "def paint(): pass\n")
        verify("sync", [])

    def test_python_assignment_expressions_do_not_hide_an_unrelated_callable(self):
        import symtable

        self.put("remote.py", "def score(): pass\n")
        body = """import remote
def visit(): return 1
visit.flag = True
def key(): return 2
def local(table):
    table[key()] = visit()
    return key()
def factory():
    remote.score().flag = 1
def patched():
    remote.score = None
    remote.score()
def changed():
    visit = None
    visit()
"""
        scope = symtable.symtable(body, "consumer.py", "exec")
        local = next(t for t in scope.get_children() if t.get_name() == "local")
        self.assertTrue(local.lookup("key").is_global())
        self.put("consumer.py", body)
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual(
            [(sym[e[1]][1], e[4], *sym[e[2]]) for e in graph["edges"] if e[3] == "calls"],
            [("local", 6, "consumer.py", "key"), ("local", 6, "consumer.py", "visit"),
             ("local", 7, "consumer.py", "key"), ("factory", 9, "remote.py", "score")])

    def test_python_package_star_requires_proof_of_child_exclusion(self):
        import ast

        self.put("service/__init__.py",
                 "from .public import *\nif enabled:\n    from .optional import *\n")
        self.put("service/optional.py", "__all__ = 'visible',\nvisible = 1\n")
        self.put("service/jobs.py", "def send(): pass\n")
        self.put("service/client.py", "from . import jobs\ndef dispatch(): jobs.send()\n")
        self.put("entry.py", "from service import jobs\ndef direct(): jobs.send()\n"
                 "from service import send\ndef missing(): send()\n")
        public = "__all__ = ('send',)\ndef send(): pass\n"
        self.assertEqual(ast.literal_eval(ast.parse(public).body[0].value), ("send",))
        # A star gives no positive evidence for send, only a possible
        # veto for the explicit child import. Never run these sources.
        for i, (body, allowed) in enumerate([
            (public, True),
            ("__all__ = ['jobs']\njobs = None\n", False),
            (public + "if flag: __all__ += ('jobs',)\n", False),
            (public + "if flag: __all__ += ('other',)\n", True),
            ("__all__ = ['send']\n__all__.append('jobs')\n", False),
            ("__all__ = [dynamic()]\n", False),
            ("__all__ = ('j\\x6fbs',)\n", False),
            ("__all__ = ('__getattr__',)\n", False),
            ("from elsewhere import *\n", False),
            ("__all__ = (\n", False),
            (None, False),
            (public, True),
        ]):
            with self.subTest(body=body):
                if body is None:
                    (self.root / "service/public.py").unlink()
                else:
                    self.put("service/public.py", body)
                cli(self.root, "sync" if i else "index")
                graph = canonical(self.root)
                sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
                calls = [(sym[e[1]][1], *sym[e[2]]) for e in graph["edges"]
                         if e[3] == "calls" and sym[e[1]][1] in ("dispatch", "direct", "missing")]
                self.assertCountEqual(calls, [(name, "service/jobs.py", "send")
                                               for name in ("dispatch", "direct")] if allowed else [])
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_python_package_star_constant_provider_cannot_mask_an_unrelated_module(self):
        self.put("menu/__init__.py", "from menu.constants import *\n")
        self.put("menu/actions.py", "def run(): pass\n")
        self.put("app.py", "from menu import actions\ndef select(): actions.run()\n")
        for i, (source, visible) in enumerate([
            ("YES = ON = 1\nNO = 'off'\n", True),
            ("YES = actions = 1\n", False),
            ("YES = compute()\n", False),
            ("YES = 1\n__all__ = other\n", False),
            ("YES = ON = 1\n", True),
        ]):
            self.put("menu/constants.py", source)
            cli(self.root, "sync" if i else "index")
            self.assertEqual([x["path"] for x in cli(self.root, "callees", "select")],
                             ["menu/actions.py"] if visible else [])
            graph = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_python_package_star_distinguishes_global_reads_from_dynamic_writes(self):
        self.put("panel/__init__.py", "")
        self.put("panel/actions.py", "def run(): pass\n")
        self.put("panel/flags.py", "ON = 1\n")
        self.put("app.py", "from panel import actions\ndef select(): actions.run()\n")
        for i, (extra, expected) in enumerate([
            ("keys = [k for k, v in globals().items()]", True),
            ("def setup(code):\n    sandbox = {}\n    exec(code, sandbox)", True),
            ("globals().update(dynamic)", False),
            ("vars().update(dynamic)", False),
            ("locals().update(dynamic)", False),
            ("exec(code)", False),
            ("def setup(code):\n    exec(code, globals())", False),
            ("def setup(code, env):\n    exec(code, env)", False),
            ("actions = None", False),
            ("", True),
        ]):
            with self.subTest(extra=extra):
                self.put("panel/__init__.py", "from .flags import *\n" + extra + "\n")
                cli(self.root, "sync" if i else "index")
                self.assertEqual([x["path"] for x in cli(self.root, "callees", "select")],
                                 ["panel/actions.py"] if expected else [])
                graph = canonical(self.root)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_python_import_coverage_follows_actual_link_results_not_line_counts(self):
        # Two calls share one source line; a resolved neighbor must not
        # hide a missing target. Deletion invalidates an unchanged importer.
        self.put("a.py", "def query(): pass\n")
        self.put("app.py", "from a import query\nfrom b import report\n"
                 "def run(): query(); report(); report()\n")
        def check(op, unresolved):
            summary = cli(self.root, op)
            self.assertEqual(summary["incomplete"], 0)
            coverage = summary["callCoverage"]
            self.assertIs(coverage["exhaustive"], False)
            self.assertEqual(coverage["unresolvedPythonImportCalls"], unresolved)
            self.assertEqual(cli(self.root, "status")["callCoverage"], coverage)
            graph = canonical(self.root)
            self.assertEqual(cli(self.root, "index")["callCoverage"], coverage)
            self.assertEqual(canonical(self.root), graph)

        check("index", 2)
        self.put("b.py", "def report(): pass\n")
        check("sync", 0)
        self.put("b.py", "def other(): pass\n")
        check("sync", 2)
        self.put("b.py", "def report(): pass\n")
        check("sync", 0)
        (self.root / "a.py").unlink()
        check("sync", 1)
        self.put("app.py", "from b import report as query\ndef run(): query()\n")
        check("sync", 0)
        (self.root / "app.py").unlink()
        (self.root / "b.py").unlink()
        self.assertNotIn("callCoverage", cli(self.root, "sync"))

    def test_python_coverage_and_callers_rollback_together(self):
        self.put("service.py", "def publish(): pass\n")
        self.put("app.py", "from service import publish\ndef update(): publish()\n")
        cli(self.root, "index")
        initial = canonical(self.root)
        (self.root / "service.py").unlink()
        database = self.root / ".bloodgraph/index.sqlite"
        with closing(sqlite3.connect(database)) as db:
            db.execute("""CREATE TRIGGER reject_summary BEFORE UPDATE ON python_coverage
                          BEGIN SELECT RAISE(ABORT, 'summary interrupted'); END""")
        with self.assertRaisesRegex(RuntimeError, "summary interrupted"):
            cli(self.root, "sync")
        self.assertEqual(cli(self.root, "status")["callCoverage"]["unresolvedPythonImportCalls"], 0)
        self.assertEqual(initial, canonical(self.root))
        self.assertEqual([x["name"] for x in cli(self.root, "callers", "publish")], ["update"])
        with closing(sqlite3.connect(database)) as db:
            db.execute("DROP TRIGGER reject_summary")
        self.assertEqual(cli(self.root, "sync")["callCoverage"]["unresolvedPythonImportCalls"], 1)
        self.assertEqual(cli(self.root, "callees", "update"), [])

    def test_python_package_lazy_attribute_excludes_only_proven_names(self):
        import ast
        import symtable

        self.put("pkg/consumer.py", """from . import child
from . import masked
def run(): child.visit()
def dynamic(): masked.visit()
""")
        self.put("pkg/child.py", "def visit(): pass\n")
        self.put("pkg/masked.py", "def visit(): pass\n")
        self.put("elsewhere/child.py", "def visit(): pass\n")
        guard = """def __getattr__(key):
    if key == 'masked':
        return other
    raise AttributeError(key)
"""
        # Verify the bound using CPython syntax and lexical ownership,
        # without importing the package or invoking either hook.
        branch, fallback = ast.parse(guard).body[0].body
        self.assertEqual(ast.literal_eval(branch.test.comparators[0]), "masked")
        self.assertEqual(fallback.exc.func.id, "AttributeError")
        scope = symtable.symtable(guard, "fixture.py", "exec").get_children()[0]
        self.assertEqual(scope.get_parameters(), ("key",))
        self.assertTrue(scope.lookup("AttributeError").is_global())
        for i, (body, expected) in enumerate([
            (guard, True),
            ("from . import child\n" + guard, True),
            (guard.replace("    raise", "    else:\n        raise"), True),
            (guard.replace("return other", "yield other"), False),
            (guard.replace("==", "!="), False),
            (guard.replace("    raise", "    elif key == 'child': return alias\n    else: raise"), False),
            (guard.replace("AttributeError(key)", "AttributeError(change())"), False),
            (guard.replace("'masked'", "anything"), False),
            (guard.replace("raise AttributeError(key)", "return alternate"), False),
            ("@decorate\n" + guard, False),
            ("async " + guard, False),
            ("AttributeError = Custom\n" + guard, False),
            ("child = other\n" + guard, False),
            ("globals().update(values)\n" + guard, False),
            ("def __dir__(): return globals().keys()\n" + guard, True),
            ("def __dir__(): return list(globals())\n" + guard, True),
            ("list = mutate\ndef __dir__(): return list(globals())\n" + guard, False),
            (guard + "__getattr__ = other\n", False),
            (guard, True),
        ]):
            with self.subTest(body=body):
                self.put("pkg/__init__.py", body)
                cli(self.root, "sync" if i else "index")
                graph = canonical(self.root)
                self.assertEqual([x["path"] for x in cli(self.root, "callees", "run")],
                                 ["pkg/child.py"] if expected else [])
                self.assertEqual(cli(self.root, "callees", "dynamic"), [])
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_python_delete_subscript_reads_receiver_without_calling_callback(self):
        self.put("worker.py", """class Worker:
    def boot(self): pass
    def start(self, registry, queue):
        queue(self.boot)
        del registry[self]
""")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: s[4] for s in graph["symbols"]}
        self.assertEqual([(k, line) for _, a, b, k, line, _ in graph["edges"]
                          if sym[a] == "Worker::start" and sym[b] == "Worker::boot"],
                         [("references", 4)])

    def test_python_conditional_provider_is_not_a_guaranteed_fallback(self):
        self.put("plugin/impl.py", "def run(): pass\n")
        self.put("plugin/consumer.py", "from . import impl\ndef use(): impl.run()\n")
        direct = "from . import impl\n"
        alternative = """try:
    import native_backend as impl
except ImportError:
    from . import impl
"""
        for i, body in enumerate((direct, alternative, direct)):
            self.put("plugin/__init__.py", body)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            self.assertEqual([x["path"] for x in cli(self.root, "callees", "use")],
                             [] if body == alternative else ["plugin/impl.py"])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_python_import_writes_and_value_patterns_are_not_rebindings(self):
        import ast
        import symtable

        self.put("service.py", "def current(): pass\ndef replaced(): pass\n")
        self.put("decoy.py", "def current(): pass\ndef replaced(): pass\n")
        body = """import service as lib
lib.flag = False
def assign():
    lib.current().flag = 1
    del lib.current().flag
    lib.current().cfg['key'] = 1
def different():
    lib.flag += 1
    lib.current()
def changed():
    lib.replaced = None
    lib.replaced()
    lib.current()
def removed():
    del lib.replaced
    lib.replaced()
def local():
    lib = obj
    lib.current()
def match_value(item):
    match item:
        case (lib.State.READY | lib.State.DONE):
            lib.current()
def captured(item):
    match item:
        case lib: lib.current()
def closure():
    lib.replaced = obj
    def inner():
        lib.replaced()
"""
        scope = symtable.symtable(body, "consumer.py", "exec")
        for fn in scope.get_children():
            self.assertEqual(fn.lookup("lib").is_local(), fn.get_name() in ("local", "captured"))
        self.assertEqual(sum(isinstance(n, ast.MatchValue) for n in ast.walk(ast.parse(body))), 2)
        for i, (src, lines) in enumerate([
            (body, [4, 5, 6, 9, 13, 23]),
            (body.replace("lib.flag = False", "lib.current = None"), []),
            (body.replace("lib.flag = False", "lib = obj"), []),
            (body, [4, 5, 6, 9, 13, 23]),
        ]):
            self.put("consumer.py", src)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(e[4], *sym[e[2]]) for e in graph["edges"]
                 if e[3] == "calls" and e[0] == "consumer.py"],
                [(line, "service.py", "current") for line in lines])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_python_package_self_import_requires_a_real_unmasked_child(self):
        self.put("entry.py", "from pkg import child\ndef run(): child.visit()\n")
        self.put("pkg/child.py", "def visit(): pass\n")
        self.put("other/child.py", "def visit(): pass\n")
        for i, (body, expected) in enumerate([
            ("from . import child", True),
            ("from . import child\nchild = None", False),
            ("from . import child\ndef __getattr__(name): return None", False),
            ("from . import child", True),
        ]):
            self.put("pkg/__init__.py", body + "\n")
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            self.assertEqual([x["path"] for x in cli(self.root, "callees", "run")],
                             ["pkg/child.py"] if expected else [])
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_python_namespace_imports_respect_file_precedence_and_rebuilds(self):
        # FileFinder checks exactly one search directory. Never load a provider.
        from importlib.machinery import FileFinder, SourceFileLoader

        def spec(directory, name):
            return FileFinder(str(directory), (SourceFileLoader, [".py"])).find_spec(name)

        body = "def serve(): pass\n"
        self.put("acme/jobs/tasks.py", body)
        self.put("flat.py", "from acme import serve\ndef single(): serve()\n")
        self.put("acme/jobs/app.py", """from . import tasks as local
from ..jobs.tasks import serve as invoke
def relative(): local.serve(); invoke()
""")
        self.put("outer.py", """import acme.jobs.tasks as t
def direct(): t.serve()
def via_package():
    from acme.jobs import tasks
    tasks.serve()
def shadow(t): t.serve()
""")
        self.put("bare.py", "import acme.jobs.tasks\ndef bare(): acme.jobs.tasks.serve()\n")
        self.put("unknown.py", "from tasks import serve\ndef missing(): serve()\n")
        self.put("implicit.py", "import acme.jobs\ndef implicit(): acme.jobs.tasks.serve()\n")
        self.put("other/jobs/tasks.py", body)
        self.put("acme/jobs/wrong.py", "from ...jobs.tasks import serve\ndef wrong(): serve()\n")

        def verify(operation, kind):
            target = spec(self.root, "acme")
            if kind == "file":
                self.assertIsNone(target.submodule_search_locations)
            else:
                self.assertEqual(target.loader is None, kind == "namespace")
                jobs = spec(self.root / "acme", "jobs")
                self.assertIsNone(jobs.loader)
                tasks = spec(self.root / "acme/jobs", "tasks")
                self.assertEqual(tasks.origin, str(self.root / "acme/jobs/tasks.py"))
            cli(self.root, operation)
            graph = canonical(self.root)
            sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
            expected = [
                ("relative", 3), ("relative", 3), ("direct", 2),
                ("via_package", 5), ("bare", 2),
            ]
            self.assertCountEqual(
                [(sym[e[1]][1], e[4], *sym[e[2]]) for e in graph["edges"] if e[3] == "calls"],
                [("single", 2, "acme.py", "serve")] if kind == "file" else
                [(caller, line, "acme/jobs/tasks.py", "serve") for caller, line in expected],
            )
            if operation == "sync":
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

        verify("index", "namespace")
        self.put("acme.py", body)
        verify("sync", "file")
        (self.root / "acme.py").unlink()
        verify("sync", "namespace")
        self.put("acme/__init__.py", "")
        verify("sync", "package")
        (self.root / "acme/__init__.py").unlink()
        verify("sync", "namespace")

    def test_python_imports_bind_only_selected_module_and_member(self):
        forms = [
            ("from lib import tick", "tick"),
            ("from lib import tick as go", "go"),
            ("import lib", "lib.tick"),
            ("import lib as api", "api.tick"),
            ("from .lib import tick", "tick"),
            ("from .lib import tick as go", "go"),
            ("from pkg.lib import tick", "tick"),
            ("from pkg import lib", "lib.tick"),
            ("import pkg.lib", "pkg.lib.tick"),
            ("import pkg.lib as sub", "sub.tick"),
            ("from pkg import tick as fire", "fire"),
        ]
        for path in ("lib.py", "pkg/lib.py", "other.py"):
            self.put(path, "def tick(): return 1\n")
        self.put("pkg/__init__.py", "from .lib import tick\n")
        self.put("lib.ts", "export function tick() {}")
        expected = []
        for i, (statement, name) in enumerate(forms):
            path = ("pkg/" if i in (4, 5) else "") + f"entry{i}.py"
            self.put(path, f"{statement}\nasync def invoke{i}():\n    return {name}()\n")
            expected.append((path, f"invoke{i}", "lib.py" if i < 4 else "pkg/lib.py", "tick", 3))
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual([(*sym[e[1]], *sym[e[2]], e[4]) for e in graph["edges"]
                               if e[3] == "calls"], expected)

    def test_python_imports_reject_shadowed_or_ambiguous_names(self):
        self.put("lib.py", "def tick(): return 7\n")
        self.put("decoy.py", "def tick(): return 8\n")
        self.put("app.py", """from lib import tick as go
import lib as service
def direct(): go(); go()
def shadow(go): go()
def capture(go):
    def inner(): go()
    return inner
def reassigned():
    go()
    go = None
def loop(files):
    for service in files: service.tick()
def nested():
    def live(): go()
    return live
def catcher():
    try: pass
    except Exception as go: go()
def local():
    from decoy import tick as go
    go()
def dynamic(): getattr(service, "tick")()
def other():
    service.tick()
""")
        self.put("conditional.py", "if TYPE_CHECKING:\n    from lib import tick\ndef fake(): tick()\n")
        self.put("conflict.py", "from lib import tick\nfrom decoy import tick\ndef fake(): tick()\n")
        self.put("unknown.py", "from absent import tick\ndef fake(): tick()\n")
        self.put("cycle_a.py", "from cycle_b import tick\n")
        self.put("cycle_b.py", "from cycle_a import tick\n")
        self.put("cycled.py", "from cycle_a import tick\ndef fake(): tick()\n")
        self.put("changed.py", """from lib import tick as go
def replace():
    global go
    go = None
def invoke(): go()
""")
        self.put("mask.py", "def tick(): pass\ndef change():\n    global tick\n    tick = None\n")
        self.put("caller.py", "from mask import tick\ndef run(): tick()\n")
        self.put("guard.py", "from lib import tick as act\nif enabled: act = None\ndef use(): act()\n")
        self.put("wildcard.py", "from lib import *\ndef use(): tick()\n")
        self.put("dec.py", "@decorator\ndef tick(): pass\n")
        self.put("wrapped.py", "from dec import tick\ndef use(): tick()\n")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual([(sym[e[1]][1], sym[e[2]][0]) for e in graph["edges"]
                               if e[3] == "calls" and sym[e[2]][1] == "tick"],
                              [("direct", "lib.py")] * 2 + [("live", "lib.py"), ("other", "lib.py"),
                                                            ("local", "decoy.py")])

    def test_python_imports_do_not_fall_back_to_hidden_same_file_functions(self):
        self.put("lib.py", "def tick(): pass\n")
        self.put("app.py", """def tick(): pass
def plain(): tick()
def parameter(tick): tick()
def assigned():
    tick()
    tick = None
def imported():
    from lib import tick
    tick()
def qualified():
    import lib as api
    api.tick()
def deferred():
    from lib import tick
    def nested(): tick()
    return nested
def before():
    tick()
    from lib import tick
def conditional(flag):
    if flag:
        from lib import tick
    tick()
def capturing(tick):
    def hidden(): tick()
    return hidden
def outer():
    def tick(): pass
    tick()
""")
        self.put("conflict.py", "def tick(): pass\nfrom lib import tick\ndef run(): tick()\n")
        self.put("changed.py", "def tick(): pass\ndef run():\n    global tick\n    tick = None\n    tick()\n")
        self.put("sibling.py", "def other():\n    def tick(): pass\ndef run(): tick()\n")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3], s[5]) for s in graph["symbols"]}
        self.assertCountEqual([(sym[e[1]][1], sym[e[2]][0], sym[e[2]][2]) for e in graph["edges"]
                               if e[3] == "calls" and sym[e[2]][1] == "tick"],
                              [("plain", "app.py", 1), ("outer", "app.py", 28),
                               ("imported", "lib.py", 1), ("qualified", "lib.py", 1),
                               ("nested", "lib.py", 1)])

    def test_python_imports_preserve_declared_calls_and_ignore_default_value_names(self):
        self.put("lib.py", "def tick(): pass\n")
        self.put("route.py", """from lib import tick
@route("/view")
def view(): pass
def known(callback=tick):
    tick()
    view()
def masked(tick=tick):
    tick()
""")
        self.put("consumer.py", "from route import view\ndef run(): view()\n")
        self.put("star.py", "def tick(): pass\nfrom lib import *\ndef run(): tick()\n")
        cli(self.root, "index")
        graph = canonical(self.root)
        sym = {s[0]: (s[1], s[3]) for s in graph["symbols"]}
        self.assertCountEqual([(*sym[e[1]], *sym[e[2]], e[4]) for e in graph["edges"]
                               if e[3] == "calls" and sym[e[2]][1] in ("tick", "view")],
                              [("route.py", "known", "lib.py", "tick", 5),
                               ("route.py", "known", "route.py", "view", 6)])

    def test_python_imports_sync_reexports_collisions_and_recovery(self):
        self.put("pkg/__init__.py", "from .service import run as publish\n")
        self.put("app.py", "from pkg import publish\ndef use(): publish()\n")
        self.put("pkg/service.py", "def run(): pass\n")

        def verify(target):
            result = [(r["path"], r["name"]) for r in cli(self.root, "callees", "use")]
            self.assertEqual(result, [(target, "run")] if target else [])
            if target:
                self.assertEqual([r["name"] for r in cli(self.root, "callers", "run")], ["use"])
            graph = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

        cli(self.root, "index")
        verify("pkg/service.py")
        for path, body, target in [
            ("pkg/service.py", None, None),
            ("pkg/service.py", "def run(:\n", None),
            ("pkg/service.py", "def run(): pass\n", "pkg/service.py"),
            ("pkg.py", "def run(): pass\n", None),
            ("pkg.py", None, "pkg/service.py"),
            ("pkg/service.py", None, None),
            ("pkg/new.py", "def run(): pass\n", None),
            ("pkg/__init__.py", "from .new import run as publish\n", "pkg/new.py"),
            ("pkg/new.py", "def run(): pass\nrun = None\n", None),
            ("pkg/new.py", "def run(): pass\n", "pkg/new.py"),
        ]:
            if body is None:
                (self.root / path).unlink()
            else:
                self.put(path, body)
            cli(self.root, "sync")
            verify(target)

    def test_non_null_factory_calls_keep_the_origin_and_exclude_competing_returns(self):
        library = """export class Worker { act() {} }
export class Other { act() {} }
export function make(): Worker | undefined {return new Worker()}
export function either(): Worker | Other {return new Other()}
"""
        self.put("factory.ts", library)
        self.put("main.ts", """import {make, either} from './factory'
class Worker { act() {} }
function use() {
  const x = make()!
  const y = (make())!
  const z = either()!
  x.act()
  y.act()
  z.act()
}
function shadow(make: () => unknown) {
  const x = make()!
  x.act()
}
function conditional(flag: boolean) {
  const x = (flag ? make() : either())!
  x.act()
}
""")

        def check(owner):
            graph = canonical(self.root)
            targets = {s[0]: (s[1], s[4]) for s in graph["symbols"]}
            self.assertCountEqual(
                [(e[4], *targets[e[2]]) for e in graph["edges"]
                 if e[0] == "main.ts" and e[3] == "calls" and targets[e[2]][1].endswith("::act")],
                [(n, "factory.ts", owner + "::act") for n in (7, 8)] if owner else [],
            )
            return graph

        cli(self.root, "index")
        check("Worker")
        for ty, owner in (("Other", "Other"), ("Worker | Other", None), ("Worker", "Worker")):
            self.put("factory.ts", library.replace("Worker | undefined", ty + " | undefined")
                     .replace("return new Worker()", f"return new {owner or 'Other'}()"))
            cli(self.root, "sync")
            before = check(owner)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_asserted_receiver_uses_a_visible_type_not_a_same_named_value(self):
        self.put("types.ts", """export class Worker { ping() {} }
export interface Channel { ping(): void }
""")
        source = """import type * as api from './types'
class Worker { ping() {} }
function ping() {}
class Host {
  source: unknown
  items: unknown[] = []
  send(index: number) {
    (this.source as api.Worker).ping()
    ;(this.items[index] as Worker).ping()
    ;(this.items[index] as api.Channel).ping()
  }
}
function generic<Worker>(values: unknown[]) { (values[0] as Worker).ping() }
function masked(values: unknown[]) { type Worker = any; (values[0] as Worker).ping() }
function union(values: unknown[]) { (values[0] as Worker | api.Worker).ping() }
function missing(values: unknown[]) { (values[0] as api.Missing).ping() }
function staticOnly(values: unknown[]) { (values[0] as typeof Worker).ping() }
function unaffected() { ping() }
"""
        self.put("main.ts", source)

        def check(available):
            graph = canonical(self.root)
            targets = {s[0]: (s[1], s[4]) for s in graph["symbols"]}
            calls = [(e[4], *targets[e[2]]) for e in graph["edges"]
                     if e[0] == "main.ts" and e[3] in ("calls", "callback_calls")]
            expected = [(9, "main.ts", "Worker::ping"), (18, "main.ts", "ping")]
            if available:
                expected.extend([(8, "types.ts", "Worker::ping"),
                                 (10, "types.ts", "Channel::ping")])
            self.assertCountEqual(calls, expected)
            return graph

        cli(self.root, "index")
        check(True)
        for specifier in ("./missing", "./types"):
            self.put("main.ts", source.replace("./types", specifier))
            cli(self.root, "sync")
            incremental = check(specifier == "./types")
            cli(self.root, "index")
            self.assertEqual(incremental, canonical(self.root))

    def test_namespace_pattern_calls_require_a_runtime_import_and_unique_export(self):
        for suffix in ("ts", "js"):
            path, lib = "main." + suffix, "lib." + suffix
            source = """import * as other from './lib'
function tick() {}
function direct() {const {tick}=other; tick()}
function alias() {const {tick: go}=other; go()}
function captured() {const {tick: go}=other; return () => go()}
function hide(other) {const {tick}=other; tick()}
function block(input) {const other=input; const {tick}=other; tick()}
function shadow() {const {tick: go}=other; return go=>go()}
function rebound(input) {let {tick}=other; tick=input; tick()}
function fallback() {const {tick=()=>{}}=other; tick()}
function nested() {const {value:{tick}}=other; tick()}
function missing() {const {absent: tick}=other; tick()}
function loop(items) {for (const other of items) {const {tick}=other; tick()}}
function local() {tick()}
function inner() {function* other() {} const {tick}=other; tick()}
function hoisted(input) {if (input) {var other=input} const {tick}=other; tick()}
function classic(items) {const {tick}=other; for (let tick=items; items;) tick()}
function variant(data) {const {tick}=other; tick()}
function late() {tick(); const {tick}=other}
function swapped() {const {tick}=other; return other => tick()}
function two() {const {tick: go, missing}=other; go()}
"""
            exported = "export function tick() {}"
            self.put(lib, exported)
            self.put(path, source)

            def check(positive):
                graph = canonical(self.root)
                targets = {s[0]: (s[1], s[4]) for s in graph["symbols"]}
                calls = [(e[4], *targets[e[2]]) for e in graph["edges"]
                         if e[0] == path and e[3] in ("calls", "callback_calls")]
                expected = [(14, path, "tick")]
                if positive:
                    expected.extend((line, lib, "tick") for line in (3, 4, 5, 18, 20, 21))
                self.assertCountEqual(calls, expected, suffix)
                return graph

            cli(self.root, "index")
            check(True)
            for file, text, positive in (
                (lib, "export function missing() {}", False),
                (lib, "export const tick=1", False),
                (lib, exported + "\n" + exported, False),
                (lib, exported, True),
                (path, source.replace("import *", "import type *") if suffix == "ts"
                 else source.replace("import * as other", "import other"), False),
                (path, source, True),
            ):
                self.put(file, text)
                cli(self.root, "sync")
                incremental = check(positive)
                cli(self.root, "index")
                self.assertEqual(incremental, canonical(self.root))
            barrel, second = "api." + suffix, "second." + suffix
            self.put(path, source.replace("./lib", "./api"))
            self.put(second, exported)
            for exports, positive in (
                ("export * from './lib'", True),
                ("export * from './lib'\nexport * from './second'", False),
                ("export {tick} from './lib'", True),
            ):
                self.put(barrel, exports)
                cli(self.root, "sync")
                incremental = check(positive)
                cli(self.root, "index")
                self.assertEqual(incremental, canonical(self.root))
            for file in (lib, path, barrel, second):
                (self.root / file).unlink()

    def test_scoped_calls_do_not_reach_a_global_through_local_patterns(self):
        for suffix in ("ts", "js"):
            path = "local." + suffix
            source = """function tick() {}
function destruct(input) { const {tick} = input; tick() }
function array(input) { let [{fn: tick}] = input; return () => tick() }
function loop(items) { for (const tick of items) tick()
  tick() }
function loopAlias(items) { for (let {fn: tick} of items) { (()=>tick())() } }
function caught() { try {} catch (tick) { tick() }
  tick() }
function key(input) { const {tick: other} = input; tick() }
function shadow(items) { for (const tick of items) { { function tick() {} tick() } } }
function other(items) { for (const {tick: cb} of items) tick() }
function outer(input) { { const {tick} = input; tick() }
  tick() }
function unbound() {tick()}
"""
            self.put(path, source)

            def calls():
                graph = canonical(self.root)
                targets = {s[0]: s[4] for s in graph["symbols"]}
                return sorted(
                    (e[4], targets[e[2]]) for e in graph["edges"]
                    if e[0] == path and e[3] in ("calls", "callback_calls")
                )

            cli(self.root, "index")
            self.assertEqual(calls(), [
                (5, "tick"), (8, "tick"), (9, "tick"), (10, "shadow::tick"),
                (11, "tick"), (13, "tick"), (14, "tick"),
            ], suffix)
            for changed in (source.replace("const {tick}", "const {tick: other}"), source):
                self.put(path, changed)
                cli(self.root, "sync")
                self.assertEqual((2, "tick") in calls(), changed != source)
                before = canonical(self.root)
                cli(self.root, "index")
                self.assertEqual(before, canonical(self.root))
            (self.root / path).unlink()

    def test_destructured_parameter_calls_follow_values_not_keys(self):
        for suffix in ("ts", "js"):
            path = "source." + suffix
            body = """import {hook} from './lib'
function run() {}
function plain({run}) {run()}
function alias({apply: run}) {run()}
function key({run: other}) {run()}
function nested({opts: {callback: hook}}) {return () => hook()}
const inside = ([,run]) => run()
function fallback({run = hook}) {run()}
function viaDefault({cb: run = hook}) {run()}
function right({cb = run}) {run()}
function computed({[run.name]: cb}) {run()}
function nestedScope({run}) { { function run(){}; run() } }
function actual() {run();hook()}
"""
            self.put("lib." + suffix, "export function hook() {}")
            self.put(path, body)
            cli(self.root, "index")

            def lines():
                return sorted(
                    e[4] for e in canonical(self.root)["edges"]
                    if e[0] == path and e[3] in ("calls", "callback_calls")
                )

            self.assertEqual(lines(), [5, 10, 11, 12, 13, 13], suffix)
            for changed in (body.replace("{apply: run}", "{run: apply}"), body):
                self.put(path, changed)
                cli(self.root, "sync")
                self.assertEqual(lines().count(4), int(changed != body))
                fresh = canonical(self.root)
                cli(self.root, "index")
                self.assertEqual(canonical(self.root), fresh)
            for name in (path, "lib." + suffix):
                (self.root / name).unlink()

    def test_plain_parameter_calls_do_not_reach_global_or_imported_functions(self):
        for suffix in ("ts", "js"):
            annotation = ": () => void" if suffix == "ts" else ""
            self.put("remote." + suffix, "export function consume(){}")
            body = """import {consume} from './remote'
function collect() {}
function invoke(collectTYPE){collect()}
function outer(collectTYPE){return () => collect()}
function actual(){collect()}
const inline = (collectTYPE) => collect()
function forEach(items){items.map(collect=>collect())}
function nested(collectTYPE){ function child(){function collect(){};collect()} }
function imported(consumeTYPE){consume()}
function use(){consume()}
function replace(collectTYPE){ { function collect(){}; collect() } }
""".replace("TYPE", annotation)
            path = "app." + suffix
            self.put(path, body)
            cli(self.root, "index")
            def calls():
                graph = canonical(self.root)
                return sorted(e[4] for e in graph["edges"] if e[0] == path
                              and e[3] in ("calls", "callback_calls"))
            self.assertEqual(calls(), [5, 8, 10, 11], suffix)
            self.put(path, body.replace(f"invoke(collect{annotation})", "invoke()"))
            cli(self.root, "sync")
            self.assertEqual(calls(), [3, 5, 8, 10, 11], suffix)
            changed = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(changed, canonical(self.root))
            self.put(path, body)
            cli(self.root, "sync")
            self.assertEqual(calls(), [5, 8, 10, 11], suffix)
            for name in (path, "remote." + suffix):
                (self.root / name).unlink()

    def test_default_callback_parameter_hides_unrelated_global_and_import(self):
        for suffix in ("ts", "js"):
            source = """export function collect(){return 0}
export function fallback(){return 1}
export function invoke(collect=fallback){return collect()}
export function forward(collect=fallback){return [1].map(()=>collect())}
export function genuine(){return collect()}
export function nested(collect=fallback){function inner(){function collect(){return 2} return collect()} return inner()}
"""
            self.put("demo." + suffix, source)
            self.put(
                "use." + suffix,
                """import {collect as choice,fallback} from './demo'
export const local = (choice=fallback)=>choice()
export function imported(){return choice()}
""",
            )
            cli(self.root, "index")
            for name in ("invoke", "forward", "local"):
                self.assertEqual(cli(self.root, "callees", name), [], (suffix, name))
            for name in ("genuine", "imported", "inner"):
                self.assertEqual(
                    [x["name"] for x in cli(self.root, "callees", name)], ["collect"]
                )
            self.put(
                "demo." + suffix, source.replace("invoke(collect=fallback)", "invoke()")
            )
            cli(self.root, "sync")
            self.assertEqual(
                [x["name"] for x in cli(self.root, "callees", "invoke")], ["collect"]
            )
            graph = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))
            self.put("demo." + suffix, source)
            cli(self.root, "sync")
            self.assertEqual(cli(self.root, "callees", "invoke"), [])
            graph = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))
            (self.root / ("demo." + suffix)).unlink()
            (self.root / ("use." + suffix)).unlink()

    def test_callbacks_keep_lexical_owner_but_not_direct_call_status(self):
        self.put("remote.ts", "export function remote() {}")
        self.put(
            "callbacks.ts",
            """import * as widget from './remote'
function leaf() {}
function mixed() {leaf(); [1].map(() => leaf())}
function nested(){ [1].map(() => [2].map(() => leaf())) }
function ordinary(){ [1].map(function(){ leaf() }); }
function inner(){ [1].map(() => {function named(){ leaf() } named()}) }
function namedArrow(){ const go = () => leaf(); go() }
function other(){ [1].map(() => widget.remote()) }
class Example { run(){ [1].map(() => this.draw()) } draw(){} }
function parent(){ nested() }
""",
        )
        cli(self.root, "index")

        def flags(op, name):
            return {x["name"]: x["via_callback"] for x in cli(self.root, op, name)}

        self.assertEqual(
            flags("callers", "leaf"),
            {
                "mixed": False,
                "nested": True,
                "ordinary": True,
                "named": False,
                "go": False,
            },
        )
        self.assertTrue(flags("impact", "leaf")["parent"])
        self.assertEqual(flags("callees", "Example::run"), {"draw": True})
        self.assertEqual(flags("callees", "other"), {"remote": True})
        shown = sp.check_output([APP, "callers", "leaf"], cwd=self.root, text=True)
        self.assertIn("function[callback] nested", shown)
        self.assertIn("function mixed", shown)
        self.assertTrue(cli(self.root, "path", "parent", "leaf"))
        context = json.loads(
            sp.check_output([APP, "context", "nested", "-f", "json"], cwd=self.root)
        )
        self.assertIn("callback_calls", [x["kind"] for x in context["edges"]])
        self.put("callbacks.ts", "function leaf(){} function nested(){leaf()}")
        cli(self.root, "sync")
        self.assertEqual(flags("callers", "leaf"), {"nested": False})
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_graph_fan_in(self):
        self.put("api.ts", "export function render() {}")
        for i in range(103):
            self.put(
                f"c{i}.ts",
                f"import {{ render }} from './api'; function call{i}() {{ render() }}",
            )
        cli(self.root, "index")
        display = sp.check_output([APP, "callers", "render"], cwd=self.root)
        self.assertIn(b"3 matches omitted", display)
        self.assertEqual(display.count(b"  function "), 100)
        self.assertLessEqual(len(display), 16000)

    def test_returned_fields_are_not_calls_or_local_bindings(self):
        self.put(
            "deferred.ts",
            """function tick(){}
function ready(){}
function mark(){}
function build(){
  return {
    immediate: ready(),
    schedule: (n = tick()) => mark(),
    asyncRun: async () => tick(),
    nested: { later: function () { mark() } },
  }
}
function outside(){ schedule() }
function stale(){ return { run: () => tick() }; run() }
""",
        )
        cli(self.root, "index")

        def targets(name):
            return sorted(x["name"] for x in cli(self.root, "callees", name))

        self.assertEqual(targets("build"), ["ready"])
        self.assertEqual(targets("schedule"), ["mark", "tick"])
        self.assertEqual(targets("asyncRun"), ["tick"])
        self.assertEqual(targets("later"), ["mark"])
        self.assertEqual(targets("outside"), [])
        self.assertEqual(targets("stale"), [])
        self.assertEqual(
            sorted(x["name"] for x in cli(self.root, "callers", "tick")),
            ["asyncRun", "run", "schedule"],
        )
        self.put(
            "deferred.ts",
            "function tick(){} function build(){return {schedule:tick()}}",
        )
        cli(self.root, "sync")
        self.assertEqual(targets("build"), ["tick"])
        self.assertFalse(cli(self.root, "node", "schedule"))
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_inline_method_boundaries(self):
        self.put(
            "handlers.ts",
            """function tick(){}
function update(){}
function create(){
  return {
    schedule() { tick() },
    async updateLater() { update() },
  }
}
class Watcher {
  constructor(callbacks: unknown) {}
}
const watch = new Watcher({
  callback() { tick() },
  next() { update() },
})
""",
        )
        cli(self.root, "index")
        self.assertEqual(
            sorted(x["name"] for x in cli(self.root, "callers", "tick")),
            ["callback", "schedule"],
        )
        self.assertEqual(
            sorted(x["name"] for x in cli(self.root, "callers", "update")),
            ["next", "updateLater"],
        )
        self.assertEqual(cli(self.root, "callees", "create"), [])
        self.assertEqual(
            [x["name"] for x in cli(self.root, "callees", "callback")], ["tick"]
        )
        self.assertEqual(
            cli(self.root, "node", "updateLater")[0]["body"],
            "async updateLater() { update() }",
        )

    def test_module_const_and_default_exports(self):
        self.put(
            "service.ts",
            "export default class Service { flush() {} }\nexport function reset(){}",
        )
        self.put("proxy.ts", "export { default as Proxied } from './service'")
        self.put(
            "app.ts",
            """import Driver, { reset } from './service'
import { Proxied } from './proxy'
const queue = new Driver()
function run() { queue.flush(); reset() }
function fresh() { new Proxied().flush() }
function local(queue: unknown) { queue.flush() }
function shadow() { const queue = factory(); queue.flush() }
""",
        )
        self.put(
            "wrong.ts",
            """import { Service } from './service'
import type Driver from './service'
function invalid() { new Service().flush(); new Driver().flush() }
function typed(v: Driver) { v.flush() }
""",
        )
        cli(self.root, "index")

        def calls(key):
            return sorted(x["qualified"] for x in cli(self.root, "callees", key))

        self.assertEqual(calls("run"), ["Service::flush", "reset"])
        self.assertEqual(calls("fresh"), ["Service::flush"])
        self.assertEqual(calls("typed"), ["Service::flush"])
        for name in ["local", "shadow", "invalid"]:
            self.assertEqual(calls(name), [])
        self.put(
            "service.ts",
            "export class Service { flush() {} }\nexport function reset(){}",
        )
        cli(self.root, "sync")
        self.assertEqual(calls("run"), ["reset"])
        self.assertEqual(calls("fresh"), [])
        self.assertEqual(calls("typed"), [])
        self.assertEqual(calls("invalid"), ["Service::flush"])
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_rank_method_over_uninitialized_variable(self):
        self.put(
            "a.ts",
            "let readResult: (value: string) => string; function run() { readResult('a') }",
        )
        self.put("b.ts", "class Parser { readResult(value: string) { return value } }")
        cli(self.root, "index")
        self.assertEqual(
            cli(self.root, "query", "readResult")[0]["qualified"], "Parser::readResult"
        )

    def test_consensus_on_fallback_calls(self):
        self.put("print.ts", "export class Printer { print(){} }")
        derived = "import { Printer as Parent } from './print'; export class Color extends Parent {}"
        self.put("color.ts", derived)
        self.put(
            "user.ts",
            """import type { Color as Driver } from './color'
import { Printer } from './print'
let user: Driver | undefined
const system = new Printer()
function dispatch() { const target = user ?? system; target.print() }
function dynamic(user: any) { const target = user ?? system; target.print() }
function reversed() { const target = system ?? user; target.print() }
function local() { const user = source(); const target = user ?? system; target.print() }
function changed() { let target = user ?? system; target = source(); target.print() }
function ambiguous() { const target = other ?? system; target.print() }
""",
        )
        cli(self.root, "index")
        self.assertEqual(
            [x["name"] for x in cli(self.root, "callers", "Printer::print")],
            ["dispatch"],
        )
        self.put("color.ts", derived.replace("{}", "{ print(){} }"))
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "dispatch"))
        self.put("color.ts", derived.replace(" extends Parent", ""))
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "dispatch"))
        self.put("color.ts", derived)
        cli(self.root, "sync")
        self.assertEqual(
            [x["qualified"] for x in cli(self.root, "callees", "dispatch")],
            ["Printer::print"],
        )
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_scoped_constructions(self):
        for file in (Path(__file__).parent / "fixtures/receivers").glob("*.ts"):
            self.put(file.name, file.read_text())
        self.put(
            "negative.ts",
            """import {Color as Ink, Brush} from './api';
import type {Paint as NoValue} from './paint';
class Service {
    constructor(item: Brush) {}
    private tip = new Brush();
    ordinary() { this.item.apply() }
    static wrongSide() { this.tip.apply() }
}
function missingValue() { new NoValue().apply() }
function factory() { const item = wrap(new Ink()); item.apply() }
function dynamic(Ink: any) { new Ink().apply() }
function localCtor() { const Ink = dynamicFactory(); new Ink().apply() }
function localShadow(item: Brush) { { const item = dynamicFactory(); item.apply(); } }
function changed() { let item = new Ink(); item = new Brush(); item.apply() }
function escaped() { { const item = new Brush() } item.apply() }
""",
        )
        cli(self.root, "index")
        for key in [
            "Service::ordinary",
            "Service::wrongSide",
            "missingValue",
            "factory",
            "dynamic",
            "localCtor",
            "localShadow",
            "changed",
            "escaped",
        ]:
            with self.subTest(key=key):
                self.assertEqual(cli(self.root, "callees", key), [])

        def calls(key):
            return sorted(
                (s["path"], s["first"]) for s in cli(self.root, "callees", key)
            )

        first = ("paint.ts", 2)
        second = ("paint.ts", 6)
        for key in ["paintNow", "paintLocal", "Poster::plotTip", "paintOptional"]:
            self.assertEqual(calls(key), [first])
        self.assertEqual(calls("paintStatic"), [("paint.ts", 3)])
        self.assertEqual(calls("paintBlocks"), [first, second])
        self.assertEqual(calls("paintShadow"), [("entry.ts", 5), second])
        for key in ["paintInjected", "Poster::plotBrush"]:
            self.assertEqual(calls(key), [second])
        self.put("api.ts", "export { Brush as Color } from './paint';")
        cli(self.root, "sync")
        self.assertEqual(calls("paintLocal"), [second])
        self.assertEqual(calls("Poster::plotBrush"), [])
        self.assertEqual(calls("Poster::plotTip"), [first])
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_repeated_receiver_sites_keep_scope_kind_and_multiplicity(self):
        self.put("a.ts", "export class First { run() {} }")
        self.put("b.ts", "export class Second { run() {} }")
        self.put("c.ts", "export class Other {}")
        for label, module, owner in [
            ("alpha", "a", "First"),
            ("beta", "b", "Second"),
            ("missing", "c", "Other"),
        ]:
            self.put(
                label + ".ts",
                f"""import type {{{owner} as Port}} from './{module}';
export function {label}(p: Port) {{
    p.run(); p.run();
    defer(() => p.run());
    p.run();
}}
""",
            )

        def sites():
            with closing(sqlite3.connect(self.root / ".bloodgraph/index.sqlite")) as db:
                return sorted(
                    db.execute("""
                 SELECT caller.name, target.path, e.kind, e.line FROM edges e
                  JOIN symbols caller ON caller.id=e.src
                  JOIN symbols target ON target.id=e.dst
                 WHERE target.name='run' AND e.kind IN ('calls','callback_calls')
                """)
                )

        def expected(caller, path):
            return [(caller, path, "calls", line) for line in (3, 3, 5)] + [
                (caller, path, "callback_calls", 4)
            ]

        cli(self.root, "index")
        self.assertEqual(
            sites(), sorted(expected("alpha", "a.ts") + expected("beta", "b.ts"))
        )
        self.put("a.ts", "export class First {}")
        self.put("c.ts", "export class Other { run() {} }")
        cli(self.root, "sync")
        self.assertEqual(
            sites(), sorted(expected("beta", "b.ts") + expected("missing", "c.ts"))
        )
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_typed_locals_and_lexical_capture(self):
        self.put("types.ts", "export interface Channel<T> { post(value: T): void }")
        self.put(
            "app.ts",
            """import type {Channel as Service} from './types';
class Real { post(value: number) {} }
function outer(port: Service<number> | undefined) {
    function inner() {port?.post(1)}
    function swap(port: Real) {port.post(1)}
    function masked(port: any) {port.post(1)}
    function destructured({port}: any) {port.post(1)}
    function redeclared() {const port = unknown(); port.post(1)}
    function nested() {
        const invoke = () => port!.post(1);
        return invoke;
    }
    function catches() {try {} catch(port) {port.post(1)}}
}
interface Group { port: Service<number> }
function cbDefault(port: Service<number> = preferred) {timer(() => port.post(1))}
function cbSibling(port: Service<number>, flags = Flags.none) {timer(() => port.post(1))}
function cbGroup({port}: Group) {timer(() => port.post(1))}
function cbMask(port: Service<number>) {timer(port => port.post(1))}
function cbTyped(port: Service<number>) {timer((port: Real) => port.post(1))}
function cbInner(port: Service<number>) {timer(() => {const port = unknown(); port.post(1)})}
function cbNested(port: Service<number>) {timer(port => timer(() => port.post(1)))}
function typedLocal() {
    const port: Service<number> = new Real();
    port.post(1);
}
function held() {
    let port: Service<number> | null = null;
    port = new Real();
    if (port) {port.post(1)}
    function later() {port?.post(1)}
}
function localType() {
    type Service = Real;
    const port: Service = new Real();
    port.post(1);
}
function generic<Service>(port: Service) {function blocked() {port.post(1)}}
function choices(port: Service<number> | Real) {function ambiguous() {port.post(1)}}
function before() {port.post(1); const port: Service<number> = new Real()}
function clash() { const port: Real = new Real(); {const port: any = unknown(); port.post(1)} }
""",
        )
        cli(self.root, "index")

        def owners(name):
            return sorted(
                x["qualified"]
                for x in cli(self.root, "callees", name)
                if x["name"] == "post"
            )

        for key in ["inner", "invoke", "typedLocal", "held", "later"]:
            with self.subTest(key=key):
                self.assertEqual(owners(key), ["Channel::post"])
        for key, expected in [
            ("cbDefault", ["Channel::post"]),
            ("cbSibling", ["Channel::post"]),
            ("cbGroup", ["Channel::post"]),
            ("cbTyped", ["Real::post"]),
            ("cbMask", []),
            ("cbInner", []),
            ("cbNested", []),
        ]:
            with self.subTest(key=key):
                self.assertEqual(owners(key), expected)
        self.assertEqual(owners("swap"), ["Real::post"])
        for key in [
            "masked",
            "destructured",
            "redeclared",
            "catches",
            "localType",
            "blocked",
            "ambiguous",
            "before",
            "clash",
        ]:
            with self.subTest(key=key):
                self.assertEqual(owners(key), [])
        self.put("types.ts", "export interface Channel<T> { cancel(): void }")
        cli(self.root, "sync")
        self.assertEqual(owners("inner"), [])
        self.assertEqual(owners("held"), [])
        self.assertEqual(owners("swap"), ["Real::post"])
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_typed_parameter_chains(self):
        self.put("impl.ts", "export class Store { renderDoc() {} }")
        self.put(
            "types.ts",
            """import type { Store as Remote } from './impl';
export type Host = { view: Remote; other: Remote | string; };
""",
        )
        self.put(
            "app.ts",
            """import type { Host as Panel } from './types';
import type { Store as View } from './impl';
class Store { renderDoc() {} }
type Page = { view: View; };
function direct(filter: Pick<State, "a,b">, store: View) {store.renderDoc()}
function draw(
  // comment with ), " and <
  flag: boolean, page: Page
) {page.view.renderDoc()}
function remote(panel: Panel) {panel.view.renderDoc()}
function unknown(panel: Panel) {panel.other.renderDoc()}
function deep(panel: Panel) {panel.view.child.renderDoc()}
function shadow(panel: string) {panel.view.renderDoc()}
function ambiguous(panel: Page | Panel) {panel.view.renderDoc()}
""",
        )
        cli(self.root, "index")
        for key in ["direct", "draw", "remote"]:
            with self.subTest(key=key):
                self.assertEqual(
                    [x["path"] for x in cli(self.root, "callees", key)], ["impl.ts"]
                )
        for key in ["unknown", "deep", "shadow", "ambiguous"]:
            self.assertFalse(cli(self.root, "callees", key), key)
        self.put("types.ts", "export type Host = { view: string };")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "remote"))
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_constructed_import_fields(self):
        self.put("lib.ts", "export class Cache { clear(){} static flush(){} }")
        self.put(
            "state.ts",
            """import {Cache as Local} from './lib';
class Registry {
  readonly cache = new Local(this);
  wrapped = decorate(new Local(this));
  static shared = new Local();
}
export const registry = new Registry();
export const unknown = factory(new Registry());
""",
        )
        self.put("api.ts", "export { registry as shared, unknown } from './state';")
        self.put(
            "app.ts",
            """import {shared as app, unknown} from './api';
function refresh(...options:string[]){app.cache.clear()}
function wrapped(){app.wrapped.clear()}
function invalid(){app.shared.clear()}
function wrong(){app.cache.flush()}
function opaque(){unknown.cache.clear()}
function shadow(app: string){app.cache.clear()}
""",
        )
        cli(self.root, "index")
        self.assertEqual(
            [x["name"] for x in cli(self.root, "callers", "Cache::clear")], ["refresh"]
        )
        self.assertEqual(cli(self.root, "callees", "wrong"), [])
        self.put("lib.ts", "export class Cache { reset(){} }")
        cli(self.root, "sync")
        self.assertEqual(cli(self.root, "callees", "refresh"), [])
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_nullable_and_generic_receivers(self):
        self.put("remote.ts", "export class Ledger<T> { post(value:T){} }")
        self.put(
            "app.ts",
            """import type { Ledger as Book } from "./remote";
class Other { post(n:number){} }
class Folder {
  constructor(private book: Book<number> | null = null) {}
  send() { this.book?.post(1) }
}
class Desk {
  book: Book<number> | undefined;
  save() { this.book?.post(2) }
}
function forward(book: Book<number>) { book.post(3) }
function maybe(book: null | Book<number>) { book?.post(4) }
function two(book: Other | Book<number>) { book.post(5) }
function composite(book: Book<number> & Other) { book.post(6) }
function callable(book: () => Book<number>) { book().post(7) }
""",
        )
        cli(self.root, "index")
        for caller in ("Folder::send", "Desk::save", "forward", "maybe"):
            with self.subTest(caller=caller):
                self.assertEqual(
                    [x["qualified"] for x in cli(self.root, "callees", caller)],
                    ["Ledger::post"],
                )
        for caller in ("two", "composite", "callable"):
            self.assertFalse(cli(self.root, "callees", caller), caller)
        self.put("remote.ts", "export class Ledger<T> { replace(value:T){} }")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "Folder::send"))
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(canonical(self.root), synced)

    def test_getter_result_uses_declaring_scope(self):
        self.put("remote.ts", "export class Ledger<T> { post(){} }")
        owner = """import type {Ledger as Book} from './remote';
export class Desk {
  get book(): Book<number> | undefined { return undefined }
  save() { this.book?.post() }
}
class Ordinary {
  book(): Book<number> { throw Error() }
  bad() { this.book.post() }
}
class Pair {
  get book(): Book<number> { throw Error() }
  set book(value: Book<number>) {}
  bad() { this.book.post() }
}
class Static {
  static get book(): Book<number> { throw Error() }
  bad() { this.book.post() }
}
class Alias<Book> {
  get book(): Book { throw Error() }
  bad() { this.book.post() }
}
class Other { post(){} }
class Either {
  get book(): Book<number> | Other { throw Error() }
  bad() { this.book.post() }
}
"""
        self.put("office.ts", owner)
        self.put(
            "app.ts",
            """import {Desk} from './office';
class Book { post(){} }
class Branch extends Desk { publish() { this.book?.post() } }
class Shadow extends Desk {
  book() { return new Book() }
  bad() { this.book.post() }
}
""",
        )
        cli(self.root, "index")
        for caller in ("Desk::save", "Branch::publish"):
            self.assertEqual(
                [
                    (x["path"], x["qualified"])
                    for x in cli(self.root, "callees", caller)
                ],
                [("remote.ts", "Ledger::post")],
                caller,
            )
        for name in ("Static", "Pair", "Alias", "Ordinary", "Either", "Shadow"):
            self.assertFalse(cli(self.root, "callees", name + "::bad"), name)
        self.put("office.ts", owner.replace("get book()", "book()"))
        cli(self.root, "sync")
        for caller in ("Desk::save", "Branch::publish"):
            self.assertFalse(cli(self.root, "callees", caller))
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(canonical(self.root), synced)

    def test_generic_arguments_do_not_change_the_receiver(self):
        self.put("remote.ts", "export class Ledger<T> { post(){} }")
        self.put(
            "app.ts",
            """import type { Ledger as Book } from "./remote";
class Other<T> { post(){} }
class Pair<A, B> {}
class Shelf {
  book?: Book<Pair<number, string[]>>;
  send() { this.book?.post() }
}
function nested(book: Book<Pair<number, Pair<string, number>>>) { book.post() }
function arrayArg(book: null | Book<number[][]>) { book?.post() }
function arrayReceiver(book: Book<number>[]) { book.post() }
function either(book: Book<Pair<number, string>> | Other<number>) { book.post() }
function combined(book: Book<number> & Other<number>) { book.post() }
""",
        )
        cli(self.root, "index")
        for caller in ("nested", "arrayArg", "Shelf::send"):
            with self.subTest(caller=caller):
                self.assertEqual(
                    [
                        (x["path"], x["qualified"])
                        for x in cli(self.root, "callees", caller)
                    ],
                    [("remote.ts", "Ledger::post")],
                )
        for caller in ("arrayReceiver", "either", "combined"):
            self.assertFalse(cli(self.root, "callees", caller), caller)
        self.put("remote.ts", "export class Ledger<T> { close(){} }")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "nested"))
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(canonical(self.root), synced)

    def test_structural_fields_and_defaults(self):
        self.put("remote.ts", "export class Worker { act() {} }")
        schema = """import type { Worker as Handler } from './remote';
export interface Page { tool: Handler; }
export type Widget = { tool: Handler; };
export interface Mixed { tool: Handler | Date; }
"""
        self.put("schema.ts", schema)
        self.put(
            "use.ts",
            """import type { Page, Widget, Mixed } from './schema';
class Handler { act() {} }
function viaPage(p: Page) { p.tool.act() }
function viaWidget(w: Widget) { w.tool.act() }
function uncertain(p: Mixed) { p.tool.act() }
function direct(h: Handler, opts?: { /** ' , ) */ label: string }) { h.act() }
function withSet(h: Handler, ids = new Set()) { h.act() }
const config = { value: "hi" };
function choose(s: string) { return s.length }
class Owner {
 constructor(private h: Handler, count = choose(config.value), fn = () => {}) {}
 invoke() { this.h.act() }
}
function masked(h = new Handler()) { h.act() }
function invalidUnion(h: Handler | Date) { h.act() }
""",
        )
        cli(self.root, "index")

        def targets(name):
            return [
                x["path"] for x in cli(self.root, "callees", name) if x["name"] == "act"
            ]

        for caller in ("viaPage", "viaWidget"):
            with self.subTest(caller=caller):
                self.assertEqual(targets(caller), ["remote.ts"])
        for caller in ("direct", "withSet", "Owner::invoke"):
            with self.subTest(caller=caller):
                self.assertEqual(targets(caller), ["use.ts"])
        for caller in ("uncertain", "masked", "invalidUnion"):
            self.assertEqual(targets(caller), [], caller)
        self.put("schema.ts", schema.replace("tool: Handler;", "tool: Date;"))
        cli(self.root, "sync")
        self.assertEqual(targets("viaPage"), [])
        self.assertEqual(targets("viaWidget"), [])
        synced = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(canonical(self.root), synced)

    def test_flat_parameter_patterns_and_annotated_defaults(self):
        self.put("remote.ts", "export class Ledger { post() {} }")
        self.put(
            "types.ts",
            """import type {Ledger as Owner} from './remote';
export interface Page { account: Owner; }
export type Ambiguous = { account: Owner | Date };""",
        )
        self.put(
            "app.ts",
            """import type { Page, Ambiguous } from './types';
import {Ledger} from './remote';
class Owner { post() {} }
function withFlags(l: Ledger, { slow = false, log = true, }: { slow?: boolean, log?: boolean }) { l.post() }
function withRest({text, ...extras}: { text: string }, l: Ledger) { l.post() }
function renamed({account: l}: Page) { l.post() }
function direct({account}: Page) { account.post() }
function uncertain({account}: Ambiguous) { account.post() }
function wrong({account: other}: Page) { account.post() }
function unrelated({account: other}: Page, account: Owner) { account.post() }
function shadow({account: Ledger}: Page) { Ledger.post() }
function reject({account = new Owner()}: Page) { account.post() }
function arrayPattern([account]: Ledger[]) { account.post() }
function maskedObject({ ...account }: Page) { account.post() }
function maskedDefault({account = missing}: Page) { account.post() }
function unsupported({deep: {account}}: {deep: Page}) { account.post() }
function untyped({account}: any) { account.post() }
function withDefault(l: Ledger = new Ledger()) { l.post() }
class Client {
  fallback: Ledger;
  go(l: Ledger = this.fallback) { l.post() }
}
""",
        )
        cli(self.root, "index")

        def targets(name):
            return [
                x["path"]
                for x in cli(self.root, "callees", name)
                if x["name"] == "post"
            ]

        for caller in (
            "withFlags",
            "withRest",
            "renamed",
            "direct",
            "shadow",
            "withDefault",
            "Client::go",
        ):
            with self.subTest(caller=caller):
                self.assertEqual(targets(caller), ["remote.ts"])
        for caller in (
            "uncertain",
            "wrong",
            "reject",
            "unsupported",
            "untyped",
            "arrayPattern",
            "maskedObject",
            "maskedDefault",
        ):
            with self.subTest(caller=caller):
                self.assertEqual(targets(caller), [])
        self.assertEqual(targets("unrelated"), ["app.ts"])
        self.put("types.ts", "export interface Page { account: Date; }")
        cli(self.root, "sync")
        self.assertFalse(targets("renamed"))
        self.assertFalse(targets("direct"))
        after = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(after, canonical(self.root))

    def test_imported_typed_fields(self):
        self.put("real.ts", "export class Store { renderDoc() {} }")
        self.put("barrel.ts", "export { Store as Renderer } from './real';")
        self.put(
            "app.ts",
            """import { Renderer as Remote } from './barrel';
class Store { renderDoc() {} }
class Page {
  private view: Remote;
  private choice: Remote | Store;
  draw(){this.view.renderDoc()}
  unknown(){this.choice.renderDoc()}
  guess(){this.other.renderDoc()}
}
function useStore(view: Remote) {view.renderDoc()}
""",
        )
        cli(self.root, "index")
        for key in ["Page::draw", "useStore"]:
            self.assertEqual(
                [x["path"] for x in cli(self.root, "callees", key)], ["real.ts"], key
            )
        for key in ["Page::unknown", "Page::guess"]:
            self.assertFalse(cli(self.root, "callees", key))
        self.put("barrel.ts", "export class Renderer { renderDoc() {} }")
        cli(self.root, "sync")
        self.assertEqual(
            [x["path"] for x in cli(self.root, "callees", "Page::draw")], ["barrel.ts"]
        )
        (self.root / "barrel.ts").unlink()
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "callees", "Page::draw"))

    def test_rank_concrete_method_over_interface(self):
        self.put(
            "api.ts",
            """interface Render { renderDoc(): void; }
function draw(view: Render){ view.renderDoc() }
class Page { renderDoc() {} }
""",
        )
        cli(self.root, "index")
        hits = cli(self.root, "query", "renderDoc")
        self.assertEqual(
            [x["qualified"] for x in hits], ["Page::renderDoc", "Render::renderDoc"]
        )
        self.assertEqual(
            [x["qualified"] for x in cli(self.root, "callees", "draw")],
            ["Render::renderDoc"],
        )

    def test_barrel(self):
        self.put("lib/one.ts", "export function utility(){return 1}")
        self.put("lib/two.ts", "export function utility(){return 2}")
        self.put("lib/index.ts", 'export {utility as render} from "./one.js";')
        self.put(
            "src/main.ts",
            'import {render as draw} from "../lib"; export function test(){return draw()}',
        )
        cli(self.root, "index")

        def target():
            return [r["path"] for r in cli(self.root, "callees", "test")]

        self.assertEqual(target(), ["lib/one.ts"])
        self.put("lib/index.ts", 'export { utility as render } from "./two";')
        cli(self.root, "sync")
        self.assertEqual(target(), ["lib/two.ts"])
        self.put("lib/index.ts", 'export {render} from "./cycle";')
        self.put("lib/cycle.ts", 'export {render} from "./index";')
        cli(self.root, "sync")
        self.assertEqual(target(), [])
        self.put("lib/index.ts", 'export * from "./one";\nexport * from "./two";')
        self.put(
            "src/main.ts",
            'import {utility as draw} from "../lib"; export function test(){return draw()}',
        )
        cli(self.root, "sync")
        self.assertEqual(target(), [])
        self.put("lib/index.ts", 'export * from "./one";')
        cli(self.root, "sync")
        self.assertEqual(target(), ["lib/one.ts"])

    def test_rebuild_equivalence(self):
        self.put("main.ts", 'import {work} from "./api"; export function run(){work()}')
        self.put("api.ts", "export function work(){}")
        self.put("legacy.rs", "fn before() {}")
        self.put("src/entry.blood", "namespace app\npub fn invoke() -> u64 { value() }")
        self.put("src/value.blood", "namespace app\npub fn value() -> u64 { 2 }")
        cli(self.root, "index")
        (self.root / "legacy.rs").unlink()
        (self.root / "src/value.blood").rename(self.root / "src/moved.blood")
        self.put("api.ts", "export function other(){}")
        self.put("extra.ts", "export function work(){}")
        cli(self.root, "sync")
        incremental = canonical(self.root)
        self.assertEqual(cli(self.root, "callees", "run"), [])
        self.assertEqual(
            cli(self.root, "callees", "invoke")[0]["path"], "src/moved.blood"
        )
        self.assertEqual(cli(self.root, "query", "before"), [])
        with TemporaryDirectory() as tmp:
            fresh = Path(tmp)
            for path, *_ in incremental["files"]:
                (fresh / path).parent.mkdir(exist_ok=True, parents=True)
                (fresh / path).write_bytes((self.root / path).read_bytes())
            cli(fresh, "index")
            self.assertEqual(canonical(fresh), incremental)

    def test_multiline_function_value_starts_at_its_own_binding(self):
        source = """function value(){return 1}
/*🙂*/ export const Panel: (
  input: number
) => number =
  (input) => value() + input;
const first = 0, later =
  () => value();
function unrelated(){return first}
"""
        self.put("panel.tsx", source.replace("\n", "\r\n"))
        cli(self.root, "index")
        hit = cli(self.root, "node", "Panel")[0]
        self.assertEqual((hit["first"], hit["last"]), (2, 5))
        self.assertEqual(hit["body_column"], 7)
        self.assertEqual(
            hit["body"],
            source[source.index("export") : source.index(";")].replace("\n", "\r\n"),
        )
        later = cli(self.root, "node", "later")[0]
        self.assertEqual(later["first"], 6)
        self.assertEqual(later["body"], "later =\r\n  () => value()")
        self.assertEqual(
            sorted(x["first"] for x in cli(self.root, "callers", "value")), [2, 6]
        )
        self.put(
            "panel.tsx",
            source.replace("input: number", "input: number,\n  optional?: string"),
        )
        cli(self.root, "sync")
        self.assertEqual(cli(self.root, "node", "Panel")[0]["first"], 2)
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_arrow_evidence_retains_binding_and_navigation_anchor(self):
        for ext, key in zip(
            ("jsx", "js", "tsx", "ts"), ("Tab", "Card", "Panel", "Menu")
        ):
            self.put(
                f"code.{ext}",
                f"/*🌎*/ export const {key} = (props) => {{ return props }};\r\n",
            )
        cli(self.root, "index")
        for key in ("Tab", "Card", "Panel", "Menu"):
            row = cli(self.root, "node", key)[0]
            self.assertEqual(
                row["body"], f"export const {key} = (props) => {{ return props }}"
            )
            self.assertEqual(row["column"], 7 + len(f"export const {key} = "))
            self.assertEqual(row["body_column"], 7)
        self.put("code.jsx", "  const Tab=(p) => <div>{p}</div>;")
        cli(self.root, "sync")
        row = cli(self.root, "node", "Tab")[0]
        self.assertEqual(row["body"], "const Tab=(p) => <div>{p}</div>")
        self.assertEqual(row["body_column"], 2)

    def test_blood_attribute_is_not_a_signature(self):
        self.put(
            "src/main.blood",
            'namespace sample\n@inline(always)\npub fn read() -> u8 { 0 }\n@inline\npriv fn hidden() -> str { "pub value" }',
        )
        cli(self.root, "index")
        row = cli(self.root, "node", "read")[0]
        self.assertEqual(row["first"], 2)
        self.assertTrue(row["body"].startswith("@inline(always)\npub fn read"))
        with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
            data = db.execute(
                "SELECT name,sig,exported FROM symbols WHERE kind='function' ORDER BY name"
            ).fetchall()
        self.assertEqual([x[2] for x in data], [0, 1])
        self.assertTrue(data[1][1].startswith("pub fn read("))
        self.assertTrue(data[0][1].startswith("priv fn hidden("))

    def test_multilingual_coordinates_and_edits(self):
        self.put(
            "src/main.rs", "mod helper;\nuse crate::helper::once;\nfn start(){once()}"
        )
        self.put("src/helper.rs", "/*😀*/ pub fn once() {}")
        self.put(
            "a.blood",
            'namespace sample\npub fn icon() -> str { "😀" } pub fn read() -> u64 { 1 }',
        )
        self.put("b.blood", "namespace sample\npub fn run() -> u64 { read() }")
        cli(self.root, "index")
        for name, caller, column in [("once", "start", 7), ("read", "run", 30)]:
            self.assertEqual(cli(self.root, "node", name)[0]["column"], column)
            self.assertEqual(cli(self.root, "callers", name)[0]["name"], caller)
        self.put("src/helper.rs", "pub fn replaced() {}")
        self.put("a.blood", "namespace sample\npub fn replaced() -> u64 { 2 }")
        cli(self.root, "sync")
        self.assertEqual(cli(self.root, "callees", "start"), [])
        self.assertEqual(cli(self.root, "callees", "run"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
