"""Measure Dart function values separately from invocations and file-level duplicates."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from dart_imports import errors
from language_cells import indexed

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/dart/values"
# Exact owner declaration, use line and destination declaration.
VALUES = [(4, 4, 1), (5, 5, 1), (5, 5, 1), (5, 5, 2),
          (6, 6, 2), (7, 8, 1), (7, 8, 2), (7, 9, 1)]
CALLS = [(7, 8, 3), (7, 9, 3), (11, 12, 3), (14, 16, 3), (19, 19, 18)]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(dart, base):
    root = base / "analyzer"
    shutil.copytree(FIXTURE, root)
    home = base / "home"
    home.mkdir()
    env = dict(os.environ, HOME=str(home), DART_SUPPRESS_ANALYTICS="true")
    sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
    path = root / "values.dart"
    original = path.read_text()
    for line, name in [(1, "click"), (2, "other")]:
        path.write_text(original.replace("void " + name + "()", "void absent()", 1))
        diagnostics = errors(dart, root, env)
        wanted = Counter(("values.dart", n, "UNDEFINED_IDENTIFIER")
                         for _, n, target in VALUES if target == line)
        if Counter((f, n, k) for f, n, _, k in diagnostics) != wanted:
            raise ValueError(f"unverified {name} sites: {diagnostics}")
        for _, n, col, _ in diagnostics:
            if not original.splitlines()[n - 1][col - 1:].startswith(name):
                raise ValueError(f"wrong token at {n}:{col}")
        print(json.dumps(dict(declaration=name, diagnostics=diagnostics)))
    path.write_text(original)
    labels = FIXTURE.parent / "labels.dart"
    copy = root / labels.name
    shutil.copyfile(labels, copy)
    sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
    copy.write_text(labels.read_text().replace("void click()", "void absent()", 1))
    changed = errors(dart, root, env)
    if sorted(changed) != [("labels.dart", 4, 16, "UNDEFINED_IDENTIFIER"),
                           ("labels.dart", 5, 3, "UNDEFINED_FUNCTION")]:
        raise ValueError(f"unexpected label response: {changed}")
    print(json.dumps(dict(labels=digest(labels), diagnostics=changed)))


def read(db, native, expected_files):
    table, path, line, src, dst = (("symbols", "path", "start", "src", "dst") if native else
                                  ("nodes", "file_path", "start_line", "source", "target"))
    files = {f[0] for f in db.execute(f"SELECT DISTINCT {path} FROM {table}")}
    if files != expected_files:
        raise ValueError(f"unexpected files: {files}")
    return Counter(db.execute(f"""SELECT e.kind,a.{path},a.kind,a.{line},e.line,b.{path},b.kind,b.{line}
        FROM edges e JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
        WHERE e.kind IN ('references','calls')"""))


def run(args):
    binary = args.bin_dir.resolve() / "bloodgraph"
    commands = {"bloodgraph": [binary]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(files={f.name: digest(f) for f in sorted(FIXTURE.glob("*.dart"))},
                          pins=PINS, worker=digest(binary.parent / "bloodgraph-worker"),
                          dart=digest(args.dart))))
    expected = Counter((kind, "values.dart", "constant" if source in (4, 5, 6, 19) else "function",
                        source, site, "values.dart", "function", target)
                       for kind, sites in [("references", VALUES), ("calls", CALLS)]
                       for source, site, target in sites)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        analyze(args.dart.resolve(), base)
        for label, cmd in commands.items():
            with indexed(label, cmd, FIXTURE, base / label) as (db, native):
                actual = read(db, native, {"values.dart", "unrelated.dart"})
            matched = Counter(edge[0] for edge in (actual & expected).elements())
            print(json.dumps(dict(engine=label, matched=matched,
                                  extra=sorted((actual - expected).elements()),
                                  missing=sorted((expected - actual).elements()))))
            if native:
                correct = actual == expected
    if not correct:
        raise SystemExit("Dart function values or calls changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bin-dir", "builds", "dart"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
