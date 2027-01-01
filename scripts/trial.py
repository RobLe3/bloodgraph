"""Run a trusted diagnostic with separate ephemeral and retained directories."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory, mkdtemp

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MIN_GIB = 5


def run(root, command, *, min_free_gib=DEFAULT_MIN_GIB):
    build = root / ".build"
    trials = build / "trials"
    if trials.resolve() != trials:
        raise ValueError("refusing a redirected trial directory")
    if min_free_gib < 1:
        raise ValueError("minimum free space must be at least one GiB")
    volume = next(p for p in (trials, build, root) if p.exists())
    free = shutil.disk_usage(volume).free
    if free < (min_free_gib << 30):
        raise ValueError(f"{free / 2**30:.2f} GiB free space; need {min_free_gib} GiB "
                         "before starting. Preview cache cleanup with make storage.")
    trials.mkdir(parents=True, exist_ok=True)
    evidence = Path(mkdtemp(prefix="run-", dir=trials))
    print(f"Evidence: {evidence}", flush=True)
    # Never infer a scratch path from user input or search for older directories.
    with TemporaryDirectory(prefix="scratch-", dir=trials) as scratch:
        env = dict(os.environ, BG_SCRATCH=scratch, BG_EVIDENCE=str(evidence),
                   TMPDIR=scratch, TEMP=scratch, TMP=scratch,
                   CARGO_TARGET_DIR=str(Path(scratch) / "target"))
        result = subprocess.run(command, cwd=root, env=env)
        return result.returncode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--min-free-gib", type=int, default=DEFAULT_MIN_GIB,
                        help="required free GiB before starting (default: %(default)s)")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("provide a trusted command after --")
    try:
        raise SystemExit(run(ROOT, command, min_free_gib=args.min_free_gib))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Trial stopped: {error}\n")
