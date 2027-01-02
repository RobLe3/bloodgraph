"""Protect invocation identities and multiplicities across Java compilations."""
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

    def test_generic_parameters_and_retained_sibling_cases(self):
        root = Path(__file__).parent
        old, *before = map(json.loads, (root / "java-records-v143.jsonl").read_text().splitlines())
        new, *after = map(json.loads, (root / "java-parameters-v144.jsonl").read_text().splitlines())
        self.assertEqual(new["pins"], PINS)
        self.assertEqual(new["workers"]["baseline"], old["workers"]["bloodgraph"])
        for previous, current in zip(before, after[:-1], strict=True):
            for field in ("case", "sha256", "expected"):
                self.assertEqual(current[field], previous[field])
            for engine in ("baseline", "bloodgraph"):
                self.assertEqual(current["calls"][engine], previous["expected"])
            for pin in PINS:
                self.assertEqual(current["calls"][pin], previous["calls"][pin])
        row = after[-1]
        self.assertEqual(row["sha256"], digest(root / "fixtures/java144/Client.java"))
        self.assertEqual(row["expected"], [["any", 5, "second", 2, "method"],
                                           ["label", 4, "first", 2, "method"],
                                           ["label", 4, "left", 2, "method"]])
        self.assertEqual(row["calls"]["baseline"], [])
        for engine in ("bloodgraph", *PINS):
            self.assertEqual(row["calls"][engine], row["expected"])

    def test_incomplete_bytecode_is_not_a_pass(self):
        with self.assertRaises(ValueError):
            oracle("  int charge(shop.Rate);\n  1: invokevirtual #2 // Method shop/Rate.percent:()I\n  line 3: 0", TAX)

    def test_local_and_nested_owners(self):
        root = Path(__file__).parent
        old, *before = map(json.loads, (root / "java-parameters-v144.jsonl").read_text().splitlines())
        new, *after = map(json.loads, (root / "java-locals-v145.jsonl").read_text().splitlines())
        self.assertEqual(new["pins"], PINS)
        self.assertEqual(new["workers"]["baseline"], old["workers"]["bloodgraph"])
        for previous, current in zip(before, after[:-3], strict=True):
            for field in ("case", "sha256", "expected"):
                self.assertEqual(current[field], previous[field])
            for engine in ("baseline", "bloodgraph"):
                self.assertEqual(current["calls"][engine], previous["expected"])
            for pin in PINS:
                self.assertEqual(current["calls"][pin], previous["calls"][pin])
        for row, (name, count, hits) in zip(after[-3:], [("Locals", 5, 1), ("Nested", 6, 5), ("Choice", 1, 0)], strict=True):
            self.assertEqual(row["sha256"], digest(root / f"fixtures/java145/{name}.java"))
            self.assertEqual(row["calls"]["baseline"], [])
            self.assertEqual(len(row["expected"]), count)
            self.assertEqual(row["calls"]["bloodgraph"], row["expected"])
            for pin in PINS:
                observed = Counter(map(tuple, row["calls"][pin]))
                expected = Counter(map(tuple, row["expected"]))
                self.assertEqual((observed & expected).total(), hits)
                self.assertEqual((observed - expected).total(), count - hits)
        self.assertEqual(after[-3]["expected"].count(["render", 7, "twice", 5, "method"]), 2)

    def test_static_field_receivers_and_abstract_contract(self):
        root = Path(__file__).parent
        old, *before = map(json.loads, (root / "java-locals-v145.jsonl").read_text().splitlines())
        new, *after = map(json.loads, (root / "java-fields-v146.jsonl").read_text().splitlines())
        self.assertEqual(new["pins"], PINS)
        self.assertEqual(new["workers"]["baseline"], old["workers"]["bloodgraph"])
        for previous, current in zip(before, after[:-1], strict=True):
            for field in ("case", "sha256", "expected"):
                self.assertEqual(current[field], previous[field])
            for engine in ("baseline", "bloodgraph"):
                self.assertEqual(current["calls"][engine], previous["expected"])
        row = after[-1]
        self.assertEqual(row["case"], "Constants")
        self.assertEqual(row["sha256"], digest(root / "fixtures/java146/Constants.java"))
        expected = [["value", 9, "n", 4, "method"]] + [["value", 9, "size", 6, "method"]] * 2
        self.assertEqual(row["expected"], expected)
        self.assertEqual(row["calls"]["baseline"], [])
        self.assertEqual(row["calls"]["bloodgraph"], expected)
        for pin in PINS:
            self.assertEqual(row["calls"][pin], [["size", 3, "size", 6, "method"]] + expected)

    def test_bytecode_offsets_and_class_boundaries(self):
        listing = """  int query(shop.Item);
      11: invokevirtual #2 // Method shop/Item.get:()I
        line 7: 0
        line 8: 10
}
class shop.Next {
  shop.Next();
        line 14: 0
}"""
        self.assertEqual(oracle(listing, {"shop/Item.get:()I": ("query", 8, 3)}),
                         [("query", 8, "get", 3, "method")])
        with self.assertRaises(ValueError):
            oracle(listing, {"shop/Item.get:()I": ("query", 7, 3)})
