"""Stop only an owned worker after WAL spill in a disposable Bloodgraph index."""

from contextlib import closing
import os
from pathlib import Path
import signal
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
import time
import unittest

from coexist import BG, client
from test_contracts import canonical, cli


class InterruptedWriter(unittest.TestCase):
    def exercise(self, op):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            home = root / "home"
            home.mkdir()
            env = dict(
                os.environ, PATH="", HOME=str(home), CODEGRAPH_MCP_TOOLS="explore"
            )
            other = root / ".codegraph"
            other.mkdir()
            sentinel = other / "preserve"
            sentinel.write_bytes(b"synthetic")
            src = root / "victim.ts"
            src.write_text("export function marker(){return 11}")
            cli(root, "index")
            initial = canonical(root)
            index = root / ".bloodgraph/index.sqlite"
            wal = index.with_name(index.name + "-wal")
            # Deliberately spill uncommitted pages to the WAL before committing
            # this file. No timing assumption about parsing a large workspace.
            with closing(sqlite3.connect(index)) as setup:
                self.assertEqual(
                    setup.execute("pragma journal_mode").fetchone(), ("wal",)
                )
                setup.executescript("""
                 CREATE TABLE spill(payload BLOB);
                 CREATE TRIGGER hold AFTER INSERT ON files WHEN NEW.path='victim.ts'
                 BEGIN
                   INSERT INTO spill VALUES(zeroblob(8388608));
                   SELECT sum(n) FROM (WITH RECURSIVE seq(n) AS
                     (VALUES(0) UNION ALL SELECT n+1 FROM seq WHERE n<30000000)
                     SELECT n FROM seq);
                 END;
                """)
                self.assertEqual(
                    setup.execute("pragma wal_checkpoint(truncate)").fetchone(),
                    (0, 0, 0),
                )
            with client(
                [BG, "serve", "--mcp", "--compat", "codegraph"], root, env
            ) as send:

                def ask(seq):
                    return send(
                        "tools/call",
                        {
                            "name": "codegraph_explore",
                            "arguments": {"query": "marker", "projectPath": str(root)},
                        },
                        seq,
                    )

                def assert_stale(seq):
                    rejected = ask(seq)
                    self.assertTrue(rejected["isError"])
                    self.assertEqual(
                        rejected["content"][0]["text"], "stale source: run sync"
                    )

                self.assertIn("return 11", ask(3)["content"][0]["text"])
                src.write_text("export function marker(){return 22}")
                assert_stale(4)
                self.assertFalse(wal.exists() and wal.stat().st_size)
                with sp.Popen(
                    [BG.with_name("bloodgraph-worker"), op],
                    cwd=root,
                    env=env,
                    stdin=sp.PIPE,
                    stdout=sp.PIPE,
                    stderr=sp.PIPE,
                ) as writer:
                    try:
                        if op == "--fresh-session":
                            writer.stdin.write(b'["query","marker"]\n')
                            writer.stdin.flush()
                        deadline = time.monotonic() + 5
                        while not wal.exists() or wal.stat().st_size < 1024 * 1024:
                            self.assertIsNone(
                                writer.poll(), "writer exited before spill"
                            )
                            self.assertLess(
                                time.monotonic(), deadline, "no uncommitted spill"
                            )
                            time.sleep(0.005)
                    finally:
                        if writer.poll() is None:
                            writer.kill()
                        writer.wait(timeout=5)
                    if os.name == "posix":
                        self.assertEqual(writer.returncode, -signal.SIGKILL)
                    else:
                        self.assertNotEqual(writer.returncode, 0)
                with closing(sqlite3.connect(index)) as check:
                    self.assertEqual(
                        check.execute("pragma integrity_check").fetchall(), [("ok",)]
                    )
                    self.assertEqual(
                        check.execute("select count(*) from spill").fetchone(), (0,)
                    )
                    check.executescript("drop trigger hold; drop table spill;")
                self.assertEqual(canonical(root), initial)
                assert_stale(5)
                self.assertEqual(cli(root, "sync")["changed"], 1)
                self.assertIn("return 22", ask(6)["content"][0]["text"])
            recovered = canonical(root)
            self.assertNotEqual(initial, recovered)
            with TemporaryDirectory() as other_tmp:
                clean = Path(other_tmp).resolve()
                (clean / src.name).write_bytes(src.read_bytes())
                cli(clean, "index")
                self.assertEqual(recovered, canonical(clean))
            self.assertEqual(sentinel.read_bytes(), b"synthetic")

    def test_interrupted_transactions(self):
        for op in ("sync", "index", "--fresh-session"):
            with self.subTest(op=op):
                self.exercise(op)


if __name__ == "__main__":
    unittest.main()
