"""Protect directed .NET call multisets and the rest of the review panel."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE

ROOT = Path(__file__).parent


class DotnetReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        rows = list(map(json.loads, (ROOT / "dotnet-calls-v135.jsonl").read_text().splitlines()))
        previous = json.loads((ROOT / "pascal-mode-calls-v134.jsonl").read_text().splitlines()[0])
        self.assertEqual(len(rows), 18)
        for start, language, missing in [
            (0, "cs", [["Counter.cs", "mintFresh", "Quarry.cs", "freshStone"],
                       ["Counter.cs", "mintNamed", "Quarry.cs", "commonStone"]]),
            (9, "vb", [["Panel.vb", "farcase", "Paints.vb", "cobalt"],
                       ["Panel.vb", "twincase", "Paints.vb", "violet"]]),
        ]:
            meta = rows[start]
            self.assertEqual((meta["archive"], meta["pins"], meta["language"]), (ARCHIVE, PINS, language))
            self.assertEqual(meta["workers"]["baseline"], previous["workers"]["bloodgraph"])
            self.assertEqual(meta["workers"], rows[0]["workers"])
            expected = []
            for variant in ("duplicate", "distinct"):
                expected.append(dict(engine="baseline", variant=variant, matched=1, missing=missing, extra=[]))
                for label in ("bloodgraph", *PINS):
                    expected.append(dict(engine=label, variant=variant, matched=3, missing=[], extra=[]))
            self.assertCountEqual(rows[start+1:start+9], expected)

    def test_only_dotnet_changes_in_both_layouts(self):
        def read(version):
            with (ROOT / f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(134)
        self.assertEqual(len(expected), 80)
        for language in ("C#", "Visual Basic .NET"):
            for variant in ("duplicate", "distinct"):
                row = expected[language, variant]
                self.assertEqual((row["unique"], row["duplicate_name"]), ("missing", "missing"))
                row.update(exact_calls="3", all_checks="1", unique="exact", duplicate_name="exact")
        self.assertEqual(read(135), expected)

    def test_roslyn_static_and_receiver_evidence(self):
        tree = ROOT.parent / "tests/fixtures/dotnet"
        for name, sha in [
            ("Cart.cs", "54862ab47fe7a563f45fd14f9ce8a969ccaf38bb60eb3d851cd21b3c5e6b8054"),
            ("Cart.vb", "ef6cc9fdaf776f172590e020896a78661b62e7c3eb8c3ca0ef495ccc1e257868"),
            ("Hidden.cs", "9f582efb27de090bdd50858fbcddd63483f3294fc654426087e2f442f329f9ba"),
            ("Hidden.vb", "67401bdaad2a4b11bf75afaed3eacfdf8e2dc0823d7a14d797eeb49c4caacc0c"),
            ("Rates.cs", "aad94f7df6f23931ad320cfd9778af16b56a3f5303ec6875b48f763e85edcc76"),
            ("Rates.vb", "a1f69a29f854d347bb85296e3d80d0eaf04d4f6170feeff13892602189e0c91e"),
        ]:
            self.assertEqual(hashlib.sha256((tree / name).read_bytes()).hexdigest(), sha)
        calls = {}
        for line in (ROOT / "dotnet-il.out").read_text().splitlines():
            if line.startswith("=== "):
                key = line[4:]
                calls[key] = []
            elif line.startswith("  "):
                calls[key].append((owner, line.strip()))
            else:
                owner = line.split(":")[0]
        self.assertEqual(set(calls), {"Cart.cs", "Cart.vb", "Hidden.cs", "Hidden.vb"})
        for ext in ("cs", "vb"):
            self.assertEqual(calls["Cart." + ext], [
                ("Billing.Cart.Total", "Billing.Rates.Tax"),
                ("Billing.Cart.Total", "Billing.Rates.Fee"),
                ("Billing.Cart.Twice", "Billing.Rates.Fee"),
                ("Billing.Cart.Twice", "Billing.Rates.Fee"),
                ("Billing.Cart.Shadow", "Billing.IPrice.Fee"),
            ])
        self.assertEqual(calls["Hidden.cs"], [
            ("Billing.Hidden.Escape", "Billing.IPrice.Fee"),
            ("Billing.Hidden.Local", "Billing.Provider.Fee"),
            ("Billing.Hidden.Loop", "Billing.IPrice.Fee"),
            ("Billing.Hidden.Shadow", "Billing.IPrice.Fee"),
        ])
        self.assertEqual(calls["Hidden.vb"], [
            ("Billing.Hidden.Escape", "Billing.IPrice.Fee"),
            ("Billing.Hidden.Local", "Billing.IPrice.Fee"),
        ])
