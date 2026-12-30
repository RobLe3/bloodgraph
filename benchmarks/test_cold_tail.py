import unittest

from cold_tail import report
from test_cold_scope import sample


class ColdTail(unittest.TestCase):
    def test_tail_and_full_order_survive(self):
        rows = list(sample())
        rows[1].update(wall_ms=88)
        cells = report([rows])
        self.assertEqual(len(cells), 12)
        wall = next(
            c for c in cells if c["engine"] == "bloodgraph" and c["metric"] == "wall_ms"
        )
        self.assertEqual(
            [wall[k] for k in ("minimum", "median", "p95", "p99", "maximum")],
            [5, 5, 88, 88, 88],
        )
        raw = report([rows], True)
        self.assertEqual(len(raw), 30)
        self.assertEqual(raw[0]["wall_ms"], 88)
        self.assertEqual([r["engine"] for r in raw], [r["engine"] for r in rows[1:]])
        self.assertNotIn("host", raw[0])

    def test_no_mixed_or_partial_replays(self):
        a, b = list(sample()), list(sample())
        b[0]["project"] = "typescript"
        self.assertEqual(len(report([a, b])), 24)
        for group in (
            [],
            [a, a],
            [a, b[:-1]],
            [a, [dict(b[0], revision="b" * 40), *b[1:]]],
            [a, [dict(b[0], host=["Linux", "x64", "1"]), *b[1:]]],
        ):
            with self.assertRaises(ValueError):
                report(group)
