"""Preserve Perl call identities, compiler trace and the prior breadth panel."""
import csv
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class PerlReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        path = Path(__file__).with_name("perl-calls-v124.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        self.assertEqual(meta["perl"], "v5.34.1")
        self.assertEqual(meta["fixture_trace"], [
            "Cart::total", "Cart::cents", "Market::Cost::net", "Market::Cost::cents",
            "Cart::pair", "Market::Cost::cents", "Market::Cost::cents",
            "Refund::fee", "Refund::cents", "Cart::label", "Cart::saved"])
        previous = path.with_name("jvm-scope-v123.jsonl")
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

    def test_only_perl_changes_in_both_layouts(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(122)  # 123 was byte-identical.
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Perl", variant]
            self.assertEqual(row["definitions"], "0")
            row.update(definitions="8", exact_calls="3", all_checks="1", local="exact",
                       unique="exact", duplicate_name="exact", noncall="clear")
        self.assertEqual(read(124), expected)
