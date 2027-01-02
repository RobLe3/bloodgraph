"""Preserve Tcl namespace controls and the rest of the breadth panel."""
import csv
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class TclReview(unittest.TestCase):
    def test_reference_discovery_and_exact_tcl_targets(self):
        path = Path(__file__).with_name("tcl-calls-v118.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        self.assertTrue(meta["tcl"])
        previous = path.with_name("ocaml-calls-v117.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        expected = []
        for variant in ("duplicate", "distinct"):
            expected.append(dict(engine="bloodgraph", variant=variant, matched=3,
                                 missing=[], extra=[]))
            for label in ("baseline", *PINS):
                expected.append(dict(engine=label, variant=variant, indexed=0,
                                     status="undiscovered"))
        self.assertCountEqual(rows, expected)

    def test_only_tcl_changes_in_both_layouts(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(117)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Tcl", variant]
            self.assertEqual(row["definitions"], "0")
            row.update(definitions="8", exact_calls="3", all_checks="1", local="exact",
                       unique="exact", duplicate_name="exact", noncall="clear")
        self.assertEqual(read(118), expected)
