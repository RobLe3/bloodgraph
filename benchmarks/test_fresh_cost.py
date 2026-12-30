"""Neither mismatched edit streams nor stale answers are eligible speedups."""

import unittest
from fresh_cost import compare, order
from m1 import MANIFEST


def stream(fingerprint):
    return [
        dict(
            event="start",
            project="typescript",
            clients=8,
            cycles=10,
            importers=20,
            path="src/main.ts",
            binaries=list(fingerprint),
            manifest=MANIFEST,
        ),
        *(
            dict(
                event="edit",
                cycle=i,
                action=action,
                correct=True,
                alive=True,
                rebuild=True if i == 0 else None,
                passed=True,
                wall_ms=1000,
                cpu_ms=1800,
            )
            for i in range(10)
            for action in ("add", "rename", "remove")
        ),
        dict(event="complete"),
    ]


class FreshCost(unittest.TestCase):
    def setUp(self):
        self.ids = [("a", "b"), ("a", "c")]
        self.records = [stream(pair) for pair in self.ids]

    def test_equal_order_per_action_and_visible_deadlines(self):
        for offset in range(3):
            orders = [order(i) for i in range(offset, 30, 3)]
            self.assertEqual(orders.count((0, 1)), 5)
            self.assertEqual(orders.count((1, 0)), 5)
        self.records[1][2].update(wall_ms=2042, passed=False)
        rows = list(compare(self.records, self.ids))
        self.assertEqual(len(rows), 6)
        for row in rows:
            self.assertEqual(row["pairs"], 10)
            self.assertEqual(
                row["candidate_passed"], 9 if row["action"] == "rename" else 10
            )
            if (row["action"], row["metric"]) == ("rename", "wall_ms"):
                self.assertEqual(row["candidate_p95"], 2042)
                self.assertEqual(row["candidate"], 1000)

    def test_reject_mismatch_wrong_answer_and_cpu(self):
        for idx, mutation in [
            (0, dict(path="different.ts")),
            (0, dict(binaries=list(self.ids[0]))),
            (1, dict(correct=False, passed=False)),
            (1, dict(cpu_ms=float("nan"))),
            (1, dict(cpu_ms=0)),
        ]:
            with self.subTest(mutation=mutation):
                candidate = stream(self.ids[1])
                candidate[idx].update(mutation)
                with self.assertRaises(ValueError):
                    list(compare([self.records[0], candidate], self.ids))
