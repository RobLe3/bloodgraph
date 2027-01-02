"""Protect exact reference identities, including the corrected false positives."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cfml_space import fixtures
from competitive import PINS
from edit_guards import digest


class CfmlSpaceReview(unittest.TestCase):
    def test_complete_comparison_and_unchanged_sources(self):
        path = Path(__file__).with_name("cfml-space-v127.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual(meta["pins"], PINS)
        previous = path.with_name("zig-calls-v126.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        with TemporaryDirectory() as td:
            root = Path(td)
            inputs = {p: digest(root / p) for p, _, _ in fixtures(root)}
        self.assertEqual(len(inputs), 57)
        self.assertEqual(meta["sources"], inputs)
        self.assertEqual(Counter((r["engine"], r["path"]) for r in rows),
                         Counter((e, p) for e in ["baseline", "bloodgraph", *PINS] for p in inputs))
        for r in rows:
            if r["engine"] in PINS:
                continue
            self.assertTrue(r["methods"])
            self.assertEqual(r["missing"], [])
            form, token = r["path"].split("_", 1)
            mismatch = (r["engine"] == "baseline" and form in {"bare", "nested"}
                        and token in {"200a.cfc", "200b.cfc", "2060.cfc", "00a0.cfc", "feff.cfc"})
            name = "queryExecute" if form == "bare" else "QuErYeXeCuTe"
            self.assertEqual(r["extra"], [["readEntries", name, 3]] if mismatch else [], r)
        exact = Counter(r["engine"] for r in rows if r["methods"] and not r["missing"] and not r["extra"])
        self.assertEqual(exact, {"baseline": 47, "bloodgraph": 57, "release": 25, "development": 30})
