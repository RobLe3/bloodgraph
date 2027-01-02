"""Run the nine strict edit cells serially. Keep local evidence for failed runs."""

import argparse
from pathlib import Path
import subprocess as sp
import sys
from tempfile import mkdtemp

from m1 import ROOT, PROJECTS


def main():
    from timing_guard import exclusive

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--source", type=Path, help="frozen input from the portable kit")
    parser.add_argument("--evidence", type=Path, help="new directory for the nine raw logs")
    args = parser.parse_args()
    with exclusive(args.source.resolve().parent if args.source else ROOT):
        return measure(args)


def measure(args):
    binaries = ["--bin-dir", str(args.bin_dir.resolve())]
    if args.evidence:
        evidence = args.evidence.resolve()
        evidence.mkdir()
    else:
        (ROOT / ".build").mkdir(exist_ok=True)
        evidence = Path(mkdtemp(prefix="edit-matrix-", dir=ROOT / ".build"))
    print("Local evidence:", evidence, file=sys.stderr, flush=True)
    logs = []
    for runner, clients in (("dense", 8), ("edits", 1), ("edits", 8)):
        for project in PROJECTS:
            log = evidence / f"{project}-{runner}-{clients}.jsonl"
            cmd = [
                sys.executable,
                "-B",
                ROOT / "benchmarks" / f"{runner}.py",
                *binaries,
                "--project",
                project,
                "--clients",
                str(clients),
            ]
            if args.source:
                cmd.extend(["--source", str(args.source.resolve())])
            if runner == "edits":
                cmd.extend(["--fresh", "--linked"])
            print(log.name, file=sys.stderr, flush=True)
            with log.open("x") as out:
                sp.run(cmd, stdout=out, check=True)
            logs.append(log)
    return sp.call(
        [
            sys.executable,
            "-B",
            ROOT / "benchmarks/edit_score.py",
            "--percentiles",
            *binaries,
            *logs,
        ]
    )


if __name__ == "__main__":
    sys.exit(main())
