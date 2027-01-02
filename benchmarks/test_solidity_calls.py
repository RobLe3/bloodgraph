"""Check the directed calls, compiler evidence and both panel layouts."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


ROOT = Path(__file__).parent


class SolidityReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        meta, *rows = map(json.loads, (ROOT / "solidity-calls-v136.jsonl").read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = ROOT / "dotnet-calls-v135.jsonl"
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        expected = []
        for variant in ("duplicate", "distinct"):
            expected.append(dict(engine="baseline", variant=variant, matched=1, missing=[
                ["Panel.sol", "farcase", "Paints.sol", "cobalt"],
                ["Panel.sol", "twincase", "Paints.sol", "violet"],
            ], extra=[]))
            for label in ("bloodgraph", *PINS):
                expected.append(dict(engine=label, variant=variant, matched=3, missing=[], extra=[]))
        self.assertCountEqual(rows, expected)

    def test_only_solidity_changes_in_both_layouts(self):
        def read(version):
            with (ROOT / f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(135)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Solidity", variant]
            self.assertEqual((row["unique"], row["duplicate_name"]), ("missing", "missing"))
            row.update(exact_calls="3", all_checks="1", unique="exact", duplicate_name="exact")
        self.assertEqual(read(136), expected)

    def test_solc_ids_map_to_exact_declarations(self):
        tree = ROOT.parent / "tests/fixtures/solidity"
        oracle = json.loads((ROOT / "solidity-oracle.json").read_text())
        self.assertEqual(oracle["compiler"],
                         "81475c98b6d2094a821fd9d7b6278556d8095ccc23e0b8a1029b1c08a89cd4b2")
        cart, rates = "shop/Cart.sol", "lib/Rates.sol"
        self.assertEqual([x["path"] for x in oracle["files"]], [cart, rates])
        for file in oracle["files"]:
            self.assertEqual(hashlib.sha256((tree / file["path"]).read_bytes()).hexdigest(),
                             file["sha256"])
        self.assertCountEqual(oracle["calls"], [
            [cart, "Cart::total", 10, rates, "Rates::extra", 10],
            [cart, "Cart::total", 10, rates, "Rates::fee", 8],
            [cart, "Cart::twice", 13, rates, "Rates::fee", 9],
            [cart, "Cart::twice", 13, rates, "Rates::fee", 9],
            [cart, "Cart::base", 16, rates, "Units::base", 5],
            [cart, "Cart::indirect", 19, cart, "IFees::fee", 6],
            [cart, "Cart::result", 23, cart, "IFees::fee", 6],
        ])

    def test_depth_only_adds_partial_tree_warnings(self):
        def read(name):
            with (ROOT / name).open() as f:
                return list(csv.DictReader(f))

        expected = read("depth-v116.csv")
        for row in expected:
            if row["language"] == "Solidity":
                self.assertEqual(row["bg_diagnostics"], "0")
                row["bg_diagnostics"] = "2"
        self.assertEqual(read("depth-v136.csv"), expected)
        files = {f"__tests__/fixtures/kernel-parity/broken-{kind}.sol": (nodes, edges)
                 for kind, nodes, edges in [("wide", "7", "6"), ("shapes", "31", "31")]}
        got = [(r["path"], r["reference"], r["bg_warning"], r["ref_warning"],
                r["nodes_shared"], r["outgoing_shared"])
               for r in read("diagnostics-v136.csv") if r["path"].endswith(".sol")]
        self.assertCountEqual(got, [(p, pin, "1", "0", *counts)
                                    for p, counts in files.items() for pin in PINS])
