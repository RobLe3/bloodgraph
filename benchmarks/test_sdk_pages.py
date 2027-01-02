import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sdk_pages import CASES, cases, compare


class PageEvidence(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths = [Path(tmp.name) / str(n) for n in range(2)]
        self.builds = [dict(launcher="a" * 64, worker="b" * 64, sdk=i * 64) for i in "cd"]

    def setup_pair(self, latency=True, mutate=lambda rows: None):
        for i, path in enumerate(self.paths):
            order = -1 if i else 1
            header = dict(builds=self.builds[::order], node="test", count=128, rounds=14, latency=latency)
            rows = []
            for trial in range(14):
                for name in CASES:
                    if latency:
                        sample = dict(samples_ns=[[2000] * 128, [1000] * 128][::order])
                    else:
                        sample = dict(zip(("baseline_us", "candidate_us"), [2, 1][::order]))
                    rows.append(dict(name=name, trial=trial, **sample))
            if i:
                mutate(rows)
            path.write_text("".join(json.dumps(r) + "\n" for r in (header, *rows, {"verified": True})))

    def test_rotation_never_counts_as_a_same_page_trial(self):
        self.assertEqual(cases({"rotate": True}), ("rotate8", "rotate20", "rotate64"))
        for mode in ("batches", "latency", "churn"):
            with self.assertRaises(ValueError):
                cases({"rotate": True, mode: True})

    def test_orders_and_quantiles(self):
        self.setup_pair()
        rows = list(compare(*self.paths))
        self.assertEqual(len(rows), 60)
        self.assertEqual({row[2] for row in rows}, {"p50", "p95", "p99"})
        self.assertTrue(all(row[3:6] == [1792, 2, 1] for row in rows))
        with self.assertRaises(ValueError):
            list(compare(self.paths[0], self.paths[0]))

    def test_batch_means_are_not_per_query_quantiles(self):
        self.setup_pair(latency=False)
        rows = list(compare(*self.paths))
        self.assertEqual(len(rows), 20)
        self.assertTrue(all(row[2:] == ["median_batch_mean", 14, 2, 1, .5, .5] for row in rows))

    def test_missing_and_invalid_records(self):
        for mutate in (lambda rows: rows.pop(), lambda rows: rows[0]["samples_ns"][0].pop(),
                       lambda rows: rows[0]["samples_ns"][0].__setitem__(1, -1)):
            self.setup_pair(mutate=mutate)
            with self.assertRaises(ValueError):
                list(compare(*self.paths))


if __name__ == "__main__":
    unittest.main()
