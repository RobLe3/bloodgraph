import unittest

from cold_scope import ENGINES, MANIFEST, POLICY, analyze, orders


def sample():
    yield dict(
        event="start",
        manifest=MANIFEST,
        project="codegraph",
        policy=POLICY,
        revision="a" * 40,
        binaries={k: "3" * 64 for k in (*ENGINES, "worker")},
        node="v24.20.0",
        host=["Darwin", "arm64", "25"],
    )
    for trial, engine in orders():
        n = {"bloodgraph": 5, "release": 10, "development": 8}[engine]
        yield dict(
            event="index",
            trial=trial,
            engine=engine,
            missing=0,
            unexpected=0,
            definition_misses=0,
            incomplete=0 if engine == "bloodgraph" else None,
            calls=n,
            wall_ms=n,
            cpu_ms=n,
            sampled_rss=n,
            index_bytes=n,
        )


class MatchedCold(unittest.TestCase):
    def test_paired_costs_keep_call_difference_visible(self):
        cells = list(analyze(list(sample())))
        self.assertEqual(len(cells), 8)
        for cell in cells:
            ref = 10 if cell["reference"] == "release" else 8
            self.assertEqual((cell["low"], cell["high"]), (5 / ref, 5 / ref))
            self.assertEqual(
                (cell["candidate_calls"], cell["reference_calls"]), (5, ref)
            )

    def test_refuse_partial_duplicate_reordered_or_malformed(self):
        rows = list(sample())
        for data in (
            rows[:-1],
            rows + [rows[-1]],
            rows[:1] + rows[1:4][::-1] + rows[4:],
            rows[:2] + [rows[1]] + rows[3:],
        ):
            with self.assertRaises(ValueError):
                list(analyze(data))
        for key, value in dict(
            manifest="",
            policy="",
            project="wrong",
            revision="?",
            binaries={},
            node="v20.0.0",
        ).items():
            with self.subTest(field=key), self.assertRaises(ValueError):
                list(analyze([dict(rows[0], **{key: value})] + rows[1:]))

    def test_refuse_coverage_drift_or_invalid_cost(self):
        for key, value in [
            ("missing", 1),
            ("unexpected", 1),
            ("definition_misses", 1),
            ("incomplete", 1),
            ("incomplete", None),
            ("calls", 6),
            ("sampled_rss", 0),
            ("cpu_ms", None),
            ("index_bytes", -1),
            ("wall_ms", float("inf")),
            ("wall_ms", True),
        ]:
            rows = list(sample())
            rows[1][key] = value
            with self.subTest(field=key, value=value), self.assertRaises(ValueError):
                list(analyze(rows))
