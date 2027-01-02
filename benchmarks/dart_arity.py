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


def check(dart, pinned, args):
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
        if args.bin_dir:
            compare(base, root, args)


def compare(base, positive, args):
    from collections import Counter
    from competitive import PINS
    from dart_values import digest, read
    from language_cells import indexed

    worker = args.bin_dir.resolve()
    commands = {"bloodgraph": [worker / "bloodgraph"]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(pins=PINS, worker=digest(worker / "bloodgraph-worker"))))
    ok = True
    for case, fixture in [("incompatible", SOURCE), ("valid", positive)]:
        expected = Counter()
        if case == "valid":
            expected["calls", "check.dart", "function", 2, 2, "target.dart", "method", 3] = 1
            expected["calls", "check.dart", "function", 3, 3, "target.dart", "function", 5] = 1
        manifest = {f.name: digest(f) for f in fixture.glob("*.dart")}
        print(json.dumps(dict(case=case, files=manifest)))
        for label, cmd in commands.items():
            with indexed(label, cmd, fixture, base / (case + label)) as (db, native):
                actual = read(db, native, set(manifest))
            # The positive probe constructs a Report as its second argument.
            # Report class edges separately, not as calls to the tested methods.
            calls = Counter({k: v for k, v in actual.items() if k[0] == "calls"})
            classes = Counter({k: v for k, v in calls.items() if k[6] == "class"})
            calls -= classes
            print(json.dumps(dict(engine=label, case=case, matched=sum((expected & calls).values()),
                                  missing=sorted((expected - calls).elements()),
                                  extra=sorted((calls - expected).elements()),
                                  class_calls=sorted(classes.elements()))))
            if native and calls != expected:
                ok = False
    if not ok:
        raise SystemExit("Dart parameter receiver mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dart", required=True, type=Path)
    parser.add_argument("--pinned", required=True, type=Path)
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--builds", type=Path)
    parser.add_argument("--node")
    args = parser.parse_args()
    if args.bin_dir and not (args.builds and args.node):
        parser.error("--bin-dir also requires --builds and --node")
    check(args.dart.resolve(), args.pinned, args)
