"""Preserve static class-message targets and the surrounding language matrix."""
import csv
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class ObjcMessageReview(unittest.TestCase):
    def test_selectors_choose_the_class_implementation(self):
        path = Path(__file__).with_name("objc-calls-v116.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("php-calls-v115.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        cases = {(row["engine"], row["variant"]): row for row in rows}
        self.assertEqual(len(rows), len(cases))
        self.assertEqual(len(rows), 8)
        for engine in ("baseline", "bloodgraph", *PINS):
            for variant in ("duplicate", "distinct"):
                row = cases[engine, variant]
                missing = [
                    ["Counter.m", "mintFresh", "Quarry.m", "freshStone"],
                    ["Counter.m", "mintNamed", "Quarry.m", "commonStone"],
                ] if engine == "baseline" else []
                self.assertEqual(row["matched"], 3 - len(missing))
                self.assertCountEqual(row["missing"], missing)
                self.assertEqual(row["extra"], [])

    def test_breadth_gains_are_confined_to_objc(self):
        def read(v):
            with Path(__file__).with_name(f"breadth-v{v}.csv").open() as f:
                return {(r["language"], r["variant"]): r for r in csv.DictReader(f)}

        old, new = read(115), read(116)
        self.assertEqual(old.keys(), new.keys())
        self.assertEqual(len(new), 80)
        for k, row in new.items():
            wanted = old[k]
            if k[0] == "Objective-C":
                wanted = dict(wanted, exact_calls="3", all_checks="1",
                              unique="exact", duplicate_name="exact")
            self.assertEqual(row, wanted)
