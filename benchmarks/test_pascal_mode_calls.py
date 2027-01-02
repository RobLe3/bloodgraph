"""Check the directed calls, compiler evidence and both panel layouts."""
import csv
import hashlib
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


ROOT = Path(__file__).parent


class PascalModeReview(unittest.TestCase):
    def test_scoped_calls_and_pins(self):
        meta, *rows = map(json.loads, (ROOT / "pascal-mode-calls-v134.jsonl").read_text().splitlines())
        self.assertEqual((meta["archive"], meta["pins"]), (ARCHIVE, PINS))
        previous = ROOT / "erlang-calls-v133.jsonl"
        self.assertEqual(meta["workers"]["baseline"],
                         json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"])
        expected = []
        for variant in ("duplicate", "distinct"):
            missing = [
                ["panel.pas", "farcase", "paints.pas", "cobalt"],
                ["panel.pas", "twincase", "paints.pas", "violet"],
            ]
            for label in ("baseline", *PINS):
                expected.append(dict(engine=label, variant=variant, matched=1, missing=missing, extra=[]))
            expected.append(dict(engine="bloodgraph", variant=variant, matched=3, missing=[], extra=[]))
        self.assertCountEqual(rows, expected)

    def test_only_pascal_changes_in_both_layouts(self):
        def read(version):
            with (ROOT / f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(133)
        self.assertEqual(len(expected), 80)
        for variant in ("duplicate", "distinct"):
            row = expected["Pascal", variant]
            self.assertEqual((row["unique"], row["duplicate_name"]), ("missing", "missing"))
            row.update(exact_calls="3", all_checks="1", unique="exact", duplicate_name="exact")
        self.assertEqual(read(134), expected)

    def test_free_pascal_branches(self):
        tree = ROOT.parent / "tests/fixtures/pascal"
        for name, sha in [
            ("orders.pas", "a10fb147c24b57a9b8e0a80e6cb6ad38118c617213e15f029a80ae6173931c9f"),
            ("rates.pas", "9ac3338807524e7e06083951e4767082cb3d74176b9c295eefb8c05ada4dc832"),
        ]:
            self.assertEqual(hashlib.sha256((tree / "mode" / name).read_bytes()).hexdigest(), sha)
        inherited = (tree / "dispatch/sample.lpr").read_text().replace(
            "inherited Step;", "inherited Step();").replace("inherited Size;", "inherited Size();")
        self.assertEqual(hashlib.sha256(inherited.encode()).hexdigest(),
                         "0da5cc2c4cf3fc3a29d55ca98807f4f591babdcf4a1ca66d65fa93b2056f5de7")

        def branches(name):
            result = []
            for line in (ROOT / f"pascal-{name}-trace.out").read_text().splitlines():
                if line.endswith(":"):
                    owner = line[:-1].split("$_")[-1]
                else:
                    op, target = line.split()
                    self.assertEqual(op, "bl")
                    result.append((owner, target.split("$_")[-1]))
            return result

        self.assertEqual(branches("mode"), [
            ("TOTAL$$LONGINT", "FEE$$LONGINT"), ("TOTAL$$LONGINT", "TAX$LONGINT$$LONGINT"),
            ("PAIR$$LONGINT", "FEE$$LONGINT"), ("PAIR$$LONGINT", "FEE$$LONGINT"),
        ])
        self.assertEqual(branches("inherited"), [
            ("STEP", "STEP"), ("STEP$LONGINT", "STEP$LONGINT"), ("STEP$LONGINT", "STEP$LONGINT"),
            ("STEP$LONGINT", "STEP"), ("STEP$LONGINT", "STEP$LONGINT"),
            ("SIZE$$LONGINT", "SIZE$$LONGINT"),
        ])
