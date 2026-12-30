"""Controls for descriptive comparison across different sample sizes."""

import unittest
from historical import threshold, quality
from dense import busiest


class Historical(unittest.TestCase):
    def test_round_once(self):
        best = {"questions": 40, "exact": 30}
        self.assertEqual(threshold({"a": best}, 30), 27)
        self.assertEqual(threshold({"a": dict(best, exact=40)}, 30), 30)
        with self.assertRaises(ValueError):
            threshold({"a": best, "b": dict(best, questions=50)}, 30)

    def test_uneven_results_preserve_misses(self):
        rows = [
            dict(
                name="read",
                repeat=i,
                exact=True,
                hits=1,
                extra=[],
                missed=[],
                error=False,
            )
            for i in range(30)
        ]
        with self.assertRaises(ValueError):
            quality(rows[:-1])
        rows[-1].update(exact=False, extra=[["other.ts", 8]])
        q = quality(rows)
        self.assertEqual((q["exact"], q["precision"], q["unstable"]), (0, 0.5, 1))
        rows[-2].update(exact=False, error=True, hits=0, missed=[["read.ts", 1]])
        q = quality(rows)
        self.assertEqual((q["recall"], q["precision_n"], q["failed"]), (0, 0, 1))

    def test_importers_not_edges(self):
        graph = dict(
            labels=["a.ts", "b.ts", "vendor/lib.ts", "c.d.ts", "d.tsx"],
            links=[
                [0, 1],
                [0, 1],
                [1, 1],
                [1, 2],
                [4, 2],
                [1, 3],
                [0, 3],
                [0, 4],
                [1, 4],
            ],
        )
        self.assertEqual(busiest(graph), ("d.tsx", 2))
