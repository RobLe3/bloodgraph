"""Verify retained evidence, not just totals from the comparison."""
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import unittest

from mixed_sites import fixture, check_oracle

ROOT = Path(__file__).parent


class MixedSites(unittest.TestCase):
    def test_exact_oracle_coverage_and_rebuilds(self):
        rows = [json.loads(line) for line in (ROOT / "mixed-sites-v147.jsonl").read_text().splitlines()]
        by_engine = {(r["state"], r["engine"]): r for r in rows}
        self.assertEqual(len(by_engine), len(rows))
        self.assertEqual(len(rows), 10)
        for state in ("initial", "redirect", "bind", "restore"):
            oracle = by_engine[state, "ts5.9.3"]
            check_oracle(oracle["sites"], state)
            self.assertEqual(oracle["files"], {
                k: sha256(v.encode()).hexdigest() for k, v in fixture(state).items()
            })
            positive = sorted(r for r in oracle["sites"] if r[3] is not None)
            negative = [r for r in oracle["sites"] if r[3] is None]
            actual = by_engine[state, "bloodgraph"]
            self.assertEqual(actual["sites"], positive)
            self.assertIs(actual["equivalent"], None if state == "initial" else True)
            if state == "initial":
                for engine in ("release", "development"):
                    peer = by_engine[state, engine]["sites"]
                    self.assertEqual(sorted(r for r in peer if r[2] == 2), positive)
                    self.assertEqual(sorted(r[:3] for r in peer if r[2] == 3),
                                     sorted(r[:3] for r in negative))
                    self.assertEqual(len(peer), 8)
            with self.assertRaises(ValueError):
                check_oracle(oracle["sites"][:-1], state)

    def test_each_cross_review_names_exact_observed_lines_on_its_pin(self):
        with (ROOT / "cross-sites-v147.csv").open() as f:
            sites = list(csv.DictReader(f))
        with (ROOT / "depth-reviews.csv").open() as f:
            reviews = [r for r in csv.DictReader(f) if r["evidence"].startswith("cross-sites-v147.csv ")]
        for engine in ("release", "development"):
            selected = [r for r in reviews if r["reference"] == engine]
            self.assertEqual(len(selected), 36)
            self.assertEqual(len({(r["source_id"], r["target_id"], r["relation"]) for r in selected}), 36)
            occurrences = Counter()
            for r in selected:
                self.assertEqual((r["only"], r["scope"], r["classification"]),
                                 (engine, "cross-language", "CodeGraph defect"))
                matches = [s for s in sites if s["engine"] == engine and all(
                    s[k] == r[k] for k in ("source_file", "source_line", "source_id",
                                            "target_file", "target_line", "target_id", "relation")
                )]
                self.assertTrue(matches)
                lines = ",".join(str(i) for i in sorted(int(s["line"]) for s in matches))
                self.assertTrue(r["evidence"].startswith(f"cross-sites-v147.csv L{lines}: "))
                occurrences[r["relation"]] += sum(int(s["occurrences"]) for s in matches)
            self.assertEqual(occurrences, Counter(calls=22, imports=11, implements=2,
                                                  instantiates=1, references=2))

    def test_jvm_report_retains_the_failing_positive_and_negative_controls(self):
        from mixed_jvm import EXPECTED, score

        oracle, *rows = [json.loads(line) for line in
                         (ROOT / "mixed-jvm-v147.jsonl").read_text().splitlines()]
        self.assertEqual(len(oracle["errors"]), 4)
        self.assertEqual(len(rows), 6)
        for layout in ("valid", "with-errors"):
            engines = {r["engine"]: r for r in rows if r["layout"] == layout}
            self.assertEqual(set(engines), {"release", "development", "bloodgraph"})
            for name, row in engines.items():
                self.assertEqual(list(map(tuple, sorted(row["found"] + row["missing"]))), EXPECTED)
                self.assertEqual(len(row["found"]), 0 if name == "bloodgraph" else 4)
                bad = layout == "with-errors" and name != "bloodgraph"
                self.assertEqual(len(row["extra"]), 2 if bad else 0)
                if bad:
                    self.assertEqual({(r[0], r[2], r[5]) for r in row["extra"]},
                                     {("Delegation.kt", "implements", "Marker"),
                                      ("Shapes.kt", "implements", "Marker")})

        fields = ("source_file", "source_name", "relation", "line",
                  "target_file", "target_name", "target_line")
        sites = [dict(zip(fields, r), occurrences=1) for r in EXPECTED]
        self.assertEqual(score(sites), dict(found=EXPECTED, missing=[], extra=[]))
        sites[0]["occurrences"] = 2
        self.assertEqual(score(sites)["extra"], [EXPECTED[0]])
        sites[0].update(line=20, occurrences=1)
        self.assertEqual(score(sites)["missing"], [EXPECTED[0]])

    def test_jvm_bridge_preserves_only_the_verified_targets(self):
        from mixed_jvm import EXPECTED

        baseline, candidate = [
            [json.loads(line) for line in (ROOT / f"mixed-jvm-v{v}.jsonl").read_text().splitlines()]
            for v in (147, 148)
        ]
        self.assertEqual(candidate[0], baseline[0])
        self.assertEqual(len(candidate), len(baseline))
        for old, new in zip(baseline[1:], candidate[1:]):
            if old["engine"] != "bloodgraph":
                self.assertEqual(new, old)
                continue
            self.assertEqual(new["engine"], old["engine"])
            self.assertEqual(new["layout"], old["layout"])
            self.assertEqual(list(map(tuple, new["found"])), EXPECTED)
            self.assertEqual((new["extra"], new["missing"]), ([], []))
