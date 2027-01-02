"""Check the directed calls, compiler evidence and both panel layouts."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


ROOT = Path(__file__).parent


class ErlangReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        meta, *rows = map(json.loads, (ROOT / "erlang-calls-v133.jsonl").read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = ROOT / "fsharp-calls-v132.jsonl"
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        expected = []
        for variant in ("duplicate", "distinct"):
            expected.append(dict(engine="baseline", variant=variant, matched=1, missing=[
                ["panel.erl", "farcase", "paints.erl", "cobalt"],
                ["panel.erl", "twincase", "paints.erl", "violet"],
            ], extra=[]))
            for label in ("bloodgraph", *PINS):
                expected.append(dict(engine=label, variant=variant, matched=3, missing=[], extra=[]))
        self.assertCountEqual(rows, expected)

    def test_only_erlang_changes_in_both_layouts(self):
        def read(version):
            with (ROOT / f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(132)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Erlang", variant]
            self.assertEqual((row["unique"], row["duplicate_name"]), ("missing", "missing"))
            row.update(exact_calls="3", all_checks="1", unique="exact", duplicate_name="exact")
        self.assertEqual(read(133), expected)

    def test_beam_calls(self):
        tree = ROOT.parent / "tests/fixtures/erlang"
        for name, sha in [
            ("cart.erl", "0e1b9dcf929cbb75fc5e819e66452610b37666df6ecd4e313a8e864dcc59727f"),
            ("rates.erl", "46156e4484de071b66c90aa4e9aff7299ab83cc561e0929cf8d4aafb36c5341d"),
        ]:
            self.assertEqual(hashlib.sha256((tree / name).read_bytes()).hexdigest(), sha)
        self.assertCountEqual((ROOT / "erlang-trace.out").read_text().splitlines(), [
            "price/1 {call_ext,1,{extfunc,rates,tax,1}}",
            "price/1 {call,0,{cart,fee,0}}",
            "price/1 {call_ext_last,2,{extfunc,rates,fee,2},1}",
            "twice/1 {call_ext,1,{extfunc,rates,fee,1}}",
            "twice/1 {call_ext,1,{extfunc,rates,fee,1}}",
        ])
