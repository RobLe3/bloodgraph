"""Non-vacuity and scoring checks, including negative controls."""

import sqlite3
from collections import defaultdict
import unittest
from language_depth import routes, group, differences, diagnostics, cross_sites
from language_links import examples, evaluate


class Coverage(unittest.TestCase):
    def test_cross_sites_preserve_occurrences_and_exclude_same_family_extensions(self):
        files = {"a.ts": ("TS", ".ts"), "b.mts": ("TS", ".mts"), "c.js": ("JS", ".js")}
        for native in (True, False):
            with self.subTest(native=native):
                db = sqlite3.connect(":memory:")
                self.addCleanup(db.close)
                table = "symbols" if native else "nodes"
                db.execute(f"CREATE TABLE {table} (id, name, " +
                           ("path, start)" if native else "file_path, start_line)"))
                db.execute("CREATE TABLE edges (kind, line, " +
                           ("src, dst)" if native else "source, target)"))
                db.executemany(f"INSERT INTO {table} VALUES (?,?,?,?)",
                               [(i, "dup", path, i + 1) for i, path in enumerate(files)])
                db.executemany("INSERT INTO edges VALUES (?,?,?,?)",
                               [("calls", 7, 0, 2)] * 2 + [("calls", 7, 0, 1),
                                ("calls", 9, 0, 2), ("references", None, 2, 0)])
                rows = list(cross_sites(db, native, files))
                self.assertEqual(len(rows), 3)
                self.assertEqual({(r["source_id"], r["target_id"], r["relation"],
                                   r["line"], r["occurrences"]) for r in rows},
                                 {(0, 2, "calls", 7, 2), (0, 2, "calls", 9, 1),
                                  (2, 0, "references", None, 1)})

    def test_relationship_audit_keeps_pin_direction_and_missing_endpoints(self):
        files = {"a.ts": ("TypeScript", ".ts"), "b.rs": ("Rust", ".rs")}
        graphs = {
            name: defaultdict(set) for name in ("release", "development", "bloodgraph")
        }
        for label, g in graphs.items():
            for n, path in enumerate(files):
                if n == 1 and label == "development":
                    continue
                g[files[path], "declarations"].add(
                    (str(n), "function", "f", "f", path, 1, 1, 0)
                )
        route = files["a.ts"]
        graphs["bloodgraph"][route, "calls"].add(("0", "1", "calls"))
        graphs["release"][route, "calls"].add(("0", "1", "calls"))
        graphs["release"][route, "other"].add(("0", "0", "references"))
        rows = list(differences(files, graphs))
        self.assertEqual(
            [
                (r["reference"], r["only"], r["relation"], r["scope"], r["absent_ids"])
                for r in rows
            ],
            [
                ("release", "release", "references", "file", "neither"),
                ("development", "bloodgraph", "calls", "cross-language", "target"),
            ],
        )

    def test_warning_audit_includes_peer_only_and_same_route_neighbors(self):
        route = ("Rust", ".rs")
        files = {"a.rs": route, "b.rs": route}
        graphs = {
            name: defaultdict(set) for name in ("release", "development", "bloodgraph")
        }
        graphs["development"][route, "diagnostics"].add("a.rs")
        for graph in graphs.values():
            for n, path in enumerate(files):
                graph[route, "declarations"].add(
                    (str(n), "function", "f", "f", path, 1, 1, 0)
                )
            graph[route, "calls"].add(("1", "0", "calls"))
        graphs["bloodgraph"][route, "calls"].add(("0", "1", "calls"))
        rows = list(diagnostics(files, graphs))
        self.assertEqual([r["path"] for r in rows], ["a.rs", "a.rs"])
        self.assertEqual([r["ref_warning"] for r in rows], [0, 1])
        self.assertEqual(rows[1]["nodes_shared"], 1)
        self.assertEqual(rows[0]["outgoing_shared"], 0)
        self.assertEqual(rows[1]["outgoing_bg_only"], 1)

    def test_routes(self):
        doc = """## Supported Languages
| Language | Extension | Status |
|----------|-----------|--------|
| Erlang | `.app.src`, `.app` | Full |
| R | `.R` `.r` | Full |
## Other
| Not a language | `.txt` | Full |
"""
        table = routes(doc)
        self.assertEqual(group("x.app.src", table), ("Erlang", ".app.src"))
        self.assertEqual(group("x.R", table), ("R", ".R"))
        self.assertIsNone(group("x.txt", table))
        with self.assertRaises(ValueError):
            routes(doc.replace("`.R` `.r`", "not stated"))

    def test_positive_decoy_and_missing_endpoint(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE symbols(id,path,name,kind);
        CREATE TABLE edges(src,dst,kind);
        INSERT INTO symbols VALUES(1,'probe.py','entrypy','function'),
          (2,'probe.py','leafpy','function'),(3,'probe.py','unusedpy','function');
        """)
        probe = next(x for x in examples() if x[0] == "py")

        def result():
            return evaluate(db, True, probe)["exact"]

        self.assertFalse(result())
        db.execute("INSERT INTO edges VALUES(1,2,'calls')")
        self.assertTrue(result())
        db.execute("INSERT INTO edges VALUES(1,3,'calls')")
        self.assertFalse(result())
        db.execute("DELETE FROM edges")
        db.execute("DELETE FROM symbols")
        self.assertFalse(result())


if __name__ == "__main__":
    unittest.main()
