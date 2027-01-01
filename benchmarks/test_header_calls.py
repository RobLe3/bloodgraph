"""Protect visible prototypes and keep competing static definitions out."""
import csv
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class HeaderReview(unittest.TestCase):
    def test_matched_matrix(self):
        path = Path(__file__).with_name("header-calls-v113.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("edit-guards-v112.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        self.assertEqual(len(rows), 48)
        cases = {(r["language"], r["namespace"], r["style"], r["engine"]): r for r in rows}
        for lang, ns in [("C", False), ("C++", False), ("C++", True)]:
            for style in ["inline_plain", "inline_extern", "header_plain", "header_extern"]:
                for engine in ("baseline", "bloodgraph", *PINS):
                    r = cases[lang, ns, style, engine]
                    missed = engine == "baseline" and (ns or style.startswith("header"))
                    self.assertEqual(r["extra"], [])
                    self.assertEqual(r["matched"], 0 if missed else 2)
                    self.assertEqual(len(r["missing"]), 2 if missed else 0)

    def test_breadth_gains_are_confined_to_c_and_cpp(self):
        def read(v):
            with Path(__file__).with_name(f"breadth-v{v}.csv").open() as f:
                return {(r["language"], r["variant"]): r for r in csv.DictReader(f)}

        old, new = read(112), read(113)
        self.assertEqual(old.keys(), new.keys())
        self.assertEqual(len(new), 80)
        for k, row in new.items():
            wanted = old[k]
            if k[0] in ("C", "C++"):
                wanted = dict(wanted, exact_calls="3", all_checks="1",
                              unique="exact", duplicate_name="exact")
            self.assertEqual(row, wanted)
