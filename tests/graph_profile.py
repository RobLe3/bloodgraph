"""CodeGraph compatibility options should change the answers, not just discovery."""

import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

from coexist import BG, client


class GraphProfile(unittest.TestCase):
    def test_direct_neighbors_before_pagination(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "a.ts").write_text(
                "function leaf(){}\n"
                "function callback(){[0].map(()=>leaf())}\n"
                "function mixed(){leaf();[0].map(()=>leaf())}\n"
                "function direct(){leaf()}\n"
                "class First { run(){mixed()} }\n"
                "class Second { run(){callback()} }\n"
            )
            (root / "b.ts").write_text("function leaf(){} function other(){leaf()}")
            env = dict(os.environ, PATH="")
            sp.run([BG, "index"], cwd=root, env=env, capture_output=True, check=True)
            with client([BG, "serve", "--mcp"], root, env, native=True) as send:
                seq = 2

                def call(op, symbol, fail=False, **args):
                    nonlocal seq
                    seq += 1
                    reply = send(
                        "tools/call",
                        {
                            "name": "bloodgraph_" + op,
                            "arguments": dict(symbol=symbol, **args),
                        },
                        seq,
                    )
                    self.assertEqual(bool(reply.get("isError")), fail, reply)
                    return reply["content"][0]["text"]

                all_hits = call("callers", "leaf")
                self.assertIn("[callback] callback", all_hits)
                self.assertIn("function other", all_hits)
                # A full first page should not displace a direct caller
                # merely because a callback sorts earlier by file position.
                page = call("callers", "leaf", file="a.ts", limit=2)
                self.assertIn("function mixed", page)
                self.assertIn("function direct", page)
                self.assertNotIn("[callback]", page)
                tail = call("callers", "leaf", file="a.ts", limit=2, offset=2)
                self.assertIn("[callback] callback", tail)
                options = dict(file="a.ts", directOnly=True, limit=1)
                first = call("callers", "leaf", **options)
                self.assertIn("function mixed", first)
                self.assertIn("[1 matches omitted]", first)
                self.assertIn(
                    "function direct", call("callers", "leaf", offset=1, **options)
                )
                self.assertEqual(
                    call("callees", "callback", directOnly=True), "No matches."
                )
                self.assertIn(
                    "function leaf", call("callees", "mixed", directOnly=True)
                )
                second = call("callees", "run", file="a.ts", line=6)
                self.assertIn("function callback", second)
                self.assertNotIn("function mixed", second)
                for bad in (
                    dict(line=1),
                    dict(line=0, file="a.ts"),
                    dict(file="../a.ts"),
                    dict(limit=101),
                    dict(directOnly="true"),
                ):
                    call("callers", "leaf", True, **bad)

    def test_recursion_is_distinct_from_external_neighbors(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "a.ts").write_text(
                "function leaf(){}\n"
                "function caller(){ rec() }\n"
                "function rec(){ rec(); rec(); leaf() }\n"
                "function indirect(){ [0].map(()=>indirect()) }\n"
                "class C { rec(){} }\n"
            )
            (root / "b.ts").write_text("function rec(){}")
            for i in range(10):
                (root / f"many{i}.ts").write_text("function loop(){loop()}")
            env = dict(os.environ, PATH="")
            sp.run([BG, "index"], cwd=root, env=env, capture_output=True, check=True)
            with client([BG, "serve", "--mcp"], root, env, native=True) as send:
                seq = 2

                def call(op, name="rec", **options):
                    nonlocal seq
                    seq += 1
                    reply = send(
                        "tools/call",
                        {
                            "name": "bloodgraph_" + op,
                            "arguments": dict(symbol=name, **options),
                        },
                        seq,
                    )
                    self.assertFalse(reply.get("isError"), reply)
                    return reply["content"][0]["text"]

                for op, neighbor in [("callers", "caller"), ("callees", "leaf")]:
                    text = call(op, limit=1, file="a.ts", line=3)
                    self.assertIn("function " + neighbor, text)
                    self.assertEqual(text.count("Self-call:"), 1)
                    self.assertIn("Self-call: a.ts:3:0  function rec", text)
                    self.assertNotIn("omitted", text)
                    self.assertEqual(
                        call(op, file="a.ts", line=3, offset=1), "No matches."
                    )
                    self.assertEqual(call(op, file="a.ts", line=5), "No matches.")
                    self.assertEqual(call(op, file="b.ts"), "No matches.")
                    self.assertIn("Self-call [callback]:", call(op, "indirect"))
                    self.assertEqual(
                        call(op, "indirect", directOnly=True), "No matches."
                    )

                text = call("callees", "loop")
                self.assertEqual(text.count("Self-call:"), 8)
                self.assertIn("[additional self-calls omitted]", text)
                self.assertIn("many9.ts:1:", call("callers", "loop", file="many9.ts"))

    def test_select_and_page(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for sub, fn in [("one/ui", "renderOne"), ("two/backend", "renderTwo")]:
                folder = root / sub
                folder.mkdir(parents=True)
                (folder / "api.ts").write_text(
                    f"function send(){{}} function {fn}(){{send()}}"
                )
            (root / "a.ts").write_text(
                "export function send(){}\nfunction a(){send()}\nfunction b(){send()}\nfunction c(){a()}\nclass Sender {send(){}}"
            )
            (root / "b.ts").write_text(
                "export function send(){}\nfunction other(){send()}"
            )
            (root / "driver.ts").write_text(
                "import {Writer} from './impl';\n"
                "export function save(){ Writer.save() }\n"
                "function probe(){save()}\n"
            )
            (root / "impl.ts").write_text("export class Writer { static save(){} }\n")
            (root / "rank.ts").write_text(
                "let decodeText: () => void; function run(){decodeText()}\n"
                "interface Codec { decodeText():void }\n"
                "class Utf8 { decodeText(){} }"
            )
            env = dict(
                os.environ,
                PATH="",
                CODEGRAPH_MCP_TOOLS="explore,search,callers,callees,impact",
            )
            sp.run([BG, "index"], cwd=root, env=env, capture_output=True, check=True)
            with client(
                [BG, "serve", "--mcp", "--compat", "codegraph"], root, env
            ) as send:
                seq = 2

                def call(op, fail=False, **args):
                    nonlocal seq
                    seq += 1
                    reply = send(
                        "tools/call",
                        {"name": "codegraph_" + op, "arguments": args},
                        seq,
                    )
                    self.assertEqual(bool(reply.get("isError")), fail, (args, reply))
                    return reply["content"][0]["text"]

                self.assertIn(
                    "Utf8::decodeText", call("search", query="decodeText", limit=1)
                )
                self.assertIn(
                    "Sender::send", call("search", query="send", kind="method", limit=1)
                )
                self.assertEqual(
                    call("search", query="send", kind="function", limit=1).count(
                        "  function "
                    ),
                    1,
                )
                targets = call("callees", symbol="save")
                self.assertIn("method Writer::save", targets)
                self.assertEqual(
                    targets, call("callees", symbol="save", file="driver.ts")
                )
                self.assertEqual(
                    call("callees", symbol="save", file="impl.ts"), "No matches."
                )
                self.assertIn(
                    "function save", call("callers", symbol="save", file="impl.ts")
                )
                callers = call("callers", symbol="save")
                self.assertIn("function save", callers)
                self.assertIn("function probe", callers)
                # A call between two seeds must be retrievable, but it
                # should not displace a distinct caller from a full page.
                first = call("callers", symbol="save", limit=1)
                last = call("callers", symbol="save", offset=1, limit=1)
                self.assertIn("function probe", first)
                self.assertNotIn("function save", first)
                self.assertIn("function save", last)
                self.assertNotIn("function probe", last)
                a = call("callers", symbol="send", file="a.ts", limit=1)
                b = call("callers", symbol="send", file="a.ts", limit=1, offset=1)
                self.assertIn("function a", a)
                self.assertIn("function b", b)
                self.assertNotIn("other", a + b)
                self.assertIn(
                    "function other", call("callers", symbol="send", file="b.ts")
                )
                self.assertIn("function send", call("callees", symbol="b", file="a.ts"))
                self.assertNotIn("function c", call("impact", symbol="send", depth=1))
                self.assertIn("function c", call("impact", symbol="send", depth=2))
                call("search", True, query="send", kind="invalid")
                call("search", True, query="send", limit=0)
                call("impact", True, symbol="send", depth=0)
                suffix = call("callers", symbol="send", file="ui/api.ts")
                self.assertIn("function renderOne", suffix)
                self.assertNotIn("renderTwo", suffix)
                call("callers", True, symbol="send", file="api.ts")
                call("callers", True, symbol="send", file="i/api.ts")
                call("callers", True, symbol="send", file="../a.ts")
                call("callers", True, symbol="send", offset=-1)
                call("callees", True, symbol="b", limit=0)


if __name__ == "__main__":
    unittest.main()
