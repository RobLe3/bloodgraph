"""Preserve OCaml application targets and the surrounding language matrix."""
import csv
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class OcamlUnitReview(unittest.TestCase):
    def test_typed_applications_and_missing_discovery(self):
        path = Path(__file__).with_name("ocaml-calls-v117.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("objc-calls-v116.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        cases = {(row["engine"], row["variant"]): row for row in rows}
        self.assertEqual(len(rows), len(cases))
        self.assertEqual(len(rows), 8)
        for engine in ("baseline", "bloodgraph", *PINS):
            for variant in ("duplicate", "distinct"):
                row = cases[engine, variant]
                if engine == "bloodgraph":
                    self.assertEqual(row["matched"], 3)
                    self.assertEqual(row["missing"], [])
                    self.assertEqual(row["extra"], [])
                else:
                    self.assertEqual((row["status"], row["indexed"]), ("undiscovered", 0))
                    self.assertNotIn("matched", row)

    def test_breadth_gains_are_confined_to_ocaml(self):
        def read(v):
            with Path(__file__).with_name(f"breadth-v{v}.csv").open() as f:
                return {(r["language"], r["variant"]): r for r in csv.DictReader(f)}

        old, new = read(116), read(117)
        self.assertEqual(old.keys(), new.keys())
        self.assertEqual(len(new), 80)
        for k, row in new.items():
            wanted = old[k]
            if k[0] == "OCaml":
                wanted = dict(wanted, definitions="8", exact_calls="3", all_checks="1",
                              local="exact", unique="exact", duplicate_name="exact", noncall="clear")
            self.assertEqual(row, wanted)
