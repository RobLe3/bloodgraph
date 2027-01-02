"""Cross-check Clang source positions and previously verified C++ calls."""
import json
from pathlib import Path
import unittest

from competitive import PINS
from cpp_variables import SOURCE, variables
from edit_guards import digest


def read(name):
    meta, *rows = map(json.loads, Path(__file__).with_name(name).read_text().splitlines())
    return meta, {row["engine"]: row for row in rows}


class Variables(unittest.TestCase):
    def test_file_scope_variables_keep_their_declared_names(self):
        meta, rows = read("cpp-variables-v141.jsonl")
        self.assertEqual(meta["pins"], PINS)
        self.assertEqual(meta["source"], digest(SOURCE))
        self.assertEqual(len(meta["variables"]), 8)
        self.assertCountEqual(rows, ["baseline", "bloodgraph", *PINS])
        for key, row in rows.items():
            expected = [[10, "compute", "function"], [11, "run", "function"]]
            if key == "bloodgraph":
                expected.extend([line, name, "variable"] for line, name in meta["variables"])
            self.assertCountEqual(row["declarations"], expected)
            self.assertEqual(row["calls"], [["run", 11, "forms.cpp", "compute", 10]])

    def test_original_alias_control_only_adds_pointer(self):
        prev, old = read("cpp-linkage-v140.jsonl")
        meta, new = read("cpp-linkage-v141.jsonl")
        for field in ("pins", "source", "aliases"):
            self.assertEqual(prev[field], meta[field])
        self.assertEqual(prev["workers"]["bloodgraph"], meta["workers"]["baseline"])
        for key in PINS:
            self.assertEqual(old[key], new[key])
        self.assertEqual(new["baseline"]["declarations"], old["bloodgraph"]["declarations"])
        self.assertCountEqual(new["bloodgraph"]["declarations"],
                              new["baseline"]["declarations"] + [[11, "text", "variable"]])
        self.assertEqual(new["bloodgraph"]["calls"], old["bloodgraph"]["calls"])

    def test_nested_or_incomplete_declarations_do_not_qualify(self):
        with self.assertRaisesRegex(ValueError, "count"):
            variables({"inner": [{"kind": "FunctionDecl", "inner": [{"kind": "VarDecl"}]}]}, b"")
