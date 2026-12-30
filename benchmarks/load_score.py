"""Recompute development load scores from complete, matched MCP replies."""

from argparse import ArgumentParser
from collections import defaultdict
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from statistics import median

from freeze import QUOTAS, TASKS
from m1 import ROOT, MANIFEST
from score import ENGINES, paired, percentile, read, unique
from semantic import summarize


def observation(samples, case):
    n = len(case.get("targets", [True]))
    for row in samples:
        latency = row["wall_ms"]
        if not (isfinite(latency) and latency > 0) or row["bytes"] < 0:
            raise ValueError("unmeasured response")
        if (
            row["task"] != case["task"]
            or row["suffix"] != Path(case["file"]).suffix
            or row["vendor"] != case["file"].startswith("vendor/")
        ):
            raise ValueError("changed question")
        if (
            row["exact"]
            != (not row["error"] and not row["missed"] and not row["extra"])
            or row["hits"] < 0
            or row["hits"] + len(row["missed"]) != n
            or (row["error"] and row["hits"])
            or ("targets" in case and not set(row["missed"]) <= set(case["targets"]))
        ):
            raise ValueError("inconsistent outcome")
    times = [r["wall_ms"] for r in samples]
    return dict(
        first=all(r["exact"] for r in samples),
        p50=median(times),
        p95=percentile(times, 95),
        p99=percentile(times, 99),
        size=median(r["bytes"] for r in samples),
    )


def analyze(rows, raw):
    setup = rows[0]
    split = json.loads(raw)
    engines = setup["engines"]
    if (
        setup["event"] != "start"
        or setup["rounds"] != 30
        or setup["clients"] != [1, 8]
        or tuple(engines) not in [ENGINES, ("bloodgraph",)]
        or setup["development"] != sha256(raw).hexdigest()
        or setup["manifest"] != MANIFEST
        or split["manifest"] != MANIFEST
    ):
        raise ValueError("unexpected setup or corpus")
    if any(r["event"] not in ("answer", "score") for r in rows[1:]):
        raise ValueError("unexpected event")
    records = unique(
        [r for r in rows[1:] if r["event"] == "answer"],
        ("project", "engine", "clients", "name", "repeat"),
    )
    results = []
    for project, (n, _) in QUOTAS.items():
        groups = defaultdict(list)
        cases = split["projects"][project]["cases"]
        if len(cases) != 4 * n or any(
            sum(c["task"] == task for c in cases) != n for task in TASKS
        ):
            raise ValueError("wrong development sample")
        for c in cases:
            groups[
                c["task"], Path(c["file"]).suffix, c["file"].startswith("vendor/")
            ].append(c)
        for clients in setup["clients"]:
            for group in groups.values():
                metrics = {}
                for engine in engines:
                    obs = []
                    replies = []
                    for case in group:
                        trials = [
                            records.pop((project, engine, clients, case["name"], i))
                            for i in range(30)
                        ]
                        obs.append(observation(trials, case))
                        replies.extend(trials)
                    (stats,) = summarize(replies)
                    metrics[engine] = {
                        k: [r[k] for r in obs] for k in ("p50", "p95", "p99", "size")
                    }
                    results.append(
                        dict(
                            project=project,
                            clients=clients,
                            engine=engine,
                            questions=len(group),
                            always_exact=sum(r["first"] for r in obs),
                            **stats,
                            **{k: median(v) for k, v in metrics[engine].items()},
                            ratio_ci={
                                k: paired(metrics[engine][k], metrics["bloodgraph"][k])
                                for k in ("p50", "p95")
                            }
                            if engine != "bloodgraph"
                            else {},
                        )
                    )
    if records:
        raise ValueError("extra answers")
    return dict(setup=setup, cells=results)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    base = ROOT / ".build/semantic"
    raw = (base / "development.json").read_bytes()
    if (
        sha256(raw).hexdigest()
        != json.loads((base / "commitments.json").read_text())["development"]
    ):
        raise ValueError("modified development corpus")
    print(json.dumps(analyze(read(args.run), raw), indent=2, allow_nan=False))
