"""Preserve source-site identity and scope across the Pascal comparison."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
import sqlite3
import unittest

from language_depth import pascal_sites


class PascalUnits(unittest.TestCase):
    def test_program_recoveries_are_exact_occurrences(self):
        with Path(__file__).with_name("pascal-uses-v93.csv").open() as f:
            sites = list(csv.DictReader(f))
        with Path(__file__).with_name("pascal-resolved-v93.csv").open() as f:
            resolved = list(csv.DictReader(f))
        for peer in ("release", "development"):
            pairs = {(r["source_id"], r["target_id"], r["relation"]) for r in resolved
                     if r["reference"] == peer}
            self.assertEqual(len(pairs), 4)

            def hits(engine):
                result = Counter()
                for r in sites:
                    key = (r["source_id"], r["target_id"], r["relation"])
                    if r["engine"] == engine and key in pairs:
                        result[key, r["path"], r["name"], r["line"]] += int(r["occurrences"])
                return result

            actual = hits("bloodgraph")
            self.assertEqual(actual, hits(peer))
            self.assertEqual({key for key, _, _, _ in actual}, pairs)
            self.assertEqual(sum(actual.values()), 4)
            self.assertEqual({(name, int(n)) for _, _, name, n in actual},
                             {("Torture", 7), ("TortureMore", 8), ("Local", 24), ("RunExample", 3)})

    def assert_recovery(self, version, endpoints, lines):
        with Path(__file__).with_name(f"pascal-uses-v{version}.csv").open() as f:
            sites = list(csv.DictReader(f))
        with Path(__file__).with_name(f"pascal-resolved-v{version}.csv").open() as f:
            resolved = list(csv.DictReader(f))
        for peer in ("release", "development"):
            pairs = {(r["source_id"], r["target_id"], r["relation"]) for r in resolved
                     if r["reference"] == peer}
            self.assertEqual(len(pairs), len(endpoints))
            self.assertEqual({(int(r["source_line"]), int(r["target_line"]), r["relation"])
                              for r in resolved if r["reference"] == peer}, endpoints)

            def hits(engine):
                return Counter((r["source_id"], r["target_id"], r["relation"],
                                int(r["line"]), int(r["occurrences"]), r["path"], r["name"])
                               for r in sites if r["engine"] == engine and
                               (r["source_id"], r["target_id"], r["relation"]) in pairs)

            found = hits("bloodgraph")
            self.assertEqual(found, hits(peer))
            self.assertEqual({key[:3] for key in found}, pairs)
            self.assertCountEqual([(key[3], key[4]) for key in found.elements()],
                                  [(line, 1) for line in lines])

    def test_pascal_type_sites_match_definition_not_forward(self):
        self.assert_recovery(94, {(57, 31, "extends"), (83, 31, "references"),
                                  (93, 87, "references")}, [57, 83, 93])

    def test_inherited_call_occurrences_select_the_right_parent_overload(self):
        self.assert_recovery(95, {(34, 30, "calls"), (182, 148, "calls"),
                                  (190, 165, "calls"), (195, 170, "calls")},
                             [36, 184, 185, 192, 197])

    def test_implicit_statements_match_both_pins_by_site(self):
        self.assert_recovery(109, {(148, 141, "calls"), (182, 201, "calls"),
                                   (240, 245, "calls"), (176, 146, "calls"),
                                   (181, 151, "calls")}, [154, 187, 242, 178, 183])

    def test_arity_preserves_all_other_pascal_sites(self):
        self.assert_recovery(110, {(171, 176, "calls"), (305, 310, "calls")}, [173, 307])

        def hits(v):
            with Path(__file__).with_name(f"pascal-uses-v{v}.csv").open() as f:
                return Counter(tuple(r.values()) for r in csv.DictReader(f)
                               if r["engine"] == "bloodgraph")

        old, new = hits(109), hits(110)
        self.assertEqual(sum((new - old).values()), 2)
        removed, = (old - new).elements()
        self.assertEqual(removed[-4:], ("Area2", "calls", "184", "1"))

    def test_compiler_variants_check_both_pins_and_preserve_multiplicity(self):
        path = Path(__file__).with_name("pascal-arity-v110.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        fixture = path.parents[1] / "tests/fixtures/pascal/arity/sample.lpr"
        self.assertEqual(rows[0]["source"], hashlib.sha256(fixture.read_bytes()).hexdigest())
        self.assertEqual(len(rows), 30)
        for i in range(0, len(rows), 5):
            control, *records = rows[i:i+5]
            results = {r["engine"]: r for r in records}
            self.assertEqual(set(results), {"bloodgraph", "baseline", *meta["pins"]})
            result = results["bloodgraph"]
            self.assertEqual(result["matched"], len(control["expected"]))
            self.assertEqual((result["missing"], result["extra"]), ([], []))
            for peer in meta["pins"]:
                self.assertIn([24, 4, 26], results[peer]["extra"])

    def test_pascal_site_filter_and_multiplicity(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE symbols(id, path, name);
        CREATE TABLE edges(src, dst, kind, line);
        INSERT INTO symbols VALUES(1,'main.LPR','main'), (2,'one.pas','Tick'), (3,'other.cs','other');
        INSERT INTO edges VALUES(1,2,'calls',5), (1,2,'calls',5), (1,2,'contains',2), (3,2,'calls',6);
        """)
        (row,) = pascal_sites(db, True)
        self.assertEqual((row["path"], row["line"], row["occurrences"]), ("main.LPR", 5, 2))


if __name__ == "__main__":
    unittest.main()
