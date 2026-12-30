from pathlib import Path
import unittest
from unittest.mock import patch

from candidate_cost import compare


class Costs(unittest.TestCase):
    def run_pair(self, **changes):
        folders = [Path("old"), Path("new")]
        record = dict(
            calls=2,
            missing=0,
            unexpected=0,
            definition_misses=0,
            incomplete=0,
            cpu_ms=2,
            wall_ms=3,
            sampled_rss=4,
            index_bytes=5,
        )
        with (
            patch("candidate_cost.identity", side_effect=str),
            patch("candidate_cost.check_inputs", return_value={"repo": {}}),
            patch("candidate_cost.measure", return_value=record | changes) as run,
        ):
            results = list(compare(Path("."), "repo", folders))
            order = [c.args[0][0] for c in run.call_args_list]
        return results, order

    def test_matched_order_and_intervals(self):
        results, order = self.run_pair()
        a, b = str(Path("old/bloodgraph")), str(Path("new/bloodgraph"))
        self.assertEqual(order, [a, b, b, a] * 5)
        self.assertEqual(len(results), 4)
        self.assertTrue(all(x["low"] == x["high"] == x["ratio"] == 1 for x in results))

    def test_fail_instead_of_skipping_a_trial(self):
        for key in ("missing", "unexpected", "definition_misses", "incomplete"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.run_pair(**{key: 1})

    def test_bad_costs_cannot_earn_a_speedup(self):
        for value in (0, -1, None, True, float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_pair(sampled_rss=value)

    def test_storage_range_is_not_a_paired_interval(self):
        results, _ = self.run_pair()
        storage = next(row for row in results if row["metric"] == "index_bytes")
        for side in ("previous", "candidate"):
            self.assertEqual(storage[side + "_min"], 5)
            self.assertEqual(storage[side + "_max"], 5)
