"""Run the nine strict edit cells serially. Keep local evidence for failed runs."""

import argparse
from pathlib import Path
import subprocess as sp
import sys
from tempfile import mkdtemp

from m1 import ROOT, PROJECTS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    binaries = ["--bin-dir", str(args.bin_dir.resolve())]
    folder = ROOT / ".build"
    folder.mkdir(exist_ok=True)
    evidence = Path(mkdtemp(prefix="edit-matrix-", dir=folder))
    print("Local evidence:", evidence, file=sys.stderr, flush=True)
    logs = []
    for runner, clients in (("dense", 8), ("edits", 1), ("edits", 8)):
        for project in PROJECTS:
            log = evidence / f"{project}-{runner}-{clients}.jsonl"
            cmd = [
                sys.executable,
                ROOT / "benchmarks" / f"{runner}.py",
                *binaries,
                "--project",
                project,
                "--clients",
                str(clients),
            ]
            if runner == "edits":
                cmd.extend(["--fresh", "--linked"])
            print(log.name, file=sys.stderr, flush=True)
            with log.open("x") as out:
                sp.run(cmd, stdout=out, check=True)
            logs.append(log)
    return sp.call(
        [
            sys.executable,
            ROOT / "benchmarks/edit_score.py",
            "--percentiles",
            *binaries,
            *logs,
        ]
    )


if __name__ == "__main__":
    from timing_guard import exclusive

    with exclusive(ROOT):
        sys.exit(main())
