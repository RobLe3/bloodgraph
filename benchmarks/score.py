"""Recompute lookup metrics and reject partial, stale or duplicate M1 runs."""

import json
from argparse import ArgumentParser
from collections import defaultdict
from itertools import product
from math import ceil, isfinite
from pathlib import Path
from random import Random
from statistics import median

from m1 import MANIFEST, PROJECTS, ROOT, check_inputs

ENGINES = ("bloodgraph", "release", "development")


def percentile(values, p):
    return sorted(values)[ceil(len(values) * p / 100) - 1]


def paired(baseline, candidate):
    """95% paired bootstrap CI on the ratio of medians. One pair per unit."""
    if len(baseline) != len(candidate) or len(candidate) < 2:
        return None
    rng = Random(471)
    pairs = list(zip(baseline, candidate))
    ratios = []
    for _ in range(2000):
        a, b = zip(*rng.choices(pairs, k=len(pairs)))
        ratios.append(median(b) / median(a))
    return [percentile(ratios, p) for p in (2.5, 97.5)]


def answers(samples, key):
    exact = recall = returned = errors = 0
    n = len(samples)
    for r in samples:
        found = r["items"]
        if r["error"]:
            errors += 1
            continue
        if found:
            returned += 1
            exact += found[0] == key
            recall += key in found
    if not all(isfinite(r["wall_ms"]) and r["wall_ms"] > 0 for r in samples):
        raise ValueError("invalid warm timing")
    return dict(
        correct=exact,
        returned=returned,
        top10=recall,
        errors=errors,
        always_first=exact == n,
        always_top10=recall == n,
        bytes=median(r["bytes"] for r in samples),
        p50=median(r["wall_ms"] for r in samples),
        p95=percentile([r["wall_ms"] for r in samples], 95),
        p99=percentile([r["wall_ms"] for r in samples], 99),
    )


def unique(rows, keys):
    result = {}
    for row in rows:
        k = tuple(row[n] for n in keys)
        if k in result:
            raise ValueError(f"duplicate: {k}")
        result[k] = row
    return result


def read(path):
    with path.open() as stream:
        rows = list(map(json.loads, stream))
    if not rows or rows[-1] != {"event": "complete"}:
        raise ValueError("incomplete run")
    return rows[:-1]


def score(rows, manifest):
    header = rows[0]
    if header["event"] != "start" or header["manifest"] != MANIFEST:
        raise ValueError("wrong manifest")
    clients = header["clients"]
    rounds = header["rounds"]
    trials = header["trials"]
    if (
        min(rounds, trials) < 1
        or not clients
        or not set(clients) <= {1, 8}
        or len(clients) != len(set(clients))
    ):
        raise ValueError("invalid trial count or clients")
    events = defaultdict(list)
    for row in rows[1:]:
        events[row["event"]].append(row)
    if set(events) != {"index", "session", "answer"}:
        raise ValueError("missing or unexpected events")
    cold = unique(events["index"], ("project", "engine", "trial"))
    sessions = unique(events["session"], ("project", "engine", "clients"))
    records = unique(
        events["answer"], ("project", "engine", "clients", "name", "repeat")
    )
    out = {"setup": header, "cold": [], "warm": [], "paired_ratios": []}
    for project in PROJECTS:
        qs = manifest[project]["questions"]
        groups = defaultdict(list)
        for q in qs:
            groups[Path(q["file"]).suffix, q["vendor"]].append(q)
        by_engine = {}
        for engine in ENGINES:
            indexes = [cold.pop((project, engine, i)) for i in range(trials)]
            if any(
                r["code"] != 0 or not r["sampled_rss"] or not r["index_bytes"]
                for r in indexes
            ):
                raise ValueError("failed or unmeasured index")
            audit = indexes[0]["audit"]
            if any(r["audit"] != audit for r in indexes):
                raise ValueError("index coverage changed")
            by_engine[engine] = [r["wall_ms"] for r in indexes]
            stats = {
                k: median(r[k] for r in indexes)
                for k in ("wall_ms", "cpu_ms", "index_bytes", "sampled_rss")
            }
            out["cold"].append(
                dict(
                    project=project,
                    engine=engine,
                    **stats,
                    files=audit["files"],
                    vendor_files=audit["vendor_files"],
                    indexed=len(qs) - len(audit["missing_defs"]),
                    call_rows=audit["call_rows"],
                )
            )
        for ref in ENGINES[1:]:
            out["paired_ratios"].append(
                dict(
                    project=project,
                    reference=ref,
                    index=paired(by_engine[ref], by_engine["bloodgraph"]),
                )
            )
        for clients_n in clients:
            for engine in ENGINES:
                sessions.pop((project, engine, clients_n))
            for (suffix, vendor), questions in groups.items():
                group = dict(
                    project=project, clients=clients_n, suffix=suffix, vendor=vendor
                )
                by_engine = {}
                for engine in ENGINES:
                    stats = []
                    for q in questions:
                        samples = [
                            records.pop((project, engine, clients_n, q["name"], i))
                            for i in range(rounds)
                        ]
                        stats.append(answers(samples, [q["file"], q["line"]]))
                    by_engine[engine] = stats
                    total = len(stats) * rounds
                    exact = sum(x["correct"] for x in stats)
                    returned = sum(x["returned"] for x in stats)
                    out["warm"].append(
                        dict(
                            **group,
                            engine=engine,
                            n=len(stats),
                            first=sum(x["always_first"] for x in stats),
                            top10=sum(x["always_top10"] for x in stats),
                            errors=sum(x["errors"] for x in stats),
                            precision1=exact / returned if returned else None,
                            recall1=exact / total,
                            f1=2 * exact / (total + returned),
                            **{
                                key: median(x[key] for x in stats)
                                for key in ("bytes", "p50", "p95", "p99")
                            },
                        )
                    )
                for ref in ENGINES[1:]:
                    out["paired_ratios"].append(
                        dict(
                            **group,
                            reference=ref,
                            **{
                                metric: paired(
                                    [x[metric] for x in by_engine[ref]],
                                    [x[metric] for x in by_engine["bloodgraph"]],
                                )
                                for metric in ("p50", "p95")
                            },
                        )
                    )
    if cold or sessions or records:
        raise ValueError("unexpected observations")
    return out


def edits(rows):
    by_key = unique(rows, ("engine", "cycle", "action"))
    out = []
    for engine, action in product(ENGINES, ("add", "rename", "delete")):
        v = [by_key.pop((engine, i, action)) for i in range(10)]
        out.append(
            dict(
                engine=engine,
                action=action,
                passed=sum(
                    r["correct"] and r["alive"] and 0 < r["wall_ms"] <= 2000 for r in v
                ),
                p50=median(r["wall_ms"] for r in v),
                worst=max(r["wall_ms"] for r in v),
            )
        )
    if by_key:
        raise ValueError("extra edits")
    return out


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--edits", type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    args = parser.parse_args()
    result = score(read(args.run), check_inputs(args.source))
    if args.edits:
        result["edits"] = edits(read(args.edits))
    print(json.dumps(result, indent=2, allow_nan=False))
