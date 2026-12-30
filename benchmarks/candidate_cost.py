"""Measure the cost of a candidate change. This is not a CodeGraph comparison."""

from argparse import ArgumentParser
import csv
from hashlib import sha256
from math import isfinite
from pathlib import Path
from statistics import median
import sys

from cold_scope import measure, THRESHOLDS
from m1 import ROOT, PROJECTS, check_inputs
from score import paired


def identity(folder):
    return tuple(
        sha256((folder / name).read_bytes()).hexdigest()
        for name in ("bloodgraph", "bloodgraph-worker")
    )


def compare(source, project, folders):
    spec = check_inputs(source)[project]
    before = [identity(f) for f in folders]
    if before[0] == before[1]:
        raise ValueError("identical binaries")
    rows = [[], []]
    for trial in range(10):
        for i in (0, 1) if trial % 2 == 0 else (1, 0):
            obs = measure(
                [str(folders[i] / "bloodgraph")], "bloodgraph", source / project, spec
            )
            if any(
                obs[k]
                for k in ("missing", "unexpected", "definition_misses", "incomplete")
            ):
                raise ValueError("ineligible manifest, declaration or diagnostic")
            for key in THRESHOLDS:
                value = obs[key]
                if type(value) not in (int, float) or not isfinite(value) or value <= 0:
                    raise ValueError(f"invalid {key} in trial {trial}")
            rows[i].append(obs)
    if before != [identity(f) for f in folders]:
        raise ValueError("build changed during comparison")
    for group in rows:
        if len({r["calls"] for r in group}) != 1:
            raise ValueError("call counts changed within one version")
    for metric in THRESHOLDS:
        a, b = ([r[metric] for r in group] for group in rows)
        low, high = paired(a, b)
        yield dict(
            project=project,
            pairs=len(a),
            metric=metric,
            previous=median(a),
            candidate=median(b),
            ratio=median(b) / median(a),
            low=low,
            high=high,
            previous_calls=rows[0][0]["calls"],
            candidate_calls=rows[1][0]["calls"],
            previous_min=min(a),
            previous_max=max(a),
            candidate_min=min(b),
            candidate_max=max(b),
        )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "dist")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--project", required=True, choices=tuple(PROJECTS))
    args = parser.parse_args()
    cells = list(
        compare(
            args.source,
            args.project,
            [args.previous.resolve(), args.candidate.resolve()],
        )
    )
    writer = csv.DictWriter(sys.stdout, fieldnames=list(cells[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(cells)
