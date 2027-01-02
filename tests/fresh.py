"""Fresh-on-request mode is opt-in. Test with actual MCP transports."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import re
import threading
import time
import os
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

from coexist import BG, client


class Fresh(unittest.TestCase):
    def test_python_damaged_source_rejects_fresh_reads_until_repaired(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "app.py").write_text("from lib import work\ndef entry(): work()\n")
            dep = root / "lib.py"
            dep.write_text("def work(): return 1\n")
            env = dict(os.environ, HOME=tmp, PATH="")
            sp.run([BG, "index"], cwd=root, env=env, check=True, capture_output=True)
            server = [BG, "serve", "--mcp", "--fresh"]
            with client(server, root, env, native=True) as send:
                def callers(seq):
                    return send("tools/call", {"name": "bloodgraph_callers",
                                               "arguments": {"symbol": "work"}}, seq)

                def committed():
                    with sqlite3.connect(root / ".bloodgraph/index.sqlite") as db:
                        return db.execute("SELECT hash,error FROM files WHERE path='lib.py'").fetchone()

                before = committed()
                self.assertIn("function entry", callers(3)["content"][0]["text"])
                dep.write_text("bad = )\ndef work(): return 2\n")
                self.assertTrue(callers(4)["isError"])
                self.assertEqual(committed(), before)
                dep.write_text("def work(): return 3\n")
                self.assertIn("function entry", callers(5)["content"][0]["text"])
                self.assertNotEqual(committed()[0], before[0])

    def test_reused_scan_buffer_preserves_file_boundaries(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            payload = root / "a.ts"
            tail = root / "z.ts"
            maximum = b"//" + b"x" * (4 * 1024 * 1024 - 2)
            payload.write_bytes(maximum)
            tail.write_text("export function marker(){return 'α'}")
            env = dict(os.environ, PATH="", CODEGRAPH_MCP_TOOLS="explore")
            sp.run([BG, "index"], cwd=root, env=env, check=True, capture_output=True)
            server = [BG, "serve", "--mcp", "--compat", "codegraph", "--fresh"]
            with client(server, root, env) as send:

                def ask(n):
                    return send(
                        "tools/call",
                        {"name": "codegraph_explore", "arguments": {"query": "marker"}},
                        n,
                    )

                self.assertIn("return 'α'", ask(3)["content"][0]["text"])
                payload.write_bytes(maximum + b"x")
                self.assertTrue(ask(4)["isError"])
                payload.write_bytes(b"//\xff")
                self.assertTrue(ask(5)["isError"])
                payload.write_bytes(b"")
                tail.write_text("export function marker(){return 'β'}")
                self.assertIn("return 'β'", ask(6)["content"][0]["text"])

    def test_active_atomic_replacement_and_recovery(self):
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            root = Path(tmp).resolve()
            data = root / "subject.ts"
            temp = root / ".edit"
            env = dict(os.environ, PATH="", CODEGRAPH_MCP_TOOLS="explore")
            lock = threading.Lock()
            version = 0

            def swap(n):
                nonlocal version
                temp.write_text(f"export function marker(){{return {n:03} + 1}}")
                # Equal-size atomic replacements; do not rely on clock ticks.
                os.utime(temp, (1700000000, 1700000000))
                with lock:
                    os.replace(temp, data)
                    version = n

            swap(100)
            sp.run([BG, "index"], cwd=root, env=env, check=True, capture_output=True)
            server = [BG, "serve", "--mcp", "--compat", "codegraph", "--fresh"]
            peers = [stack.enter_context(client(server, root, env)) for _ in range(3)]

            for peer in peers:
                self.assertTrue(peer.tools)
                for tool in peer.tools:
                    self.assertIs(tool["annotations"]["readOnlyHint"], False)

            def ask(send, seq):
                with lock:
                    earliest = version
                result = send(
                    "tools/call",
                    {"name": "codegraph_explore", "arguments": {"query": "marker"}},
                    seq,
                )
                with lock:
                    latest = version
                if result.get("isError"):
                    return None
                text = result["content"][0]["text"]
                found = re.findall(r"return (\d+) \+ 1", text)
                self.assertEqual(len(found), 1, text)
                self.assertTrue(
                    earliest <= int(found[0]) <= latest, (earliest, found, latest)
                )
                return int(found[0])

            self.assertEqual([ask(p, 3) for p in peers], [100] * 3)
            barrier = threading.Barrier(4, timeout=10)

            def write():
                barrier.wait()
                for n in range(101, 151):
                    swap(n)
                    time.sleep(0.002)

            def read(peer):
                barrier.wait()
                for seq in range(4, 18):
                    ask(peer, seq)

            with ThreadPoolExecutor(max_workers=4) as pool:
                tasks = [pool.submit(write)] + [pool.submit(read, p) for p in peers]
                for task in tasks:
                    task.result()
            self.assertEqual([ask(p, 18) for p in peers], [150] * 3)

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
                    # A body-only edit may keep every symbol row. File hashes,
                    # unlike those rows, must change on every source edit.
                    previous = db.execute(
                        "SELECT hash FROM files WHERE path='worker.ts'"
                    ).fetchone()
                    self.assertIsNotNone(previous)
                    db.execute(
                        "CREATE TRIGGER reject_test BEFORE INSERT ON files BEGIN SELECT RAISE(ABORT,'no write'); END"
                    )
                    db.commit()
                    data.write_text("export function marker(){return 4}")
                    self.assertTrue(ask(9)["isError"])
                    self.assertEqual(
                        previous,
                        db.execute(
                            "SELECT hash FROM files WHERE path='worker.ts'"
                        ).fetchone(),
                    )
                    db.execute("DROP TRIGGER reject_test")
                    db.commit()
                    self.assertIn("return 4", ask(10)["content"][0]["text"])
                finally:
                    db.close()


if __name__ == "__main__":
    unittest.main()
