"""Alternate matched dense or linked edits across two live builds."""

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
from edit_score import PHASES, audit
import edits
from m1 import ROOT, PROJECTS, cpu, check_inputs, MANIFEST
from score import paired, percentile


def cpu_sampler(build, clients=8):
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
                ["bloodgraph"] * clients + ["bloodgraph-worker"] * clients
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
    dense = "importers" in header
    if (dense and not header.get("path")) or dict(
        header, binaries=b[0]["binaries"]
    ) != b[0]:
        raise ValueError("unmatched workload")
    for action in ("add", "rename", "remove" if dense else "delete"):
        sides = [[e for e in run[1:-1] if e["action"] == action] for run in records]
        for metric in ("wall_ms", "cpu_ms"):
            old, new = ([e[metric] for e in group] for group in sides)
            low, high = paired(old, new)
            yield dict(
                project=header["project"],
                clients=header["clients"],
                workload="dense" if dense else "linked",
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


def phases(records):
    """Emit only timing and control fields from an audited dense pair."""
    for step in range(30):
        for position, i in enumerate(order(step), 1):
            event = records[i][step + 1]
            yield dict(
                project=records[i][0]["project"],
                cycle=event["cycle"],
                action=event["action"],
                position=position,
                build=("previous", "candidate")[i],
                passed=event["passed"],
                **{k: round(event[k], 3) for k in ("wall_ms", "cpu_ms", *PHASES)},
                first_client_ms=round(min(event["client_ms"]), 3),
                last_client_ms=round(max(event["client_ms"]), 3),
                index_bytes=event.get("index_bytes"),
                wal_bytes=event.get("wal_bytes"),
            )


def linked_measurements(spec, sample):
    check_inputs(spec.source)
    yield dict(
        event="start",
        project=spec.project,
        linked=True,
        manifest=MANIFEST,
        clients=spec.clients,
        binaries=dict(
            zip(
                ("bloodgraph", "bloodgraph-worker"), identity(spec.bin_dir), strict=True
            )
        ),
    )
    yield from edits.measurements(
        "bloodgraph",
        [spec.bin_dir / "bloodgraph"],
        True,
        spec.clients,
        spec.source / spec.project,
        True,
        sample,
    )
    yield dict(event="complete")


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
                clients=args.clients,
                cycles=10,
            )
            generate = linked_measurements if args.linked else measurements
            streams.append(
                stack.enter_context(
                    closing(generate(spec, cpu_sampler(build, args.clients)))
                )
            )
            logs.append(stack.enter_context((evidence / f"{i}.jsonl").open("x")))

        def advance(i):
            # Score the serialized record, including tuples converted to
            # arrays by the original edit protocol.
            encoded = json.dumps(next(streams[i]))
            print(encoded, file=logs[i], flush=True)
            records[i].append(json.loads(encoded))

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
    result = list(compare(records, hashes))
    if args.phases:
        rows = list(phases(records))
        with args.phases.open("x", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "dist")
    parser.add_argument("--project", choices=tuple(PROJECTS), required=True)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--linked", action="store_true")
    parser.add_argument(
        "--phases", type=Path, help="new CSV for dense per-edit timings"
    )
    parser.add_argument("--clients", type=int, choices=(1, 8), default=8)
    args = parser.parse_args()
    if not args.linked and args.clients != 8:
        parser.error("dense mode requires eight clients")
    if args.phases and args.linked:
        parser.error("phase capture requires dense mode")
    from timing_guard import exclusive

    with exclusive(ROOT):
        rows = run(args)
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        if any(row["candidate_passed"] != row["pairs"] for row in rows):
            sys.exit("candidate missed edit deadline")
