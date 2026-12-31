"""Measure explicit high-fan-in sync. Do not equate this with live client latency."""

import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import sqlite3
from contextlib import closing
from statistics import median
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from candidate_cost import identity
from dense import busiest, snapshot
from m1 import ROOT, PROJECTS, check_inputs, cpu, ms, timed_index
from score import paired


def read_graph(work, path, expected):
    # The marker must exist at the changed path; a pair of no-op writes is not parity.
    # As in dense.snapshot, a closed WAL database in our disposable
    # workspace may need to recreate shared memory. Never bypass the WAL.
    db = (work / ".bloodgraph/index.sqlite").as_uri() + "?mode=rw"
    with closing(sqlite3.connect(db, uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        actual = conn.execute(
            "SELECT name FROM symbols WHERE path=? AND name GLOB 'bgSyncCostProbe*'",
            [path],
        ).fetchall()
        if actual != [(expected,)]:
            raise ValueError(f"stale marker: {actual}")
        roots = sorted(conn.execute("SELECT * FROM next_roots"))
    return snapshot(work), roots


def run(args, raw=None):
    check_inputs(args.source)
    builds = [args.previous.resolve(), args.candidate.resolve()]
    fingerprints = list(map(identity, builds))
    if fingerprints[0] == fingerprints[1]:
        raise ValueError("identical binaries")
    results = [[], []]
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        work = [base / "previous", base / "candidate"]
        envs = []
        targets = []
        for i, folder in enumerate(work):
            shutil.copytree(args.source / args.project, folder)
            home = base / f"home{i}"
            home.mkdir()
            envs.append(dict(os.environ, HOME=str(home), PATH=""))

            def command(binary, action):
                return json.loads(
                    sp.check_output(
                        [builds[i] / binary, action],
                        cwd=folder,
                        env=envs[i],
                        timeout=180,
                    )
                )

            if command("bloodgraph", "index")["incomplete"]:
                raise ValueError("incomplete index")
            targets.append(busiest(command("bloodgraph-worker", "file_graph")))
        if targets[0] != targets[1] or snapshot(work[0]) != snapshot(work[1]):
            raise ValueError("different initial graphs")
        path, fan = targets[0]
        original = (work[0] / path).read_bytes()
        for trial in range(10):
            name = f"bgSyncCostProbe{trial}"
            data = (
                original + f"\nexport function {name}() {{return {trial}}}\n".encode()
            )
            for i in (0, 1) if trial % 2 == 0 else (1, 0):
                (work[i] / path).write_bytes(data)
                start_cpu = cpu()
                start = perf_counter_ns()
                proc, rss = timed_index(
                    [builds[i] / "bloodgraph", "sync"], work[i], envs[i],
                    sample_ms=args.sample_ms,
                )
                wall = ms(start)
                used = cpu() - start_cpu
                proc.check_returncode()
                report = json.loads(proc.stdout)
                if report["changed"] != 1 or report["incomplete"] or not rss or rss < 0:
                    raise ValueError("ineligible sync")
                size = sum(
                    p.stat().st_size
                    for p in (work[i] / ".bloodgraph").rglob("*")
                    if p.is_file()
                )
                results[i].append(
                    dict(wall_ms=wall, cpu_ms=used, sampled_rss=rss, index_bytes=size)
                )
                if raw is not None:
                    event = dict(
                        trial=trial,
                        slot=i,
                        project=args.project,
                        pair=fingerprints[i],
                        path=path,
                        marker=name,
                        sample_ms=args.sample_ms,
                        measurements=results[i][-1],
                        report=report,
                    )
                    print(json.dumps(event), file=raw, flush=True)
            if read_graph(work[0], path, name) != read_graph(work[1], path, name):
                raise ValueError(f"graph drift after pair {trial}")
    if fingerprints != list(map(identity, builds)):
        raise ValueError("binary drift")
    for metric in results[0][0]:
        prev, curr = ([r[metric] for r in group] for group in results)
        low, high = paired(prev, curr)
        yield dict(
            project=args.project,
            importers=fan,
            pairs=len(prev),
            sample_ms=args.sample_ms,
            metric=metric,
            previous=median(prev),
            candidate=median(curr),
            ratio=median(curr) / median(prev),
            low=low,
            high=high,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "dist")
    parser.add_argument("--project", required=True, choices=tuple(PROJECTS))
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument(
        "--sample-ms", type=int, default=100, choices=(10, 100),
        help="RSS polling interval; keep 100 for comparisons with the original protocol",
    )
    parser.add_argument("--raw", type=Path, help="retain per-trial samples in a new JSONL file")
    args = parser.parse_args()
    from timing_guard import exclusive

    with exclusive(ROOT):
        if args.raw:
            with args.raw.open("x") as raw:
                rows = list(run(args, raw))
                print(json.dumps({"complete": True}), file=raw)
        else:
            rows = list(run(args))
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
