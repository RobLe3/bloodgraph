"""Preserve Fsharp call identities, compiler trace and the prior breadth panel."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class FsharpReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        path = Path(__file__).with_name("fsharp-calls-v132.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("haskell-calls-v131.jsonl")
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

    def test_only_fsharp_changes_in_both_layouts(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(131)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["F#", variant]
            self.assertEqual(row["definitions"], "0")
            row.update(definitions="8", exact_calls="3", all_checks="1", local="exact",
                       unique="exact", duplicate_name="exact", noncall="clear")
        self.assertEqual(read(132), expected)

    def test_direct_il_calls(self):
        root = Path(__file__).parent
        tree = root.parent / "tests/fixtures/fsharp"
        for name, sha in [
            ("Cart.fs", "30c8c5f2c03fa4ef1230976c9b525835945181e13341204a81938d27656462c0"),
            ("Fees.fs", "1e54b3f7bd031ebe397616b05ce1c4e82d633ce967f25a46befddfc07737987b"),
        ]:
            self.assertEqual(hashlib.sha256((tree / name).read_bytes()).hexdigest(), sha)
        calls = []
        for line in (root / "fsharp-trace.out").read_text().splitlines():
            if line.startswith("  "):
                calls.append((owner, line.strip()))
            else:
                owner = line.split(":")[0]
        self.assertCountEqual(calls, [
            ("Billing.Cart.baseRate", "Billing.Fees.fee"),
            ("Billing.Cart.local", "Billing.Cart.baseRate"),
            ("Billing.Cart.total", "Billing.Cart.baseRate"),
            ("Billing.Cart.total", "Billing.Fees.tax"),
            ("Billing.Cart.total", "Billing.Fees.combine"),
            ("Billing.Cart.twice", "Billing.Cart.baseRate"),
            ("Billing.Cart.twice", "Billing.Cart.baseRate"),
            ("Billing.Fees.fee", "Billing.Fees.offset"),
        ])
