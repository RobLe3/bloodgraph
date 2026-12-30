"""Alternate matched high fan-in edits across two live eight-client builds."""

from argparse import ArgumentParser, Namespace
from contextlib import ExitStack, closing
import csv
import json
from math import isfinite
from pathlib import Path
from statistics import median
import sys
from tempfile import mkdtemp

from candidate_cost import identity
from dense import measurements
from edit_score import audit
from m1 import ROOT, PROJECTS, cpu
from score import paired, percentile


def cpu_sampler(build):
    # Persistent clients aren't counted by RUSAGE_CHILDREN until reaped.
    # Include their workers and the reaped one-shot callees check.
    import psutil

    processes = None

    def sample():
        nonlocal processes
        if processes is None:
            processes = [
                p
                for p in psutil.Process().children(recursive=True)
                if Path(p.exe()).parent.resolve() == build
            ]
            if sorted(Path(p.exe()).name for p in processes) != (
                ["bloodgraph"] * 8 + ["bloodgraph-worker"] * 8
            ):
                raise ValueError("unexpected live client tree")
        total = cpu()
        for p in processes:
            if not p.is_running():
                raise ValueError("client or worker replaced")
            times = p.cpu_times()
            total += 1000 * (times.user + times.system)
        return total

    return sample


def compare(records, hashes):
    a, b = records
    if hashes[0] == hashes[1]:
        raise ValueError("identical binaries")
    for run, fingerprint in zip(records, hashes, strict=True):
        binaries = dict(
            zip(("bloodgraph", "bloodgraph-worker"), fingerprint, strict=True)
        )
        audit(run, binaries)
        for e in run[1:-1]:
            if e["alive"] is not True or e["correct"] is not True:
                raise ValueError("wrong or stale answer")
            if not isfinite(e["cpu_ms"]) or e["cpu_ms"] <= 0:
                raise ValueError("invalid CPU")
    header = a[0]
    if (
        not header.get("path")
        or "importers" not in header
        or dict(header, binaries=b[0]["binaries"]) != b[0]
    ):
        raise ValueError("unmatched workload")
    for action in ("add", "rename", "remove"):
        sides = [[e for e in run[1:-1] if e["action"] == action] for run in records]
        for metric in ("wall_ms", "cpu_ms"):
            old, new = ([e[metric] for e in group] for group in sides)
            low, high = paired(old, new)
            yield dict(
                project=header["project"],
                clients=header["clients"],
                action=action,
                metric=metric,
                pairs=len(new),
                previous=median(old),
                candidate=median(new),
                ratio=median(new) / median(old),
                low=low,
                high=high,
                previous_p95=percentile(old, 95),
                candidate_p95=percentile(new, 95),
                previous_passed=sum(e["passed"] for e in sides[0]),
                candidate_passed=sum(e["passed"] for e in sides[1]),
            )


def order(i):
    return (0, 1) if i % 2 == 0 else (1, 0)


def run(args):
    builds = [args.previous.resolve(), args.candidate.resolve()]
    hashes = [identity(build) for build in builds]
    if hashes[0] == hashes[1]:
        raise ValueError("identical binaries")
    folder = ROOT / ".build"
    folder.mkdir(exist_ok=True)
    evidence = Path(mkdtemp(prefix="paired-fresh-", dir=folder))
    print("Local evidence:", evidence, file=sys.stderr, flush=True)
    records = [[], []]
    with ExitStack() as stack:
        streams = []
        logs = []
        for i, build in enumerate(builds):
            spec = Namespace(
                source=args.source,
                project=args.project,
                bin_dir=build,
                clients=8,
                cycles=10,
            )
            streams.append(
                stack.enter_context(closing(measurements(spec, cpu_sampler(build))))
            )
            logs.append(stack.enter_context((evidence / f"{i}.jsonl").open("x")))

        def advance(i):
            event = next(streams[i])
            print(json.dumps(event), file=logs[i], flush=True)
            records[i].append(event)

        for i in (0, 1):
            advance(i)
        for step in range(30):
            for i in order(step):
                advance(i)
        for i in (0, 1):
            advance(i)
            if next(streams[i], None) is not None:
                raise ValueError("extra events")
    if hashes != [identity(build) for build in builds]:
        raise ValueError("binary drift")
    return list(compare(records, hashes))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "dist")
    parser.add_argument("--project", choices=tuple(PROJECTS), required=True)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    rows = run(parser.parse_args())
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if any(row["candidate_passed"] != row["pairs"] for row in rows):
        sys.exit("candidate missed edit deadline")
