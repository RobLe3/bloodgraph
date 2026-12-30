"""Scope, source and metadata controls for optional MCP node reads."""

import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

from coexist import BG, client


class NodeProfile(unittest.TestCase):
    def test_scoped_symbol_and_file_modes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data = root / "lib" / "read.ts"
            data.parent.mkdir()
            data.write_text("// original\nexport function render(){\n  return 'λ'\n}\n")
            other = root / "other"
            other.mkdir()
            (other / "read.ts").write_text("export function render(){return 200}")
            (root / "app.ts").write_text(
                "import { render } from './lib/read'; export function show(){return render()}"
            )
            (root / ".hidden.ts").write_text("function hidden() {}")
            large = root / "large.ts"
            content = "//" + "x" * 5000 + "\nfunction large(){return 1}"
            large.write_text(content)
            env = dict(os.environ, PATH="", CODEGRAPH_MCP_TOOLS="explore,node")
            sp.run([BG, "index"], cwd=root, env=env, capture_output=True, check=True)
            with client(
                [BG, "serve", "--mcp", "--compat", "codegraph"], root, env
            ) as send:
                seq = 2

                def call(fail=False, **args):
                    nonlocal seq
                    seq += 1
                    reply = send(
                        "tools/call", {"name": "codegraph_node", "arguments": args}, seq
                    )
                    self.assertEqual(bool(reply.get("isError")), fail, (args, reply))
                    return reply["content"][0]["text"]

                self.assertNotIn("return", call(symbol="render"))
                hit = call(
                    symbol="render", file="lib/read.ts", line=2, includeCode=True
                )
                self.assertIn("return 'λ'", hit)
                self.assertNotIn("return 200", hit)
                self.assertIn(
                    "return 200",
                    call(symbol="render", file="other/read.ts", includeCode=True),
                )
                snippet = call(file="lib/read.ts", offset=3, limit=1)
                self.assertIn("3\t  return 'λ'", snippet)
                self.assertNotIn("export function", snippet)
                self.assertIn("app.ts", snippet)
                outline = call(file="lib/read.ts", symbolsOnly=True)
                self.assertIn("render", outline)
                self.assertNotIn("return", outline)
                self.assertIn("show", call(file="app.ts"))
                for args in [
                    {},
                    {"file": "read.ts"},
                    {"file": "../read.ts"},
                    {"file": ".hidden.ts"},
                    {"file": "app.ts", "offset": 0},
                    {"file": "app.ts", "limit": 0},
                    {"file": "app.ts", "projectPath": str(root.parent)},
                    {"file": "app.ts", "includeCode": 1},
                    {"file": "app.ts", "line": 2},
                ]:
                    call(fail=True, **args)
                args = dict(symbol="large", includeCode=True)
                for _ in range(2):
                    self.assertIn("return 1", call(**args))
                stat = large.stat()
                large.write_text(content.replace("1", "2"))
                os.utime(large, ns=(stat.st_atime_ns, stat.st_mtime_ns))
                call(fail=True, **args)
                call(fail=True, file="large.ts", offset=2)
                sp.run([BG, "sync"], cwd=root, env=env, capture_output=True, check=True)
                self.assertIn("return 2", call(**args))
                self.assertIn("return 2", call(file="large.ts", offset=2))
                data.write_text("export function render(){return 300}")
                call(fail=True, file="lib/read.ts")
                call(fail=True, file="lib/read.ts", symbolsOnly=True)
                self.assertIn(
                    "return 200",
                    call(symbol="render", file="other/read.ts", includeCode=True),
                )


if __name__ == "__main__":
    unittest.main()
