"""Validate the complete M2 edit matrix before reporting sanitized timing cells."""

from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path
from statistics import median
import sys

from m1 import MANIFEST, ROOT, PROJECTS
from score import percentile


PHASES = ("write_ms", "live_ms", "dependency_ms")


def check_phases(row, clients):
    phases = [row.get(k) for k in PHASES]
    samples = row.get("client_ms")
    if (
        not isinstance(samples, list)
        or len(samples) != clients
        or not all(
            type(t) in (float, int) and isfinite(t) and t > 0 for t in phases + samples
        )
        or max(samples) > row["live_ms"]
        or not isclose(sum(phases), row["wall_ms"], abs_tol=1e-6)
    ):
        raise ValueError("invalid dense edit phase measurements")


def audit(rows, binaries, *, percentiles=False):
    header, *body, end = rows
    project, clients = header["project"], header["clients"]
    dense = "importers" in header
    expected = (
        [binaries[name] for name in ("bloodgraph", "bloodgraph-worker")]
        if dense
        else binaries
    )
    if (
        header["event"] != "start"
        or end != {"event": "complete"}
        or header["manifest"] != MANIFEST
        or project not in PROJECTS
        or header["binaries"] != expected
        or len(body) != 30
        or clients not in (1, 8)
    ):
        raise ValueError("wrong binary, input or incomplete edit sequence")
    if dense:
        if header["importers"] < 1 or header["cycles"] != 10 or clients != 8:
            raise ValueError("missing high fan-in controls")
    elif header["linked"] is not True:
        raise ValueError("unlinked workload")
    elapsed = []
    passed = 0
    phased = dense and any(key in r for r in body for key in (*PHASES, "client_ms"))
    for i, r in enumerate(body):
        cycle, step = divmod(i, 3)
        action = ("add", "rename", "remove" if dense else "delete")[step]
        if (
            r["event"] != ("edit" if dense else "fresh_read")
            or r["cycle"] != cycle
            or r["action"] != action
        ):
            raise ValueError("changed edit order")
        if dense:
            if phased:
                check_phases(r, clients)
            if r["rebuild"] is not (True if cycle == 0 else None):
                raise ValueError("missing or divergent rebuild")
        else:
            items = ([["before.ts", 1]], [["after.ts", 1]], [])[step]
            if (
                r["clients"] != clients
                or r["engine"] != "bloodgraph"
                or r["refresh_ms"] is not None
                or r["items"] != (items if clients == 1 else [items] * clients)
            ):
                raise ValueError(
                    "changed clients, unexpected refresh or wrong location"
                )
        t = r["wall_ms"]
        if not isfinite(t) or t <= 0:
            raise ValueError("invalid elapsed time")
        success = r["alive"] is True and r["correct"] is True and t <= 2000
        if r["passed"] is not success:
            raise ValueError("inconsistent status")
        elapsed.append(t)
        passed += success
    return dict(
        project=project,
        clients=clients,
        workload="dense" if dense else "linked",
        passed=passed,
        edits=len(elapsed),
        rebuilds=3 if dense else 0,
        median_ms=round(median(elapsed), 3),
        **(
            {
                "p95_ms": round(percentile(elapsed, 95), 3),
                "p99_ms": round(percentile(elapsed, 99), 3),
            }
            if percentiles
            else {}
        ),
        max_ms=round(max(elapsed), 3),
    )


def matrix(cells):
    expected = {
        (project, clients, workload)
        for project in PROJECTS
        for clients, workload in [(1, "linked"), (8, "linked"), (8, "dense")]
    }
    if (
        len(cells) != len(expected)
        or {(c["project"], c["clients"], c["workload"]) for c in cells} != expected
    ):
        raise ValueError("missing or duplicate edit run")
    return all(c["passed"] == 30 for c in cells)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--percentiles", action="store_true")
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args()
    binaries = {
        name: sha256((args.bin_dir / name).read_bytes()).hexdigest()
        for name in ("bloodgraph", "bloodgraph-worker")
    }
    cells = []
    for file in args.logs:
        with file.open() as stream:
            cells.append(
                audit(
                    list(map(json.loads, stream)),
                    binaries,
                    percentiles=args.percentiles,
                )
            )
    passed = matrix(cells)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(cells[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(cells)
    if not passed:
        sys.exit("edit gate failed")
