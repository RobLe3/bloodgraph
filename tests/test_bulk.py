"""Fresh parallel parsing, transactional rebuilds and subsequent incremental writes."""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

APP = Path(__file__).resolve().parents[1] / "dist/bloodgraph"
TABLES = (
    "files",
    "symbols",
    "refs",
    "bindings",
    "static_members",
    "edges",
    "next_roots",
    "workspace_entries",
)


class Bulk(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.index = self.root / ".bloodgraph/index.sqlite"
        for i in range(60):
            (self.root / f"item{i:02}.ts").write_text(
                f"export function chosen{i}() {{return {i};}}\n"
            )
        (self.root / "entry.ts").write_text(
            "import {chosen48} from './item48'; export function pick(){return chosen48()}"
        )
        (self.root / "entry.blood").write_text(
            "namespace test\npub fn counted() -> u64 { 7 }\n"
        )
        (self.root / "entry.rs").write_text("pub fn follow() -> i32 { 4 }\n")
        self.assertEqual(self.cli("index")["incomplete"], 0)

    def cli(self, *args, fail=False):
        result = sp.run(
            [APP, *args, "--json"],
            cwd=self.root,
            env=dict(os.environ, PATH=""),
            capture_output=True,
            timeout=12,
            text=True,
        )
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def snapshot(self):
        with closing(sqlite3.connect(self.index)) as db:
            db.execute("INSERT INTO terms(terms,rank) VALUES('integrity-check',1)")
            return {
                t: sorted(map(repr, db.execute("SELECT * FROM " + t))) for t in TABLES
            }

    def test_bulk_and_rebuild_keep_the_same_access_paths(self):
        def indexes():
            with closing(sqlite3.connect(self.index)) as db:
                self.assertEqual(
                    db.execute("PRAGMA integrity_check").fetchall(), [("ok",)]
                )
                return dict(
                    db.execute(
                        "SELECT name,sql FROM sqlite_schema WHERE type='index' AND sql IS NOT NULL"
                    )
                )

        original = indexes()
        self.assertTrue(
            {
                "refs_path",
                "sym_path",
                "sym_q",
                "sym_name",
                "edge_src",
                "edge_dst",
                "edge_path",
                "bind_path",
                "static_path",
            }
            <= original.keys()
        )
        self.cli("index")
        self.assertEqual(indexes(), original)
        (self.root / "item05.ts").unlink()
        self.cli("sync")
        self.assertEqual(indexes(), original)

    def test_bulk_matches_rebuild_and_incremental_search(self):
        graph = self.snapshot()
        self.assertEqual([x["name"] for x in self.cli("callers", "chosen48")], ["pick"])
        self.assertEqual(self.cli("query", "chosen48")[0]["name"], "chosen48")
        self.cli("index")
        self.assertEqual(self.snapshot(), graph)
        (self.root / "item48.ts").write_text("export function renewed() {}")
        (self.root / "item40.ts").unlink()
        self.assertEqual(self.cli("sync")["changed"], 2)
        self.assertFalse(self.cli("query", "chosen48"))
        self.assertFalse(self.cli("query", "chosen40"))
        self.assertEqual(self.cli("query", "renewed")[0]["name"], "renewed")
        updated = self.snapshot()
        self.cli("index")
        self.assertEqual(self.snapshot(), updated)

    def test_early_writer_failure_releases_parsers_and_rolls_back(self):
        graph = self.snapshot()
        with closing(sqlite3.connect(self.index)) as db:
            db.execute(
                "CREATE TRIGGER refuse BEFORE INSERT ON symbols WHEN NEW.name='chosen2' BEGIN SELECT RAISE(ABORT,'reject bulk'); END"
            )
        (self.root / "item00.ts").unlink()
        self.assertIn("reject bulk", self.cli("index", fail=True))
        self.assertEqual(self.snapshot(), graph)
        self.assertEqual(self.cli("query", "chosen0")[0]["name"], "chosen0")

    def test_large_handoff_and_queued_files_survive_rollback(self):
        before = self.snapshot()
        # Multiple lanes encounter results larger than the queue budget.
        # A writer failure must also release senders waiting for ownership.
        for n in (4, 5, 6, 19, 27, 45):
            path = self.root / f"item{n:02}.ts"
            path.write_text(path.read_text() + "/*" + "x" * (144 * 1024) + "*/")
        with closing(sqlite3.connect(self.index)) as db:
            db.execute(
                "CREATE TRIGGER refuse BEFORE INSERT ON symbols WHEN NEW.name='chosen3' "
                "BEGIN SELECT RAISE(ABORT,'reject queued bulk'); END"
            )
        self.assertIn("reject queued bulk", self.cli("index", fail=True))
        self.assertEqual(self.snapshot(), before)
        with closing(sqlite3.connect(self.index)) as db:
            db.execute("DROP TRIGGER refuse")
        self.cli("index")
        after = self.snapshot()
        self.assertNotEqual(before, after)
        self.cli("index")
        self.assertEqual(after, self.snapshot())
        self.assertEqual([x["name"] for x in self.cli("callers", "chosen48")], ["pick"])

    def test_flow_pragma_routes_on_parallel_rebuild_and_single_file_sync(self):
        for suffix in ("js", "jsx"):
            (self.root / ("model." + suffix)).write_text(
                "// @flow\nexport type Shape" + suffix + " = {| label: string |};\n"
            )
        self.cli("index")
        for suffix in ("js", "jsx"):
            with self.subTest(suffix=suffix):
                hits = self.cli("query", "Shape" + suffix)
                self.assertIn(
                    ("model." + suffix, "type_alias"),
                    [(r["path"], r["kind"]) for r in hits],
                )
        (self.root / "model.js").write_text(
            "// @flow\nexport type Outline = {| angle: number |};\n"
        )
        self.cli("sync")
        self.assertEqual(self.cli("query", "Outline")[0]["kind"], "type_alias")
        before = self.snapshot()
        self.cli("index")
        self.assertEqual(before, self.snapshot())

    def test_bad_source_cannot_leak_into_later_files(self):
        (self.root / "item13.ts").write_bytes(b"\xff")
        self.assertEqual(self.cli("index")["incomplete"], 1)
        self.assertFalse(self.cli("query", "chosen13"))
        self.assertEqual(self.cli("query", "chosen59")[0]["name"], "chosen59")
        self.snapshot()


if __name__ == "__main__":
    unittest.main()
