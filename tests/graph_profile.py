"""CodeGraph compatibility options should change the answers, not just discovery."""

import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

from coexist import BG, client


class GraphProfile(unittest.TestCase):
    def test_select_and_page(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "a.ts").write_text(
                "export function send(){}\nfunction a(){send()}\nfunction b(){send()}\nfunction c(){a()}\nclass Sender {send(){}}"
            )
            (root / "b.ts").write_text(
                "export function send(){}\nfunction other(){send()}"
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
                    "Sender::send", call("search", query="send", kind="method", limit=1)
                )
                self.assertEqual(
                    call("search", query="send", kind="function", limit=1).count(
                        "  function "
                    ),
                    1,
                )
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
                call("callers", True, symbol="send", file="../a.ts")
                call("callers", True, symbol="send", offset=-1)
                call("callees", True, symbol="b", limit=0)


if __name__ == "__main__":
    unittest.main()
