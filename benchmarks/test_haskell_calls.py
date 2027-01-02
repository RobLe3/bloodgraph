"""Preserve Haskell call identities, compiler trace and the prior breadth panel."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class HaskellReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        path = Path(__file__).with_name("haskell-calls-v131.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("julia-calls-v130.jsonl")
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

    def test_only_haskell_changes_in_both_layouts(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(130)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Haskell", variant]
            self.assertEqual(row["definitions"], "0")
            row.update(definitions="8", exact_calls="3", all_checks="1", local="exact",
                       unique="exact", duplicate_name="exact", noncall="clear")
        self.assertEqual(read(131), expected)

    def test_renamed_variables_and_shadowing(self):
        root = Path(__file__).parent
        tree = root.parent / "tests/fixtures/haskell"
        for name, sha in [
            ("Cart.hs", "894dffed6868917ff5bfbcfe11f7898ca96ea4f7e43a4982fa46ddd8079e6fe9"),
            ("Billing/Rates.hs", "2448dad33a7c695829f2d66b86bc7ddc2b407be7a037f145e3be41407d0c9e01"),
        ]:
            self.assertEqual(hashlib.sha256((tree / name).read_bytes()).hexdigest(), sha)
        names = json.loads((root / "haskell-names-v131.json").read_text())
        self.assertEqual({k: v for k, v in names.items()
                          if v.startswith(("Billing.Rates.", "Cart."))}, {
            "Billing/Rates.hs:4:9-14": "Billing.Rates.offset",
            "Cart.hs:5:10-12": "Billing.Rates.fee",
            "Cart.hs:6:11-23": "Billing.Rates.combine",
            "Cart.hs:6:26-29": "Cart.base",
            "Cart.hs:6:35-43": "Billing.Rates.tax",
            "Cart.hs:7:11-14": "Cart.base",
            "Cart.hs:7:20-23": "Cart.base",
            "Cart.hs:8:13-25": "Billing.Rates.combine",  # partial, not saturated
            "Cart.hs:13:26-28": "Billing.Rates.fee",
        })
        for span in ["9:18-20", "10:12-14", "11:33-35", "14:28-30"]:
            self.assertEqual(names["Cart.hs:" + span], "fee")
