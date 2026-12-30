"""Synthetic metrics only. No local or upstream question data required."""

import tempfile
import unittest
from pathlib import Path
from targets import read_report, summary, targets, build


def observation(**changes):
    return dict(
        {
            "bad": 0,
            "wall": 8,
            "recall": 1,
            "precision": 1,
            "truth": 1,
            "missed": 0,
            "extra": 0,
        },
        **changes,
    )


class Targets(unittest.TestCase):
    def test_exact_uses_item_counts_not_rounded_scores(self):
        rows = [
            observation(),
            observation(precision=0.999, recall=0.999, missed=1, extra=1),
            observation(extra=1, precision=0.5),
        ]
        self.assertEqual(summary(rows)["exact"], 1)

    def test_timeout_does_not_win(self):
        row = summary(
            [observation(wall=2), observation(wall=4), observation(bad=5, wall=None)]
        )
        self.assertEqual((row["failed"], row["wall"], row["exact"]), (1, 4, 2))
        self.assertNotIn("wall", summary([observation(bad=5)]))

    def test_best_per_metric_and_integer_ceiling(self):
        fast = summary([observation(wall=2, recall=0.5, missed=1)] * 3)
        accurate = summary(
            [observation(), observation(), observation(missed=1, recall=0.5)]
        )
        goal = targets({"a": fast, "b": accurate})["target"]
        self.assertEqual((goal["exact"], goal["wall"], goal["precision"]), (3, 1, 1))
        self.assertAlmostEqual(goal["recall"], 11 / 12)
        with self.assertRaises(ValueError):
            targets({"a": fast, "b": summary([observation()])})

    def test_reject_partial_coverage(self):
        with self.assertRaisesRegex(ValueError, "missing comparator"):
            build(
                {
                    "tools": {"a": {}, "b": {}},
                    "cases": [{"id": "one", "tools": {"b": {}}}],
                }
            )

    def test_read_only_one_json_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.html"
            block = '<script type="application/json" id="data">{"ok":1}</script>'
            path.write_text("<script>not valid JS</script>" + block)
            self.assertEqual(read_report(path), {"ok": 1})
            path.write_text(block * 2)
            with self.assertRaises(ValueError):
                read_report(path)
