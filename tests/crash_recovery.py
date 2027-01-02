"""Stop only an owned worker after WAL spill in a disposable Bloodgraph index."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import time
import unittest

from coexist import BG, client
from test_contracts import canonical, cli


class InterruptedWriter(unittest.TestCase):
    edits = 30

    def exercise(self, op, *, automatic=False):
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

            def save(value):
                src.write_text(f"export function marker(){{return {value}}}")

            save(1111)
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
            with ExitStack() as stack:
                cmd = [BG, "serve", "--mcp", "--compat", "codegraph"]
                send = stack.enter_context(client(cmd, root, env))
                if automatic:
                    readers = [
                        stack.enter_context(client([*cmd, "--fresh"], root, env))
                        for _ in range(8)
                    ]
                    pool = stack.enter_context(
                        ThreadPoolExecutor(max_workers=len(readers))
                    )

                def ask(seq, peer=send):
                    return peer(
                        "tools/call",
                        {
                            "name": "codegraph_explore",
                            "arguments": {"query": "marker", "projectPath": str(root)},
                        },
                        seq,
                    )

                def read_all(seq, expected):
                    def read(peer):
                        result = ask(seq, peer)
                        self.assertFalse(result.get("isError"), result)
                        text = result["content"][0]["text"]
                        self.assertEqual(
                            re.findall(r"return (\d+)\b", text), [str(expected)], text
                        )

                    list(pool.map(read, readers))

                def assert_stale(seq):
                    rejected = ask(seq)
                    self.assertTrue(rejected["isError"])
                    self.assertEqual(
                        rejected["content"][0]["text"], "stale source: run sync"
                    )

                self.assertIn("return 1111", ask(3)["content"][0]["text"])
                if automatic:
                    read_all(3, 1111)
                interrupted = time.monotonic_ns()
                save(2222)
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
                if automatic:
                    # The same eight readers must recover without a manual
                    # sync, then distinguish equal-size edits even when the
                    # path and modification timestamp don't change.
                    read_all(4, 2222)
                    recovered_ms = (time.monotonic_ns() - interrupted) / 1e6
                    timings = []
                    stamp = src.stat()
                    for i in range(self.edits):
                        start = time.monotonic_ns()
                        value = 3000 + i
                        save(value)
                        os.utime(src, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                        read_all(5 + i, value)
                        timings.append((time.monotonic_ns() - start) / 1e6)
                        current = src.stat()
                        self.assertEqual(current.st_mtime_ns, stamp.st_mtime_ns)
                        self.assertEqual(current.st_size, stamp.st_size)
                    print(
                        json.dumps(
                            dict(
                                op=op,
                                clients=len(readers),
                                recovery_ms=recovered_ms,
                                wall_ms=timings,
                            )
                        ),
                        flush=True,
                    )
                    self.assertLess(recovered_ms, 2000)
                    self.assertLess(max(timings), 2000)
                    self.assertIn(f"return {value}", ask(6)["content"][0]["text"])
                else:
                    self.assertEqual(cli(root, "sync")["changed"], 1)
                    self.assertIn("return 2222", ask(6)["content"][0]["text"])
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

    def test_connected_readers_recover_without_manual_sync(self):
        for op in ("sync", "index", "--fresh-session"):
            with self.subTest(op=op):
                self.exercise(op, automatic=True)


if __name__ == "__main__":
    if "--sustained" in sys.argv:
        sys.argv.remove("--sustained")
        InterruptedWriter.edits = 300
    unittest.main()
