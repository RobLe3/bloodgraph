"""Preserve Zig call identities, compiler trace and the prior breadth panel."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from zig_calls import oracle, SOURCE
from competitive import PINS
from edit_guards import ARCHIVE


class ZigReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        path = Path(__file__).with_name("zig-calls-v126.jsonl")
        meta, *rows = map(json.loads, path.read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = path.with_name("clojure-calls-v125.jsonl")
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

    def test_only_zig_changes_in_both_layouts(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(125)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Zig", variant]
            self.assertEqual(row["definitions"], "0")
            row.update(definitions="8", exact_calls="3", all_checks="1", local="exact",
                       unique="exact", duplicate_name="exact", noncall="clear")
        self.assertEqual(read(126), expected)

    def test_zig_ir_identity_and_multiplicity(self):
        path = Path(__file__).with_name("zig-calls-v126.jsonl")
        meta = json.loads(path.read_text().splitlines()[0])
        self.assertEqual(meta["sources"], [
            dict(path=p.relative_to(SOURCE).as_posix(), sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            for p in sorted(SOURCE.rglob("*.zig"))])
        # Minimal IR to check that a repeated destination survives and a
        # non-call doesn't count. This is not a substitute for compiler output.
        lines = []
        calls = {"basket": ["main.base", "billing.price.fee", "billing.price.combine"],
                 "twice": ["billing.price.fee"] * 2, "local": ["alt.price.fee"],
                 "inlineFee": ["billing.price.fee"], "viaApi": ["billing.price.fee"],
                 "billing.price.fee": ["billing.price.offset"], "saved": []}
        for name, targets in calls.items():
            lines.append(f"define i32 @{name}() {{")
            lines.extend(f"  %x = call i32 @{t}()" for t in targets)
            lines.extend(["  store ptr @billing.price.fee, ptr %x", "}"])
        self.assertEqual(sorted(oracle(lines).elements()), list(map(tuple, meta["compiler_sites"])))
        with self.assertRaises(ValueError):
            oracle(lines[:-3])
