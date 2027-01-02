"""Preserve receiver, role, source position and repeated call evidence."""
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE

ROOT = Path(__file__).parent
PRICES = "Sources/Core/Prices.swift"


class SwiftStatic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        meta, *rows = map(json.loads, (ROOT / "swift-static-v138.jsonl").read_text().splitlines())
        cls.meta = meta
        cls.rows = {r["case"]: r for r in rows}

    def test_pins_and_fixed_inputs(self):
        self.assertEqual((self.meta["archive"], self.meta["pins"]), (ARCHIVE, PINS))
        prev = json.loads((ROOT / "r-calls-v137.jsonl").read_text().splitlines()[0])
        self.assertEqual(self.meta["workers"]["baseline"], prev["workers"]["bloodgraph"])
        self.assertEqual(len(self.rows), 6)
        for key, folder in (("roles", "swift-static"), ("dual", "swift-dual")):
            root = ROOT.parent / "tests/fixtures" / folder
            self.assertEqual(self.rows[key]["files"], {
                p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in root.rglob("*.swift")})

    def test_static_instance_and_value_sites(self):
        row = self.rows["roles"]
        static = [["run", 1], ["twice", 4], ["twice", 4], ["conditional", 8],
                  ["guarded", 11], ["loop", 16]]
        instance = [["local", 3], ["conditional", 7], ["guarded", 12], ["loop", 15], ["mixed", 19]]
        sites = [[name, line, PRICES, "sum", 2] for name, line in static]
        sites += [[name, line, PRICES, "sum", 5] for name, line in instance]
        sites += [["ship", 5, PRICES, "fee", 8], ["mixed", 20, PRICES, "fee", 8]]
        self.assertCountEqual(row["expected"], sites)
        self.assertEqual(row["reads"], [["read", 2, PRICES, "sum", 2]])
        self.assertEqual(row["engines"]["bloodgraph"], dict(matched=13, missing=[], extra=[]))
        self.assertEqual(row["engines"]["baseline"]["matched"], 4)
        for pin in PINS:
            self.assertEqual(row["engines"][pin]["matched"], 7)
            self.assertCountEqual(row["engines"][pin]["extra"],
                                  [[name, line, PRICES, "sum", 2] for name, line in instance[1:4]])

    def test_one_type_with_both_roles(self):
        row = self.rows["dual"]
        self.assertCountEqual(row["expected"], [
            ["byType", 1, PRICES, "sum", 2], ["byValue", 2, PRICES, "sum", 3],
            ["both", 3, PRICES, "sum", 2], ["both", 3, PRICES, "sum", 3]])
        self.assertEqual(row["engines"]["bloodgraph"], dict(matched=4, missing=[], extra=[]))
        self.assertEqual(row["engines"]["baseline"]["matched"], 0)
        for pin in PINS:
            self.assertEqual(row["engines"][pin]["matched"], 2)
            self.assertEqual(row["engines"][pin]["extra"], [["byValue", 2, PRICES, "sum", 2]])

    def test_package_results_do_not_replace_source_only_scores(self):
        for layout in ("duplicate", "distinct"):
            bare, pkg = (self.rows[f"{case}-{layout}"] for case in ("bare", "package"))
            self.assertEqual({Path(p).name: h for p, h in pkg["files"].items()
                              if p != "Package.swift"}, bare["files"])
            for project, prefix in ((bare, ""), (pkg, "Sources/Core/")):
                missing = [["mintFresh", 3, prefix + "Quarry.swift", "freshStone", 2],
                           ["mintNamed", 4, prefix + "Quarry.swift", "commonStone", 3]]
                self.assertCountEqual(project["expected"], missing + [
                    ["mintHere", 2, prefix + "Counter.swift", "localStone", 1]])
                for label in ("baseline", "bloodgraph", *PINS):
                    gap = label == "baseline" or (label == "bloodgraph" and project is bare)
                    self.assertEqual(project["engines"][label],
                                     dict(matched=1 if gap else 3, missing=missing if gap else [], extra=[]))
