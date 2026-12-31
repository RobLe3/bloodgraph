"""Alternate two frozen Bloodgraph pairs on an already measured cold workload."""

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import sys

from cold_scope import ROOT, THRESHOLDS, analyze, check_inputs, measure, read


def candidate(folder, log):
    rows = read(log)
    list(analyze(rows))
    header = rows[0]
    for name in ("bloodgraph", "worker"):
        path = folder / ("bloodgraph" if name == "bloodgraph" else "bloodgraph-worker")
        if sha256(path.read_bytes()).hexdigest() != header["binaries"][name]:
            raise ValueError(f"{name} does not match the recorded run")
    calls = next(row["calls"] for row in rows[1:] if row["engine"] == "bloodgraph")
    return (
        header["project"],
        header["revision"],
        calls,
        str(folder.resolve() / "bloodgraph"),
    )


def replay(before, after, source):
    if before[0] != after[0] or before[1] == after[1]:
        raise ValueError("need distinct revisions of the same workload")
    project = before[0]
    manifest = check_inputs(source)[project]
    for trial in range(10):
        pair = [before, after] if trial % 2 == 0 else [after, before]
        for position, (_, revision, calls, cmd) in enumerate(pair):
            r = measure([cmd], "bloodgraph", source / project, manifest)
            if r["calls"] != calls or any(
                type(r[k]) is not int or r[k] != 0
                for k in ("missing", "unexpected", "definition_misses", "incomplete")
            ):
                raise ValueError("coverage changed")
            yield [
                project,
                trial,
                position,
                revision[:12],
                calls,
                *(r[k] for k in THRESHOLDS),
            ]
    check_inputs(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("before", "after"):
        parser.add_argument(
            "--" + name,
            type=Path,
            nargs=2,
            metavar=("BIN_DIR", "COLD_LOG"),
            required=True,
        )
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    args = parser.parse_args()

    def builds():
        return candidate(*args.before), candidate(*args.after)

    pair = builds()
    result = list(replay(*pair, args.source))
    if builds() != pair:
        raise ValueError("build identity changed during replay")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["project", "trial", "position", "revision", "calls", *THRESHOLDS])
    writer.writerows(result)


if __name__ == "__main__":
    main()
