"""Negative controls for rescoring retained maximum-load evidence."""

from copy import deepcopy
import unittest

from edit_score import audit
from m1 import MANIFEST
from stress_review import review


class StressReview(unittest.TestCase):
    def setUp(self):
        self.pair = {"bloodgraph": "a", "bloodgraph-worker": "b"}
        self.rows = [
            dict(
                event="start",
                project="typescript",
                path="src/compiler/types.ts",
                importers=213,
                binaries=["a", "b"],
                clients=8,
                cycles=10,
                launcher="c",
                manifest=MANIFEST,
                required_per_kind=2,
            )
        ]
        for cycle in range(10):
            for action in ("add", "rename", "remove"):
                self.rows.append(
                    dict(
                        event="edit",
                        cycle=cycle,
                        action=action,
                        loads=[dict(cargo=[0, 1], index=[0, 1]) for _ in range(2)],
                        correct=True,
                        alive=True,
                        rebuild=True if cycle == 0 else None,
                        passed=True,
                        wall_ms=1000,
                        write_ms=1,
                        live_ms=990,
                        dependency_ms=9,
                        client_ms=[900] * 8,
                    )
                )
        score = audit(self.rows + [dict(event="complete")], self.pair, percentiles=True)
        self.rows.append(
            dict(event="audited", accepted=True, overlap=True, score=score)
        )

    def test_require_exact_mode_and_identity(self):
        self.assertEqual(review(self.rows, self.pair, "c", 2)["passed"], 30)
        for pair, launcher, mode in [
            (self.pair, "c", 1),
            (self.pair, "d", 2),
            (dict(self.pair, bloodgraph="d"), "c", 2),
        ]:
            with self.assertRaises(ValueError):
                review(self.rows, pair, launcher, mode)

    def test_must_reconstruct_every_boundary_and_every_client(self):
        for ids in ([0], [1, 2], [1, 1], [True, 0], [0, -1]):
            bad = deepcopy(self.rows)
            bad[13]["loads"][1]["index"] = ids
            with self.assertRaises(ValueError):
                review(bad, self.pair, "c", 2)
        for change in (
            dict(loads=[]),
            dict(client_ms=[900] * 7),
            dict(correct=False),
            dict(alive=False),
            dict(wall_ms=2000),
            dict(rebuild=False),
        ):
            bad = deepcopy(self.rows)
            bad[1].update(change)
            with self.assertRaises(ValueError):
                review(bad, self.pair, "c", 2)
        self.rows[-1]["score"]["p95_ms"] = 0
        with self.assertRaises(ValueError):
            review(self.rows, self.pair, "c", 2)
