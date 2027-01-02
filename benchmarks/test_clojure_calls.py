"""Preserve Clojure call identities, compiler trace and the prior breadth panel."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class ClojureReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        path = Path(__file__).with_name("clojure-calls-v125.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("perl-calls-v124.jsonl")
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        expected = []
        for variant in ("duplicate", "distinct"):
            expected.append(dict(engine="bloodgraph", variant=variant, matched=3,
                                 missing=[], extra=[]))
            for label in ("baseline", *PINS):
                expected.append(dict(engine=label, variant=variant, indexed=0,
                                     status="undiscovered"))
        self.assertCountEqual(rows, expected)

    def test_only_clojure_changes_in_both_layouts(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(124)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Clojure", variant]
            self.assertEqual(row["definitions"], "0")
            row.update(definitions="8", exact_calls="3", all_checks="1", local="exact",
                       unique="exact", duplicate_name="exact", noncall="clear")
        self.assertEqual(read(125), expected)

    def test_trace_and_trusted_inputs(self):
        root = Path(__file__).parent
        lines = (root / "clojure-trace.sha256").read_text().splitlines()
        self.assertEqual(len(lines), 6)
        for row in lines[3:]:
            digest, name = row.split()
            base = root.parent / "tests/fixtures/clojure" if name.startswith("src/") else root
            self.assertEqual(hashlib.sha256((base / name).read_bytes()).hexdigest(), digest)
        self.assertEqual((root / "clojure-trace.out").read_text().splitlines(), [
            "8 [:subtotal :charge :tax]", "6 [:charge :tax]", "18 [:floor :floor]",
            "6 [:subtotal]", "(subtotal) []"])
