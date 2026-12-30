"""Use synthetic case records only. Never open a withheld corpus from tests."""

from hashlib import sha256
import json
import unittest

from freeze import QUOTAS, TASKS
from load_score import analyze
from m1 import MANIFEST


def synthetic(quotas=QUOTAS, manifest=MANIFEST):
    projects = {}
    answers = []
    for project, (_, n) in quotas.items():
        cases = []
        for task in TASKS:
            for i in range(n):
                name = f"{task}{i}"
                case = dict(task=task, file=f"fixture/{name}.ts", name=name)
                if task in ("callers", "callees"):
                    case["targets"] = ["other"]
                cases.append(case)
                for clients in (1, 8):
                    for repeat in range(30):
                        answers.append(
                            dict(
                                event="answer",
                                project=project,
                                engine="bloodgraph",
                                task=task,
                                clients=clients,
                                repeat=repeat,
                                name=name,
                                suffix=".ts",
                                vendor=False,
                                wall_ms=1,
                                bytes=1,
                                exact=True,
                                located_source=True,
                                hits=1,
                                error=False,
                                missed=[],
                                extra=[],
                            )
                        )
        projects[project] = dict(cases=cases)
    raw = json.dumps(dict(projects=projects, manifest=manifest)).encode()
    header = dict(
        event="start",
        manifest=manifest,
        rounds=30,
        engines=["bloodgraph"],
        clients=[1, 8],
        holdout=sha256(raw).hexdigest(),
    )
    return [header] + answers, raw


class SyntheticPartition(unittest.TestCase):
    def test_isolated_quotas_and_coverage(self):
        rows, raw = synthetic()
        result = analyze(rows, raw, partition="holdout")
        self.assertEqual(sum(r["n"] for r in result["cells"]), 6000)
        self.assertEqual(sum(r["always_exact"] for r in result["cells"]), 200)
        for altered in (
            rows[:-1],
            rows + [rows[-1]],
            [dict(rows[0], development=rows[0]["holdout"])] + rows[1:],
        ):
            with self.assertRaises((ValueError, KeyError)):
                analyze(altered, raw, partition="holdout")
        with self.assertRaises((ValueError, KeyError)):
            analyze(rows, raw)
        with self.assertRaises(ValueError):
            analyze(rows, raw + b" ", partition="holdout")
