"""Preserve Elixir call identities, compiler trace and the prior breadth panel."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class ElixirReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        path = Path(__file__).with_name("elixir-calls-v129.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("fortran-calls-v128.jsonl")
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

    def test_only_elixir_changes_in_both_layouts(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(128)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Elixir", variant]
            self.assertEqual(row["definitions"], "0")
            row.update(definitions="8", exact_calls="3", all_checks="1", local="exact",
                       unique="exact", duplicate_name="exact", noncall="clear")
        self.assertEqual(read(129), expected)

    def test_compiler_calls_not_captures(self):
        root = Path(__file__).parent
        tree = root.parent / "tests/fixtures/elixir"
        for path, digest in [
            (tree / "rates.ex", "85fa079cb5d9979fa2fec535f70f5f2d0eb994661fa6792ec79adf0dbc9f0c0f"),
            (tree / "cart.ex", "35e9a8a50400eb354bde3859724a9cd407143f82184b89c3eefc45771072785c"),
            (root / "elixir_trace.exs", "8d6241f0e890b12a578a148bf17accda44b948a884bc6c6d5ca289a083a28cbb"),
        ]:
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        lines = (root / "elixir-trace.out").read_text().splitlines()
        # The compiler reports a remote reference for the capture, but
        # there is no corresponding BEAM call instruction.
        self.assertIn("{11, :remote_function, Billing.Cart, :fun, Billing.Rates, :fee, 1}", lines)
        calls = [line for line in lines if "{:call" in line
                 and ":module_info," not in line and ":__info__," not in line]
        self.assertEqual(len(calls), 9)
        self.assertEqual(sum(":net, 1, {:call" in x for x in calls), 3)
        self.assertEqual(sum(":pair, 1, {:call" in x for x in calls), 2)
        self.assertFalse(any(":fun," in x or ":invoke," in x for x in calls))
