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
