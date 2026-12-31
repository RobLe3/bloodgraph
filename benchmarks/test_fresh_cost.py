"""Neither mismatched edit streams nor stale answers are eligible speedups."""

import unittest
from fresh_cost import compare, order, phases
from linked_recheck import both_orders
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

    def test_dense_phase_report_preserves_order_and_omits_paths(self):
        for i, run in enumerate(self.records):
            for row in run[1:-1]:
                row.update(
                    write_ms=1,
                    live_ms=990,
                    dependency_ms=9,
                    client_ms=[900 + i] * 7 + [980],
                )
        self.assertEqual(len(list(compare(self.records, self.ids))), 6)
        rows = list(phases(self.records))
        self.assertEqual(len(rows), 60)
        self.assertEqual([r["position"] for r in rows], [1, 2] * 30)
        self.assertEqual([r["first_client_ms"] for r in rows[:4]], [900, 901, 901, 900])
        self.assertTrue(
            all(r["last_client_ms"] == 980 and "path" not in r for r in rows)
        )

    def test_linked_edit_streams_are_not_interchangeable(self):
        def linked(ids, n):
            data = stream(ids)
            header = data[0]
            for k in ("path", "cycles", "importers"):
                del header[k]
            header.update(
                clients=n,
                linked=True,
                binaries=dict(zip(("bloodgraph", "bloodgraph-worker"), ids)),
            )
            for event in data[1:-1]:
                action = event["action"]
                items = {
                    "add": [["before.ts", 1]],
                    "rename": [["after.ts", 1]],
                    "remove": [],
                }[action]
                del event["rebuild"]
                event.update(
                    event="fresh_read",
                    engine="bloodgraph",
                    clients=n,
                    refresh_ms=None,
                    action="delete" if action == "remove" else action,
                    items=items if n == 1 else [items] * n,
                )
            return data

        for clients in (1, 8):
            records = [linked(ids, clients) for ids in self.ids]
            cells = list(compare(records, self.ids))
            self.assertEqual(len(cells), 6)
            self.assertEqual({r["action"] for r in cells}, {"add", "rename", "delete"})
            self.assertTrue(
                all(
                    r["clients"] == clients and r["candidate_passed"] == 10
                    for r in cells
                )
            )
            reverse = [linked(ids, clients) for ids in self.ids[::-1]]
            for row in reverse[0][1:-1]:
                row["wall_ms"] = 750
            result = both_orders(records, reverse, self.ids)
            self.assertEqual(len(result), 12)
            self.assertEqual(
                [r["ratio"] for r in result if r["metric"] == "wall_ms"],
                [1.0] * 3 + [0.75] * 3,
            )
            with self.assertRaises(ValueError):
                both_orders(records, records, self.ids)
            with self.assertRaises(ValueError):
                other = [linked(ids, 9 - clients) for ids in self.ids[::-1]]
                both_orders(records, other, self.ids)
            reverse[0][-2]["alive"] = False
            with self.assertRaises(ValueError):
                both_orders(records, reverse, self.ids)
            for bad in (linked(self.ids[1], 9 - clients), stream(self.ids[1])):
                with self.assertRaises(ValueError):
                    list(compare([records[0], bad], self.ids))
            records[1][1]["items"] = []
            with self.assertRaises(ValueError):
                list(compare(records, self.ids))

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
