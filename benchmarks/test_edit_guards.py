"""Protect exact and missing endpoints, not just totals."""
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE, targets


class GuardReview(unittest.TestCase):
    def test_explicit_imports_and_lints(self):
        path = Path(__file__).with_name("edit-guards-v111.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual(meta["archive"], ARCHIVE)
        self.assertEqual(meta["pins"], PINS)
        self.assertEqual(len(rows), 32)
        by_key = {(r["language"], r["variant"], r["engine"]): r for r in rows}
        for lang in ("Java", "Go", "Rust"):
            for variant in ["original", "edited"] + ([] if lang == "Rust" else ["mixed"]):
                pairs = targets(lang, variant)[1]
                for engine in ("baseline", "bloodgraph", *PINS):
                    record = by_key[lang, variant, engine]
                    missing = []
                    if engine == "baseline" and variant != "original":
                        missing = pairs
                    elif engine == "bloodgraph" and variant == "mixed":
                        missing = pairs[2:]
                    self.assertEqual(record["extra"], [])
                    self.assertEqual(record["matched"], len(pairs) - len(missing))
                    self.assertEqual(record["missing"], sorted(map(list, missing)))

    def test_imported_targets_match_both_pins_without_extras(self):
        path = Path(__file__).with_name("edit-guards-v112.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        prior = path.with_name("edit-guards-v111.jsonl")
        old, *previous = map(json.loads, prior.read_text().splitlines())
        self.assertEqual(meta["workers"]["baseline"], old["workers"]["bloodgraph"])
        self.assertEqual(len(rows), len(previous))
        for i, (row, before) in enumerate(zip(rows, previous, strict=True)):
            for field in ("language", "variant", "engine"):
                self.assertEqual(row[field], before[field])
            if row["engine"] != "baseline":
                self.assertEqual(row["extra"], [])
                self.assertEqual(row["missing"], [])
                self.assertEqual(row["matched"], len(targets(row["language"], row["variant"])[1]))
            else:
                self.assertEqual(dict(row, engine="bloodgraph"),
                                 previous[i+1])

    def test_competing_and_distinct_layouts_preserve_controls(self):
        import csv

        def results(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        old, new = results(108), results(112)
        self.assertEqual(old.keys(), new.keys())
        self.assertEqual(len(new), 80)
        for layout in ("duplicate", "distinct"):
            group = [k for k in new if k[1] == layout]
            self.assertEqual(len(group), 40)
            self.assertEqual([k[0] for k in group if old[k] != new[k]], ["Rust"])
            self.assertEqual(new["Rust", layout]["all_checks"], "1")
            self.assertEqual(sum(new[k]["definitions"] == "8" for k in group), 29)
            self.assertEqual(sum(int(new[k]["exact_calls"]) for k in group), 57)
            self.assertEqual(sum(int(new[k]["all_checks"]) for k in group), 14)
