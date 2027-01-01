"""Check whether two cross-library targets even accept the observed call shape."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from dart_imports import errors

SOURCE = Path(__file__).resolve().parents[1] / "tests/fixtures/dart/receiver"


def check(dart, pinned):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "probe"
        shutil.copytree(SOURCE, root)
        env = dict(os.environ, HOME=str(base), DART_SUPPRESS_ANALYTICS="true")
        path = root / "check.dart"
        caller = path.read_text()
        target = (root / "target.dart").read_text()
        for file, line, token, body in [
            ("TortureInitializers", 12, "ref.read(apiProvider)", caller),
            ("TortureReadsTypes", 45, "int read(Holder h, Report r)", target),
            ("TortureVrefDart", 37, "util.helper(1)", caller),
            ("TorturePartOfName", 10, "void helper()", target),
        ]:
            text = (pinned / (file + ".dart")).read_text().splitlines()[line - 1]
            if text.count(token) != 1 or body.count(token) != 1:
                raise ValueError(f"source mismatch {file}:{line}")
        failures = errors(dart, root, env)
        if sorted(failures) != [("check.dart", 2, 75, "NOT_ENOUGH_POSITIONAL_ARGUMENTS"),
                               ("check.dart", 3, 30, "EXTRA_POSITIONAL_ARGUMENTS")]:
            raise ValueError(f"unexpected diagnostics: {failures}")
        path.write_text(caller.replace("read(apiProvider)", "read(apiProvider, util.Report())")
                        .replace("helper(1)", "helper()"))
        sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
        print(json.dumps(dict(incompatible=failures, corrected="accepted")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dart", required=True, type=Path)
    parser.add_argument("--pinned", required=True, type=Path)
    args = parser.parse_args()
    check(args.dart.resolve(), args.pinned)
