"""Protect exact cross-file identities and report wrong destinations separately."""
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class PythonScopeReview(unittest.TestCase):
    def test_matched_matrix(self):
        path = Path(__file__).with_name("python-aliases-v114.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("header-calls-v113.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        self.assertEqual(meta["saved"], {"assigned": "use = ping", "assign_shadow": "ping = left.ping",
                                         "alias_shadow": "mod = pair.right"})
        self.assertCountEqual([row["engine"] for row in rows], ["baseline", "bloodgraph", *PINS])

        def pair(case, dest):
            return [f"pair/test_{case}.py", f"ask_{case}", f"pair/{dest}.py", "ping"]

        for row in rows:
            self.assertEqual(row["files"], 16)
            missed = row["engine"] != "bloodgraph"
            self.assertEqual(row["matched"], 9 if missed else 12)
            self.assertCountEqual(row["missing"], [
                pair("assigned", "right"), pair("assign_shadow", "left"),
                pair("alias_shadow", "right")] if missed else [])
            self.assertEqual(row["extra"], [pair("assign_shadow", "right")]
                             if row["engine"] in PINS else [])
