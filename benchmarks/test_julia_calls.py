"""Preserve Julia call identities, compiler trace and the prior breadth panel."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class JuliaReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        path = Path(__file__).with_name("julia-calls-v130.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("elixir-calls-v129.jsonl")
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

    def test_only_julia_changes_in_both_layouts(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(129)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Julia", variant]
            self.assertEqual(row["definitions"], "0")
            row.update(definitions="8", exact_calls="3", all_checks="1", local="exact",
                       unique="exact", duplicate_name="exact", noncall="clear")
        self.assertEqual(read(130), expected)

    def test_typed_ir_and_conflicting_exports(self):
        root = Path(__file__).parent
        tree = root.parent / "tests/fixtures/julia"
        for line in (root / "julia-trace.sha256").read_text().splitlines():
            digest, file = line.split()
            path = root / "julia_trace.jl" if file == "trace.jl" else tree / file
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        ir = (root / "julia-trace.out").read_text()
        self.assertEqual(ir.count("Main.Cart.base(x)"), 3)
        self.assertEqual(ir.count("Core.Const(Main.Cart.Rates.fee)"), 2)
        for token in ("Main.Cart.levy(%1)", "Main.Cart.fee(x)", "Main.Cart.Rates.offset(x)",
                      "Base.getproperty(Rates, :fee)::Core.Const(identity)", "(27, 20, 2, 2, 2)",
                      "ambiguous cost: UndefVarError"):
            self.assertIn(token, ir)
