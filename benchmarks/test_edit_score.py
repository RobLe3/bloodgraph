import unittest
from edit_score import audit, matrix
from m1 import MANIFEST, PROJECTS


class Edits(unittest.TestCase):
    def test_strict_order_duration_and_rebuild(self):
        bins = {"bloodgraph": "x", "bloodgraph-worker": "y"}
        rows = [
            dict(
                event="start",
                project="typescript",
                clients=8,
                cycles=10,
                importers=3,
                binaries=list(bins.values()),
                manifest=MANIFEST,
            )
        ]
        for i in range(10):
            for action in ("add", "rename", "remove"):
                rows.append(
                    dict(
                        event="edit",
                        cycle=i,
                        action=action,
                        rebuild=True if i == 0 else None,
                        alive=True,
                        correct=True,
                        passed=True,
                        wall_ms=2000,
                    )
                )
        rows.append(dict(event="complete"))
        self.assertEqual(audit(rows, bins)["passed"], 30)
        for key, value in [
            ("cycle", 3),
            ("rebuild", None),
            ("wall_ms", 2001),
            ("alive", False),
        ]:
            with self.assertRaises(ValueError):
                audit([rows[0], dict(rows[1], **{key: value}), *rows[2:]], bins)
        rows[1].update(wall_ms=2001, passed=False)
        self.assertEqual(audit(rows, bins)["passed"], 29)
        self.assertNotIn("p95_ms", audit(rows, bins))
        for i, row in enumerate(rows[2:-1], start=1):
            row.update(wall_ms=i)
        cell = audit(rows, bins, percentiles=True)
        self.assertEqual(
            (cell["p95_ms"], cell["p99_ms"], cell["passed"]), (29, 2001, 29)
        )

    def test_missing_and_duplicate_cells(self):
        cells = [
            dict(project=p, clients=n, workload=w, passed=30)
            for p in PROJECTS
            for n, w in [(1, "linked"), (8, "linked"), (8, "dense")]
        ]
        self.assertTrue(matrix(cells))
        cells[-1]["passed"] = 29
        self.assertFalse(matrix(cells))
        for bad in (cells[:-1], cells[:-1] + cells[:1]):
            with self.assertRaises(ValueError):
                matrix(bad)
