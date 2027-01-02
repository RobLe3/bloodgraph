"""Protect invocation identities and multiplicities for the four Java compilations."""
from collections import Counter
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import digest
from java_records import FIXTURES, TAX, oracle


class JavaRecordCalls(unittest.TestCase):
    def test_java_comparisons(self):
        meta, *cases = map(json.loads, Path(__file__).with_name("java-records-v143.jsonl").read_text().splitlines())
        self.assertEqual(meta["pins"], PINS)
        self.assertEqual([r["case"] for r in cases], ["plain", "record", "unrelated", "Example"])
        for row in cases:
            self.assertEqual(row["sha256"], digest(FIXTURES / (row["case"] + ".java")))
            expected = Counter(map(tuple, row["expected"]))
            observed = {k: Counter(map(tuple, v)) for k, v in row["calls"].items()}
            self.assertEqual(observed["bloodgraph"], expected)
            self.assertFalse(observed["baseline"] - expected)
            if row["case"] != "Example":
                self.assertEqual(expected, Counter([("charge", 3, n, 2, "method") for n in ("percent", "adjusted")]))
                self.assertFalse(observed["baseline"])
                for key in PINS:
                    self.assertEqual(observed[key], expected)
                continue
            self.assertEqual(expected.total(), 6)
            self.assertEqual(observed["baseline"], Counter([("read", 5, "wrap", n, "method") for n in (3, 4)]))
            for key in PINS:
                self.assertEqual(expected - observed[key], Counter([
                    ("charge", 14, n, 10, "method") for n in ("percent", "levels")]))
                self.assertEqual(observed[key] - expected, Counter([("charge", 14, "percent", 11, "method")]))

    def test_incomplete_bytecode_is_not_a_pass(self):
        with self.assertRaises(ValueError):
            oracle("  int charge(shop.Rate);\n  1: invokevirtual #2 // Method shop/Rate.percent:()I\n  line 3: 0", TAX)
