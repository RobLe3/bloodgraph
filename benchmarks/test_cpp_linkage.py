"""Protect alias locations, not just symbol counts."""
import json
from pathlib import Path
import unittest

from competitive import PINS
from cpp_linkage import SOURCE, aliases
from edit_guards import digest


class Linkage(unittest.TestCase):
    def test_paired_results(self):
        path = Path(__file__).with_name("cpp-linkage-v140.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual(meta["pins"], PINS)
        self.assertEqual(meta["source"], digest(SOURCE))
        self.assertEqual(len(meta["aliases"]), 7)
        self.assertCountEqual([row["engine"] for row in rows], ["baseline", "bloodgraph", *PINS])
        for row in rows:
            self.assertEqual(row["calls"], [["forward", 17, "aliases.cpp", "serve", 16]])
            declarations = row["declarations"]
            found = [[line, name] for line, name, kind in declarations if kind == "type_alias"]
            if row["engine"] == "bloodgraph":
                self.assertEqual(found, meta["aliases"])
                self.assertEqual([n for _, n, k in declarations if k == "variable"],
                                 ["usingIdentifier", "typedefName"])
            else:
                self.assertEqual(found, [[3, "Normal"], [5, "InBlock"], [6, "Wrapped"]])
                self.assertIn([2, "Counter", "variable"], declarations)
                self.assertIn([8, "Count", "variable"], declarations)
            self.assertFalse({"Hidden", "NotAnAlias", "Imaginary"} & {n for _, n, _ in declarations})

    def test_compiler_location_must_match_source(self):
        with self.assertRaisesRegex(ValueError, "unmatched source"):
            aliases({"kind": "TypedefDecl", "name": "X", "loc": {"offset": 1}}, b"X")

    def test_incomplete_dump_rejected(self):
        with self.assertRaisesRegex(ValueError, "count"):
            aliases({}, b"")
