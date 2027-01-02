import csv
from collections import Counter
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory

from depth_review import check_inventory, latest_matrix, review, UNRESOLVED


class EndpointReview(unittest.TestCase):
    def setUp(self):
        with Path(__file__).with_name("depth-reviews.csv").open() as f:
            self.samples = list(csv.DictReader(f))

    def test_default_matrix_uses_latest_numbered_snapshot(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            for name in ("depth-v99.csv", "depth-v110.csv", "depth-v111-diagnostic.csv"):
                (folder / name).touch()
            self.assertEqual(latest_matrix(folder), folder / "depth-v110.csv")
        self.assertIn(latest_matrix(Path(__file__).parent).name,
                      Path(__file__).with_name("DEPTH.md").read_text())

    def test_reviewed_defects_do_not_clear_the_quality_gate(self):
        from depth_review import blocks_parity

        for category in ("Unresolved evidence", "Unsupported construct", "Bloodgraph defect"):
            self.assertTrue(blocks_parity(category))
        for category in ("CodeGraph defect", "Legitimate semantic difference"):
            self.assertFalse(blocks_parity(category))

    def test_decisions_are_per_pin_and_endpoint(self):
        decision = self.samples[0]
        rows = review(self.samples, [decision])
        self.assertEqual(rows[0], decision)
        self.assertTrue(all(r["classification"] == UNRESOLVED for r in rows[1:]))
        self.assertEqual(review(self.samples, self.samples), self.samples)
        for bad in (
            dict(target_line="0"),
            dict(source_id="new"),
            dict(evidence=" "),
            dict(classification="safe"),
        ):
            with self.assertRaises(ValueError):
                review(self.samples, [dict(decision, **bad)])
        with self.assertRaises(ValueError):
            review(self.samples, [decision, decision])
        with self.assertRaises(ValueError):
            review(self.samples + [decision], [])

    def test_reviewed_dart_links_preserve_site_identity_and_multiplicity(self):
        with Path(__file__).with_name("dart-sites-v64.csv").open() as f:
            sites = list(csv.DictReader(f))
        for peer in ("release", "development"):
            reviewed = [
                r
                for r in self.samples
                if r["reference"] == peer and "dart-sites-v64.csv" in r["evidence"]
            ]
            self.assertEqual(len(reviewed), 38)
            pairs = {(r["source_id"], r["target_id"]) for r in reviewed}
            self.assertEqual(len(pairs), 20)
            for pair in pairs:
                def occurrences(engine):
                    rows = Counter()
                    for r in sites:
                        key = (r["source_id"], r["target_id"])
                        if r["engine"] != engine or key != pair:
                            continue
                        allowed = ("instantiates",)
                        if engine == "bloodgraph":
                            allowed += ("calls",)
                        self.assertIn(r["relation"], allowed)
                        rows[r["path"], r["name"], r["line"]] += int(r["occurrences"])
                    return rows

                native = occurrences("bloodgraph")
                self.assertTrue(native)
                self.assertEqual(native, occurrences(peer))

    def test_swift_call_sites_and_constructor_kinds(self):
        with Path(__file__).with_name("swift-sites-v90.csv").open() as f:
            sites = list(csv.DictReader(f))
        with Path(__file__).with_name("swift-resolved-v90.csv").open() as f:
            resolved = list(csv.DictReader(f))
        for peer in ("release", "development"):
            def pairs(rows):
                return {(r["source_id"], r["target_id"]) for r in rows if r["reference"] == peer}

            calls = pairs(resolved)
            constructors = pairs(
                r for r in self.samples
                if r["language"] == "Swift" and "swift-sites-v90.csv" in r["evidence"]
            )
            self.assertEqual((len(calls), len(constructors)), (7, 3))

            def observed(engine, selected):
                result = Counter()
                for r in sites:
                    key = (r["source_id"], r["target_id"])
                    if r["engine"] != engine or key not in selected:
                        continue
                    kind = "instantiates" if key in constructors and engine == peer else "calls"
                    self.assertEqual(r["relation"], kind)
                    result[key, r["path"], r["line"]] += int(r["occurrences"])
                self.assertEqual({key for key, _, _ in result}, selected)
                return result

            for selected, n in [(calls, 8), (constructors, 3)]:
                actual = observed("bloodgraph", selected)
                self.assertEqual(sum(actual.values()), n)
                self.assertEqual(actual, observed(peer, selected))

    def test_swift_recovered_values_preserve_sites_not_just_pairs(self):
        with Path(__file__).with_name("swift-uses-v91.csv").open() as f:
            sites = list(csv.DictReader(f))
        with Path(__file__).with_name("swift-resolved-v91.csv").open() as f:
            fixed = list(csv.DictReader(f))
        for peer in ("release", "development"):
            pairs = {(r["source_id"], r["target_id"], r["relation"]) for r in fixed if r["reference"] == peer}
            self.assertEqual(Counter(k for _, _, k in pairs), {"calls": 2, "references": 9, "instantiates": 1})

            def observed(engine):
                result = Counter()
                for r in sites:
                    key = (r["source_id"], r["target_id"], r["relation"])
                    if r["engine"] == engine and key in pairs:
                        result[key, r["path"], r["line"]] += int(r["occurrences"])
                self.assertEqual({key for key, _, _ in result}, pairs)
                return result

            actual = observed("bloodgraph")
            self.assertEqual(sum(actual.values()), 12)
            self.assertEqual(actual, observed(peer))
        self.assertEqual(
            sorted((r["name"], r["line"], r["occurrences"]) for r in sites
                   if r["engine"] == "bloodgraph" and r["relation"] == "references"
                   and r["name"] in ("store", "rootQueue")),
            [("rootQueue", "28", "1"), ("store", "20", "1"), ("store", "39", "1")],
        )

    def test_swift_unbound_field_and_damaged_selector_are_distinct(self):
        with Path(__file__).with_name("swift-uses-v91.csv").open() as f:
            sites = list(csv.DictReader(f))
        for peer in ("release", "development"):
            decisions = [r for r in self.samples
                         if r["reference"] == peer and "swift_type_scope.py" in r["evidence"]]
            self.assertEqual(len(decisions), 2)
            observed = set()
            for item in decisions:
                matched = [s for s in sites if s["source_id"] == item["source_id"]
                           and s["target_id"] == item["target_id"] and s["engine"] in (peer, "bloodgraph")]
                self.assertEqual(len(matched), 1)
                site = matched[0]
                self.assertEqual((site["engine"], site["occurrences"]), (peer, "1"))
                observed.add((site["line"], site["name"], site["relation"], item["classification"]))
            self.assertEqual(observed, {
                ("87", "forced", "calls", "CodeGraph defect"),
                ("76", "callback", "references", "Unsupported construct"),
            })

    def test_reviewed_subset_is_not_the_inventory(self):
        with Path(__file__).with_name("depth-v48.csv").open() as matrix:
            with self.assertRaises(ValueError):
                check_inventory(self.samples, csv.DictReader(matrix))
