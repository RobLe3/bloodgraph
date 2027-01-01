"""Run a trusted diagnostic with separate ephemeral and retained directories."""
import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory, mkdtemp

ROOT = Path(__file__).resolve().parents[1]


def run(root, command):
    build = root / ".build"
    trials = build / "trials"
    if trials.resolve() != trials:
        raise ValueError("refusing a redirected trial directory")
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
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("provide a trusted command after --")
    raise SystemExit(run(ROOT, command))
