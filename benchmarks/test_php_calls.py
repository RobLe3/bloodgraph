"""Preserve the compiler-checked PHP destinations, including the decoy."""
import csv
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE
from php_calls import EXPECTED


class PhpImportReview(unittest.TestCase):
    def test_namespace_matrix(self):
        path = Path(__file__).with_name("php-calls-v115.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("python-aliases-v114.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        cases = {(row["engine"], row["variant"]): row for row in rows}
        self.assertEqual(len(cases), len(rows))
        self.assertEqual(len(rows), 8)
        for engine in ("baseline", "bloodgraph", *PINS):
            for variant in ("duplicate", "distinct"):
                row = cases[engine, variant]
                wrong = engine in PINS and variant == "duplicate"
                missing = [["entry.php", caller, provider, name] for caller, provider, name in EXPECTED
                           if (engine == "baseline" and provider == "tariff.php")
                           or (wrong and caller == "ask_shared")]
                self.assertEqual(row["matched"], 3 - len(missing))
                self.assertCountEqual(row["missing"], missing)
                self.assertEqual(row["extra"], [["entry.php", "ask_shared", "other.php", "zone_rate"]]
                                 if wrong else [])

    def test_breadth_gains_are_confined_to_php(self):
        def read(v):
            with Path(__file__).with_name(f"breadth-v{v}.csv").open() as f:
                return {(r["language"], r["variant"]): r for r in csv.DictReader(f)}

        old, new = read(113), read(115)
        self.assertEqual(old.keys(), new.keys())
        self.assertEqual(len(new), 80)
        for k, row in new.items():
            wanted = old[k]
            if k[0] == "PHP":
                wanted = dict(wanted, exact_calls="3", all_checks="1",
                              unique="exact", duplicate_name="exact")
            self.assertEqual(row, wanted)
