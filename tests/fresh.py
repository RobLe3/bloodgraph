"""Fresh-on-request mode is opt-in. Test with actual MCP transports."""

import os
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

from coexist import BG, client


class Fresh(unittest.TestCase):
    def test_scoped_refresh_and_refusal(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data = root / "worker.ts"
            env = dict(os.environ, PATH="", CODEGRAPH_MCP_TOOLS="explore")
            data.write_text("export function marker(){return 1}")
            sp.run([BG, "index"], cwd=root, env=env, check=True, capture_output=True)
            server = [BG, "serve", "--mcp", "--compat", "codegraph", "--fresh"]
            with client(server, root, env) as send:

                def ask(n, project="."):
                    return send(
                        "tools/call",
                        {
                            "name": "codegraph_explore",
                            "arguments": {"query": "marker", "projectPath": project},
                        },
                        n,
                    )

                self.assertIn("return 1", ask(3)["content"][0]["text"])
                times = data.stat()
                data.write_text("export function marker(){return 2}")
                os.utime(data, ns=(times.st_atime_ns, times.st_mtime_ns))
                self.assertTrue(ask(4, str(root.parent))["isError"])
                self.assertNotEqual(
                    sp.run(
                        [BG, "node", "marker"], cwd=root, env=env, capture_output=True
                    ).returncode,
                    0,
                )
                self.assertIn("return 2", ask(5)["content"][0]["text"])
                renamed = root / "renamed.ts"
                data.rename(renamed)
                self.assertIn("renamed.ts", ask(6)["content"][0]["text"])
                renamed.unlink()
                self.assertEqual(ask(7)["content"][0]["text"], "No matches.")
                data.write_text("export function marker(){return 3}")
                self.assertIn("return 3", ask(8)["content"][0]["text"])
                extra = root / "oversize.ts"
                extra.write_bytes(b" " * (4 * 1024 * 1024 + 1))
                self.assertTrue(ask(11)["isError"])
                extra.unlink()
                self.assertIn("return 3", ask(12)["content"][0]["text"])
                db = sqlite3.connect(root / ".bloodgraph/index.sqlite")
                try:
                    db.execute(
                        "CREATE TRIGGER reject_test BEFORE INSERT ON symbols BEGIN SELECT RAISE(ABORT,'no write'); END"
                    )
                    db.commit()
                    data.write_text("export function marker(){return 4}")
                    self.assertTrue(ask(9)["isError"])
                    db.execute("DROP TRIGGER reject_test")
                    db.commit()
                    self.assertIn("return 4", ask(10)["content"][0]["text"])
                finally:
                    db.close()


if __name__ == "__main__":
    unittest.main()
