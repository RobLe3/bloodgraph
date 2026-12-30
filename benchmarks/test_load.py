import unittest
from load_score import observation


class Load(unittest.TestCase):
    def setUp(self):
        self.case = dict(file="src/example.ts", task="callers", targets=["alpha"])
        self.row = dict(
            suffix=".ts",
            task="callers",
            vendor=False,
            hits=1,
            missed=[],
            extra=[],
            exact=True,
            error=False,
            bytes=35,
            wall_ms=1,
        )

    def test_bad_sample_cannot_hide_behind_median(self):
        bad = dict(
            self.row, error=True, hits=0, missed=["alpha"], exact=False, wall_ms=10
        )
        result = observation([self.row] * 29 + [bad], self.case)
        self.assertFalse(result["first"])
        self.assertEqual(result["p50"], 1)
        self.assertEqual(result["p99"], 10)

    def test_inconsistent_rows(self):
        for change in (
            dict(wall_ms=float("nan")),
            dict(error=True),
            dict(hits=0),
            dict(extra=["bad"]),
            dict(vendor=True),
            dict(task="node"),
        ):
            with self.assertRaises(ValueError):
                observation([{**self.row, **change}], self.case)
