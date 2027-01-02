"""Reject apparent tuple improvements caused by losing the containing calls."""
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import digest
from swift_tuple import SOURCE, slots


class SwiftTuple(unittest.TestCase):
    def test_positions_and_direct_destinations(self):
        path = Path(__file__).with_name("swift-tuple-v139.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual(meta["source"], digest(SOURCE))
        self.assertEqual(meta["pins"], PINS)
        self.assertEqual(meta["positions"], [["5", "0"], ["6", "1"]])
        self.assertCountEqual([row["engine"] for row in rows], ["baseline", "bloodgraph", *PINS])
        valid = [[line, name] for line in (5, 6) for name in ("input", "operations")]
        wrong = [[5, ".0"], [6, "(operations().1)"]]
        for row in rows:
            self.assertCountEqual(row["calls"], [
                [caller, line, "slots.swift", name, start]
                for caller, line in (("run", 5), ("other", 6))
                for name, start in (("input", 1), ("operations", 3))
            ])
            if row["engine"] == "bloodgraph":
                self.assertEqual(row["slots"], [[5, "0"], [6, "1"]])
                self.assertCountEqual(row["named_rows"], valid)
            else:
                # The pins retain only unresolved names in this table.
                self.assertCountEqual(row["named_rows"],
                                      wrong if row["engine"] in PINS else wrong + valid)

    def test_incomplete_compiler_evidence_is_not_a_pass(self):
        with self.assertRaises(ValueError):
            slots("tuple_element_expr location=slots.swift:5:38 field #=0")
