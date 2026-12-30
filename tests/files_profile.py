"""Probe the optional file catalog without reading an existing workspace."""

import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

from coexist import BG, client


class FilesProfile(unittest.TestCase):
    def test_select_and_group(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "src").mkdir()
            (root / "src-two").mkdir()
            (root / "src/a.ts").write_text("function one(){}")
            (root / "src/b.ts").write_text("function two(){}")
            (root / "src-two/c.ts").write_text("function hiddenByFilter(){}")
            (root / "top.rs").write_text("fn test(){}")
            (root / "package.json").write_text('{"name":"MAIN_PKG"}')
            manifest = root / "src/composer.json"
            manifest.write_text('{"name":"LOCAL_PKG"}')
            env = dict(os.environ, PATH="", CODEGRAPH_MCP_TOOLS="explore,files")
            sp.run([BG, "index"], cwd=root, env=env, capture_output=True, check=True)
            with client(
                [BG, "serve", "--mcp", "--compat", "codegraph"], root, env
            ) as send:
                seq = 2

                def call(fail=False, **args):
                    nonlocal seq
                    seq += 1
                    reply = send(
                        "tools/call",
                        {"name": "codegraph_files", "arguments": args},
                        seq,
                    )
                    self.assertEqual(bool(reply.get("isError")), fail, (args, reply))
                    return reply["content"][0]["text"]

                plain = call(
                    format="flat",
                    path="./src/",
                    pattern="**/?.ts",
                    includeMetadata=False,
                )
                self.assertIn("src/a.ts", plain)
                self.assertNotIn("c.ts", plain)
                self.assertNotIn("symbols", plain)
                tree = call(maxDepth=1)
                self.assertIn("top.rs", tree)
                self.assertIn("src", tree)
                self.assertNotIn("a.ts", tree)
                self.assertIn("typescript", call(format="grouped"))
                packages = call(format="package")
                self.assertIn("LOCAL_PKG", packages)
                self.assertIn("MAIN_PKG", packages)
                manifest.unlink()
                manifest.symlink_to(root / "package.json")
                self.assertNotIn("LOCAL_PKG", call(format="package"))
                call(True, path="../other")
                call(True, format="unknown")
                call(True, includeMetadata=1)


if __name__ == "__main__":
    unittest.main()
