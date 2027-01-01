"""Protect measured endpoint identities, multiplicity and comparison scope."""
import json
from pathlib import Path
import unittest

from competitive import PINS
from python_rebindings import ARCHIVE, KIT


class PythonRebindings(unittest.TestCase):
    def test_comparison(self):
        path = Path(__file__).with_name("python-rebindings-v120.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["kit"], meta["pins"]), (ARCHIVE, KIT, PINS))
        previous = path.with_name("bash-calls-v119.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        for state, a, b in [("initial", "blue", "gold"), ("swapped", "gold", "blue")]:
            group = [r for r in rows if r["state"] == state]
            self.assertCountEqual([r["engine"] for r in group], ["baseline", "bloodgraph", *PINS])

            def pair(case, name):
                return ["duo/entry.py", "ask_" + case, f"duo/{name}.py", "ping", 1]

            fixed = [pair("function_rebind", b), pair("module_rebind", b),
                     pair("saved_function", a), pair("saved_module", a), pair("global_alias", b)]
            for row in group:
                label = row["engine"]
                self.assertEqual(row["files"], 4)
                self.assertEqual(row["matched"] + len(row["missing"]), 12)
                if label in PINS:
                    self.assertCountEqual(row["missing"], fixed + [
                        pair("copy", a), pair("via_module", a), pair("module_copy", a),
                        pair("shadow_function", b), pair("shadow_module", b)])
                    self.assertCountEqual(row["extra"], [
                        pair("shadow_function", a),
                        ["duo/entry.py", "ask_global_alias", "duo/entry.py", "alias", 4]])
                else:
                    self.assertCountEqual(row["missing"], fixed if label == "baseline" else [])
                    self.assertFalse(row["extra"])
        self.assertEqual(len(rows), 8)
