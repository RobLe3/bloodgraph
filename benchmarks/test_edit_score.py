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
                        wall_ms=1999,
                    )
                )
        rows.append(dict(event="complete"))
        self.assertEqual(audit(rows, bins)["passed"], 30)
        phases = dict(write_ms=1, live_ms=1990, dependency_ms=8, client_ms=[1980] * 8)
        measured = [rows[0], *(dict(r, **phases) for r in rows[1:-1]), rows[-1]]
        self.assertEqual(audit(measured, bins)["passed"], 30)
        for bad in [
            rows[1],
            dict(measured[1], live_ms=1991),
            dict(measured[1], client_ms=[1980] * 7),
            dict(measured[1], client_ms=[1991] * 8),
            dict(measured[1], client_ms=[float("nan")] * 8),
        ]:
            with self.assertRaises(ValueError):
                audit([measured[0], bad, *measured[2:]], bins)
        for key, value in [
            ("cycle", 3),
            ("rebuild", None),
            ("wall_ms", 2000),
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
