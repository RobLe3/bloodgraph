"""Small scorer and framing controls. No reference installation required."""

import tempfile
import unittest
from pathlib import Path

from m1 import definitions
from score import answers, edits, paired, read, unique


class Lookup(unittest.TestCase):
    def test_locations(self):
        self.assertEqual(
            definitions("lib/foo.ts:34:1  function foo\n[1 matches omitted]", True),
            [("lib/foo.ts", 34)],
        )
        self.assertEqual(
            definitions("**foo** (function)\nlib/foo.ts:34\n\n  lib/bar.ts:14", False),
            [("lib/foo.ts", 34)],
        )
        self.assertFalse(definitions("No matches.", True))

    def test_failed_or_missing_never_counts(self):
        key = ["x.ts", 1]
        rows = [
            dict(items=items, error=error, wall_ms=ms, bytes=5)
            for ms, (items, error) in enumerate(
                [
                    ([key], False),
                    ([], False),
                    ([["y.ts", 1], key], False),
                    ([key], True),
                ],
                1,
            )
        ]
        stats = answers(rows, key)
        self.assertEqual(
            (stats["correct"], stats["top10"], stats["returned"], stats["errors"]),
            (1, 2, 2, 1),
        )
        self.assertFalse(stats["always_first"])
        self.assertFalse(stats["always_top10"])
        self.assertEqual(stats["p95"], 4)

    def test_duplicated_or_incomplete_runs(self):
        with self.assertRaises(ValueError):
            unique([{"n": 1}, {"n": 1}], ["n"])
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "run"
            sample.write_text('{"event":"start"}\n')
            with self.assertRaises(ValueError):
                read(sample)

    def test_edits_need_a_live_positive_control(self):
        rows = [
            dict(
                engine=engine,
                action=action,
                cycle=i,
                correct=True,
                alive=i != 1,
                wall_ms=2001 if i == 3 else 2000,
            )
            for engine in ("release", "development", "bloodgraph")
            for action in ("add", "rename", "delete")
            for i in range(10)
        ]
        self.assertEqual([r["passed"] for r in edits(rows)], [8] * 9)
        with self.assertRaises(KeyError):
            edits(rows[:-1])

    def test_interval_requires_repeated_pairs(self):
        self.assertIsNone(paired([1], [2]))
        self.assertEqual(paired([2, 4, 8], [1, 2, 4]), [0.5, 0.5])
