"""The CLI waits for a short SQLite writer and never repeats a partial sync."""

from contextlib import closing
import argparse
import sys
import json
import os
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

BG = Path(__file__).resolve().parents[1] / "dist/bloodgraph"


class Sync(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.src = self.root / "sample.ts"
        self.src.write_text("export function earlier(){}")
        self.opts = dict(
            cwd=self.root, env=dict(os.environ, PATH=""), stdout=sp.PIPE, stderr=sp.PIPE
        )
        sp.run([BG, "index"], **self.opts, timeout=10, check=True)
        self.src.write_text("export function later(){}")
        self.db = self.root / ".bloodgraph/index.sqlite"

    def names(self):
        with closing(sqlite3.connect(self.db)) as db:
            return [
                r[0]
                for r in db.execute("SELECT name FROM symbols WHERE kind='function'")
            ]

    def test_sync_preserves_foreign_writer_records(self):
        # Synthetic CodeGraph records only, in this test's disposable root.
        other = self.root / ".codegraph"
        other.mkdir()
        entries = [other / "writer.pid", other / "rebuild.pid"]
        for path, birth in zip(entries, ["unverified-marker", None], strict=True):
            path.write_text(json.dumps({"pid": 42, "processBirth": birth}))

        def state():
            return [
                (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes()) for p in entries
            ]

        before = state()
        sp.run([BG, "sync"], **self.opts, timeout=5, check=True)
        self.assertEqual(self.names(), ["later"])
        self.assertEqual(before, state())

    def test_fresh_worker_never_claims_foreign_fallback_with_matching_pid(self):
        other = self.root / ".codegraph"
        other.mkdir()
        entries = [other / "writer.pid", other / "rebuild.pid"]
        worker = BG.with_name("bloodgraph-worker")

        def state():
            return [
                (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes()) for p in entries
            ]

        for index, (birth, ready) in enumerate((
            (None, None),
            ("unsupported-test-format", None),
            ("local-boot:synthetic", False),
            (None, False),
            ("local-boot:synthetic", True),
            (None, True),
        )):
            name = f"updated{index}"
            self.src.write_text(f"export function {name}(){{}}")
            with sp.Popen(
                [worker, "--fresh-session"], stdin=sp.PIPE, **self.opts
            ) as proc:
                try:
                    record = dict(pid=proc.pid, mode="fallback", startedAt=1)
                    if birth is not None:
                        record["processBirth"] = birth
                    if ready is not None:
                        record["ready"] = ready
                    entries[0].write_text(json.dumps(record))
                    entries[1].write_text(
                        json.dumps(dict(pid=os.getpid(), mode="rebuild", startedAt=1))
                    )
                    before = state()
                    output, err = proc.communicate(
                        (json.dumps(["query", name]) + "\n").encode(), timeout=5
                    )
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate()
                self.assertEqual(proc.returncode, 0, err)
                self.assertEqual([x["name"] for x in json.loads(output)], [name])
                self.assertEqual(self.names(), [name])
                self.assertEqual(state(), before)

    def test_short_writer(self):
        for i, flags in enumerate([[], ["--quiet"], ["-q"]]):
            with self.subTest(flags=flags), closing(sqlite3.connect(self.db)) as db:
                self.src.write_text(f"export function later{i}(){{}}")
                db.execute("BEGIN IMMEDIATE")
                with sp.Popen([BG, "sync", *flags], **self.opts) as proc:
                    try:
                        with self.assertRaises(sp.TimeoutExpired):
                            proc.wait(timeout=0.20)
                    finally:
                        db.rollback()
                    out, err = proc.communicate(timeout=4)
                    self.assertEqual(proc.returncode, 0, err)
                    if flags:
                        self.assertEqual(out + err, b"")
                    else:
                        self.assertEqual(json.loads(out)["changed"], 1)
                self.assertEqual(self.names(), [f"later{i}"])

    def test_busy_writer_is_not_success(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("BEGIN IMMEDIATE")
            result = sp.run([BG, "sync", "--quiet"], timeout=3, **self.opts)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout + result.stderr, b"")
            self.assertEqual(self.names(), ["earlier"])
        sp.run([BG, "sync", "-q"], timeout=4, check=True, **self.opts)
        self.assertEqual(self.names(), ["later"])

    def test_upgrade_must_not_adopt_an_index_missing_its_owner(self):
        # Format 59 is the first with a required workspace owner. Preserve
        # evidence of a damaged index rather than claiming it for this root.
        with closing(sqlite3.connect(self.db)) as db:
            owner, = db.execute("SELECT owner FROM project_identity WHERE slot=1").fetchone()
            db.executescript("PRAGMA user_version=59; DELETE FROM project_identity;")
            for command in ("sync", "index"):
                attempt = sp.run([BG, command], timeout=4, **self.opts)
                self.assertEqual(attempt.returncode, 1)
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 59)
                self.assertEqual(db.execute("SELECT * FROM project_identity").fetchall(), [])
                self.assertEqual(self.names(), ["earlier"])
            db.execute("INSERT INTO project_identity VALUES(1,?)", [owner])
            db.commit()
        sp.run([BG, "sync"], timeout=4, check=True, **self.opts)
        self.assertEqual(self.names(), ["later"])

    def test_connected_reader_rejects_changed_version(self):
        with sp.Popen(
            [BG.with_name("bloodgraph-worker"), "--session"], stdin=sp.PIPE, **self.opts
        ) as proc:

            def ask():
                proc.stdin.write(b'["status",""]\n')
                proc.stdin.flush()
                return json.loads(proc.stdout.readline())

            try:
                self.assertNotIn("error", ask())
                with closing(sqlite3.connect(self.db)) as db:
                    db.execute("PRAGMA user_version=9999")
                self.assertIn("unsupported index version", ask().get("error", ""))
            finally:
                proc.stdin.close()
                proc.wait(timeout=4)

    def test_version_rechecked_after_wait(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("PRAGMA user_version=9999")
            with sp.Popen([BG, "sync"], **self.opts) as proc:
                try:
                    with self.assertRaises(sp.TimeoutExpired):
                        proc.wait(timeout=0.20)
                finally:
                    db.commit()
                _, err = proc.communicate(timeout=4)
                self.assertEqual(proc.returncode, 1)
                self.assertIn(b"unsupported index version", err)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 9999)
            self.assertEqual(self.names(), ["earlier"])

    def test_automatic_checkpoint_yields_to_a_reader_then_reclaims_wal(self):
        worker = BG.with_name("bloodgraph-worker")
        wal = self.db.with_name("index.sqlite-wal")

        def automatic(name):
            self.src.write_text(f"export function {name}(){{}}")
            result = sp.run(
                [worker, "--fresh-session"],
                input=(json.dumps(["query", name]) + "\n").encode(),
                **self.opts,
                timeout=2,
                check=True,
            )
            self.assertEqual([r["name"] for r in json.loads(result.stdout)], [name])

        # Keep the connection open: closing the last writer can clean up
        # the log even if the automatic writer never checkpoints it.
        with closing(sqlite3.connect(self.db)) as reader:
            reader.execute("BEGIN")
            sql = "SELECT name FROM symbols WHERE kind='function'"
            self.assertEqual(reader.execute(sql).fetchall(), [("earlier",)])
            automatic("later")
            self.assertEqual(reader.execute(sql).fetchall(), [("earlier",)])
            self.assertGreater(wal.stat().st_size, 0)
            reader.rollback()
            self.assertEqual(reader.execute(sql).fetchall(), [("later",)])
            automatic("latest")
            self.assertEqual(reader.execute(sql).fetchall(), [("latest",)])
            self.assertEqual(wal.stat().st_size if wal.exists() else 0, 0)

    def test_fresh_reader_rechecks_peer_commit_behind_second_writer(self):
        # A committed WAL snapshot is readable while the next writer holds
        # IMMEDIATE. A commit alone does not establish source freshness.
        worker = BG.with_name("bloodgraph-worker")
        for restored in [True, False]:
            with (
                self.subTest(restored=restored),
                closing(sqlite3.connect(self.db)) as db,
            ):
                self.src.write_text("export function later(){}")
                db.execute("BEGIN IMMEDIATE")
                db.execute(f"CREATE TABLE signal{int(restored)}(id)")
                with sp.Popen(
                    [worker, "--fresh-session"], stdin=sp.PIPE, **self.opts
                ) as proc:
                    try:
                        with self.assertRaises(sp.TimeoutExpired):
                            proc.communicate(b'["query","earlier"]\n', timeout=0.25)
                        if restored:
                            self.src.write_text("export function earlier(){}")
                        db.commit()
                        db.execute("BEGIN IMMEDIATE")
                        out, err = proc.communicate(timeout=1.5)
                    finally:
                        db.rollback()
                    self.assertEqual(proc.returncode, 0, err)
                    reply = json.loads(out)
                    if restored:
                        self.assertEqual([r["name"] for r in reply], ["earlier"])
                    else:
                        self.assertIn("workspace changed", reply["error"])
                    self.assertEqual(self.names(), ["earlier"])


def live_sync(args):
    # Only public CLI behavior is shared. The engines coordinate writers differently.
    sys.path.insert(0, str(BG.parents[1] / "benchmarks"))
    from m1 import references
    from language_cells import indexed

    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        source = base / "source"
        source.mkdir()
        (source / "demo.ts").write_text("export function first(){}")
        for label, cmd in references(args).items():
            folder = base / label
            root = folder / "work"
            with indexed(label, cmd, source, folder) as (db, native):
                env = dict(
                    os.environ,
                    HOME=str(folder / "home"),
                    CODEGRAPH_TELEMETRY="0",
                    CODEGRAPH_NO_DAEMON="1",
                    CODEGRAPH_NO_UPDATE_CHECK="1",
                )
                if native:
                    env["PATH"] = ""
                for i, flag in enumerate(["--quiet", "-q"]):
                    (root / "demo.ts").write_text(f"export function updated{i}(){{}}")
                    result = sp.run(
                        [*cmd, "sync", flag],
                        cwd=root,
                        env=env,
                        capture_output=True,
                        timeout=30,
                        check=True,
                    )
                    if result.stdout or result.stderr:
                        raise ValueError(f"{label} noisy sync")
                    table = "symbols" if native else "nodes"
                    current = db.execute(
                        f"SELECT name FROM {table} WHERE kind='function'"
                    ).fetchall()
                    if current != [(f"updated{i}",)]:
                        raise ValueError(f"{label} failed to apply change")
                print(label, "2/2 silent changes verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", help="also compare silent CLI sync in isolated roots")
    parser.add_argument("--oracle", type=Path, default=BG.parents[1] / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.set_defaults(bin_dir=BG.parent)
    args, remaining = parser.parse_known_args()
    if args.node:
        live_sync(args)
    unittest.main(argv=[sys.argv[0], *remaining])
