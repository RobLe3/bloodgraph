"""Rehearse the two-order guard entirely on generated records in a temporary directory."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import qualification as q
from score import ENGINES
from test_partition import synthetic


class Qualification(unittest.TestCase):
    def test_preflight_cannot_compensate_for_a_loss(self):
        a = dict(
            project="typescript",
            clients=1,
            suffix=".ts",
            vendor=False,
            task="callers",
            errors=0,
            lost=0,
            varying=0,
            precision=0.9,
            recall=0.9,
            p50_high=0.5,
            p95_high=0.8,
            engine="bloodgraph",
        )
        b = dict(a, engine="release")
        q.preflight([a, b])
        for bad in (
            dict(lost=1),
            dict(varying=1),
            dict(errors=1),
            dict(precision=1),
            dict(recall=1),
            dict(p50_high=None),
            dict(p95_high=0.801),
        ):
            with self.assertRaises(ValueError):
                q.preflight([a, {**b, **bad}])

        for name in q.SECOND.projects:
            with self.assertRaises(ValueError):
                q.preflight(
                    [dict(a, project=name), dict(b, project=name, p50_high=0.81)]
                )

    def test_retired_sample_fails_before_reading_any_data(self):
        with (
            patch(
                "sys.argv",
                ["qualification.py", "evaluate-once", "f", "r", "--node", "node"],
            ),
            patch.object(q, "inputs") as inputs,
            patch("sys.stderr"),
        ):
            with self.assertRaises(SystemExit):
                q.main()
            inputs.assert_not_called()
        self.assertNotEqual(q.ORIGINAL.corpus, q.SECOND.corpus)
        self.assertNotEqual(q.ORIGINAL.register, q.SECOND.register)
        self.assertNotEqual(
            q.ORIGINAL.expected["holdout"], q.SECOND.expected["holdout"]
        )

    def test_registration_must_match_the_reviewed_build(self):
        for files, metadata, ok in [
            (q.REGISTER, '{"candidate":"revision"}', True),
            (q.REGISTER, '{"candidate":"other"}', False),
            (q.REGISTER + "\nsrc/main.blood", '{"candidate":"revision"}', False),
        ]:
            with (
                patch.object(q, "git", side_effect=[metadata, "revision", files]),
                patch.object(q, "plan", return_value=dict(candidate="revision")),
            ):
                if ok:
                    self.assertEqual(q.registered(None, None), "revision")
                else:
                    with self.assertRaises(ValueError):
                        q.registered(None, None)

    def test_attempt_cannot_be_repeated_after_failure(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "holdout.json").write_bytes(b"synthetic")
            with self.assertRaises(ValueError):
                q.reserve(base, "wrong")
            with self.assertRaises(FileExistsError):
                q.reserve(base, "wrong")

    def test_both_orders_without_any_real_engine_or_questions(self):
        for experiment in (q.ORIGINAL, q.SECOND):
            with self.subTest(sample=experiment.register):
                self.rehearse(experiment)

    def rehearse(self, experiment):
        rows, raw = synthetic(experiment.projects, experiment.manifest)

        def fake(
            label, cmd, project, source, group, loads, rounds, profile, *, record_reply
        ):
            self.assertEqual(profile, "compat")
            self.assertEqual((loads, rounds), ([1, 8], 30))
            for row in rows[1:]:
                if row["project"] == project:
                    record_reply(**dict(row, engine=label))
            return iter(())

        setup = dict(
            event="start",
            manifest=experiment.manifest,
            clients=[1, 8],
            rounds=30,
            engines=list(ENGINES),
            profile="compat",
            binaries={"bloodgraph": "synthetic", "bloodgraph-worker": "synthetic"},
            reference_files={"release": "synthetic", "development": "synthetic"},
        )
        commitment = sha256(raw).hexdigest()
        with (
            TemporaryDirectory() as tmp,
            patch.dict(experiment.expected, holdout=commitment),
            patch.object(q, "run", fake),
            patch("load_score.paired", return_value=[1, 1]),
        ):
            root = Path(tmp)
            (root / "holdout.json").write_bytes(raw)
            output, sample = q.reserve(root, commitment)
            results = q.evaluate(
                dict.fromkeys(ENGINES),
                setup,
                "synthetic",
                root,
                output,
                sample,
                experiment,
            )
            self.assertEqual(sum(r["n"] for r in results), 36000)
            self.assertEqual({r["order"] for r in results}, {"forward", "reverse"})
            self.assertTrue(all("name" not in r and "file" not in r for r in results))
