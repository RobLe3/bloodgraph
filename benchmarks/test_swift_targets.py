"""Preserve SwiftPM evidence separately from flat, source-only receivers."""
import csv
import hashlib
from collections import Counter
import json
from pathlib import Path
import unittest

from swift_targets import INPUTS, PROVIDER, SITES, SIBLINGS, sibling_expected


class SwiftTargets(unittest.TestCase):
    def test_matched_sites_and_no_false_calls(self):
        self.assert_scores("swift-targets-v106.csv", INPUTS, [])

    def test_sibling_targets_and_unrelated_extension(self):
        file = Path(__file__).with_name("swift-siblings-v108.json")
        data = json.loads(file.read_text())
        self.assertEqual(data["input_sha256"],
                         hashlib.sha256(json.dumps(SIBLINGS, sort_keys=True).encode()).hexdigest())
        self.assertEqual(set(data["observed"]), {"bloodgraph", "release", "development", "baseline"})
        for engine, rows in data["observed"].items():
            self.assertEqual(Counter(map(tuple, rows)),
                             Counter() if engine == "baseline" else sibling_expected())
        beta = [(name, site, PROVIDER, "score", 2) for site, (name, line) in SITES.items() if line == 2]
        self.assert_scores("swift-siblings-v108.csv", SIBLINGS, beta)

    def assert_scores(self, filename, inputs, baseline):
        with Path(__file__).with_name(filename).open() as source:
            rows = list(csv.DictReader(source))
        self.assertEqual({row["input_sha256"] for row in rows},
                         {hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()})
        self.assertEqual({r["engine"] for r in rows},
                         {"baseline", "bloodgraph", "release", "development"})
        correct = {(name, site, PROVIDER, "score", line) for site, (name, line) in SITES.items()}
        for engine in ("baseline", "bloodgraph", "release", "development"):
            def endpoints(column):
                return [(r["caller"], int(r["line"]), r["path"], r["method"], int(r["target"]))
                        for r in rows if r["engine"] == engine for _ in range(int(r[column]))]

            self.assertCountEqual(endpoints("expected"), correct)
            observed = endpoints("observed")
            if engine == "baseline":
                self.assertCountEqual(observed, baseline)
            elif engine == "bloodgraph":
                self.assertCountEqual(observed, correct)
            else:
                # The references pick the parameter, not the inner binding.
                self.assertCountEqual(observed, [(name, site, path, method, 1 if site in (2, 7, 10) else line)
                                                 for name, site, path, method, line in correct])
