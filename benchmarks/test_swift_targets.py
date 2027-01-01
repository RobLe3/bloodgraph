"""Preserve SwiftPM evidence separately from flat, source-only receivers."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from swift_targets import INPUTS, PROVIDER, SITES


class SwiftTargets(unittest.TestCase):
    def test_matched_sites_and_no_false_calls(self):
        with Path(__file__).with_name("swift-targets-v106.csv").open() as source:
            rows = list(csv.DictReader(source))
        self.assertEqual({row["input_sha256"] for row in rows},
                         {hashlib.sha256(json.dumps(INPUTS, sort_keys=True).encode()).hexdigest()})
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
                self.assertEqual(observed, [])
            elif engine == "bloodgraph":
                self.assertCountEqual(observed, correct)
            else:
                # The references pick the parameter, not the inner binding.
                self.assertCountEqual(observed, [(name, site, path, method, 1 if site in (2, 7, 10) else line)
                                                 for name, site, path, method, line in correct])
