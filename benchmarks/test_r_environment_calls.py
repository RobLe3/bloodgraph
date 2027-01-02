"""Protect exact R call ownership, both layouts and the runtime control."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE

ROOT = Path(__file__).parent


def read(name):
    with (ROOT / name).open() as f:
        return list(csv.DictReader(f))


class REnvironment(unittest.TestCase):
    def test_exact_calls_against_both_pins(self):
        meta, *rows = map(json.loads, (ROOT / "r-calls-v137.jsonl").read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = ROOT / "solidity-calls-v136.jsonl"
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        expected = []
        for variant in ("duplicate", "distinct"):
            for label in ("baseline", *PINS):
                expected.append(dict(engine=label, variant=variant, matched=1, missing=[
                    ["entry.R", "ask_shared", "tariff.R", "zone_rate"],
                    ["entry.R", "ask_unique", "tariff.R", "extra_rate"],
                ], extra=[]))
            expected.append(dict(engine="bloodgraph", variant=variant, matched=3,
                                 missing=[], extra=[]))
        self.assertCountEqual(rows, expected)

    def test_only_r_gains_in_both_layouts(self):
        expected = read("breadth-v136.csv")
        self.assertEqual(len({(r["language"], r["variant"]) for r in expected}), 80)
        for row in expected:
            if row["language"] == "R":
                self.assertEqual((row["unique"], row["duplicate_name"]), ("missing", "missing"))
                row.update(exact_calls="3", all_checks="1", unique="exact", duplicate_name="exact")
        self.assertCountEqual(read("breadth-v137.csv"), expected)

    def test_runtime_evidence_matches_fixed_inputs(self):
        oracle = json.loads((ROOT / "r-environment-oracle.json").read_text())
        self.assertEqual(oracle["version"], "R version 4.4.2 (2024-10-31)")
        self.assertEqual(oracle["result"], {"charge(2)": 9, "duplicate()": 22, "fallback()": 102,
                                            "hidden(other)": 300, "shadow()": 300})
        self.assertEqual(set(oracle["files"]), {"entry.R", "lib/billing.R", "backup.R"})
        for name, digest in oracle["files"].items():
            data = (ROOT.parent / "tests/fixtures/r" / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)

    def test_depth_change_is_one_partial_r_file_per_pin(self):
        expected = read("depth-v136.csv")
        for r in expected:
            if r["language"] == "R" and r["extension"] == ".R":
                self.assertEqual(r["bg_diagnostics"], "1")
                r["bg_diagnostics"] = "2"
        self.assertEqual(read("depth-v137.csv"), expected)
        warnings = read("diagnostics-v136.csv")
        for pin in PINS:
            warnings.append(dict(path="__tests__/fixtures/kernel-parity/broken-shapes.R",
                                 reference=pin, bg_warning="1", ref_warning="0",
                                 nodes_shared="25", nodes_bg_only="0", nodes_ref_only="0",
                                 outgoing_shared="25", outgoing_bg_only="0", outgoing_ref_only="0"))
        self.assertCountEqual(read("diagnostics-v137.csv"), warnings)
