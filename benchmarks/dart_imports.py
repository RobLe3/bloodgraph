"""Audit Dart library calls by occurrence against a typed source fixture."""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/dart/imports"
# Typed targets have different signatures: math.calc(int) and words.calc(String).
SITES = [
    ("direct", "run", 2, "math", "calc"), ("direct", "run", 2, "math", "calc"),
    ("prefix", "number", 3, "math", "calc"), ("prefix", "text", 4, "words", "calc"),
    ("show", "text", 3, "words", "calc"), ("show", "number", 4, "math", "square"),
    ("hide", "number", 2, "math", "square"), ("indirect", "number", 3, "math", "square"),
    ("indirect", "linked", 4, "math", "calc"), ("shadow", "helper", 4, "math", "square"),
    ("retarget", "text", 3, "words", "calc"),
]
DENIED = {("ambiguous.dart", 3, "AMBIGUOUS_IMPORT"), ("hide.dart", 3, "UNDEFINED_FUNCTION"),
          ("private.dart", 2, "UNDEFINED_FUNCTION"), ("missing.dart", 1, "UNDEFINED_FUNCTION")}


def errors(dart, root, env):
    run = sp.run([dart, "analyze", "--format=machine", "."], cwd=root,
                 env=env, text=True, capture_output=True, timeout=30)
    found = []
    for line in run.stdout.splitlines():
        if line.startswith("ERROR|"):
            _, _, kind, path, number, column, *_ = line.split("|")
            found.append((Path(path).relative_to(root).as_posix(), int(number), int(column), kind))
    if run.returncode != 3 or not found or len(set(found)) != len(found):
        raise ValueError(f"unexpected Dart diagnostics: {run.stdout} {run.stderr}")
    return found


def analyze(dart, root, env):
    original = errors(dart, root, env)
    if Counter((Path(f).name, n, k) for f, n, _, k in original) != Counter(DENIED):
        raise ValueError(f"unexpected Dart diagnostics: {original}")
    print(json.dumps(dict(dart=sp.check_output([dart, "--version"], env=env, text=True).strip(),
                          expected_errors=sorted(original))))
    # Analyze each declaration change independently. Exclude only the
    # already ambiguous file: the analyzer can report secondary arity
    # errors on a provisional candidate even while rejecting the binding.
    (root / "src/ambiguous.dart").unlink()
    stable = {e for e in original if e[0] != "src/ambiguous.dart"}
    for library, name in sorted({(lib, name) for _, _, _, lib, name in SITES}):
        file = root / "api" / (library + ".dart")
        before = file.read_text()
        key = name + "("
        if before.count(key) != 1:
            raise ValueError(f"ambiguous declaration {name}")
        end = before.index(")", before.index(key))
        file.write_text(before[:end] + ", int sentinel" + before[end:])
        try:
            changed = set(errors(dart, root, env))
        finally:
            file.write_text(before)
        added = changed - stable
        wanted = Counter((f"src/{s}.dart", n, "NOT_ENOUGH_POSITIONAL_ARGUMENTS")
                         for s, _, n, lib, fn in SITES if (lib, fn) == (library, name))
        if not stable <= changed or Counter((f, n, k) for f, n, _, k in added) != wanted:
            raise ValueError(f"unexpected binding response for {library}.{name}: {changed}")
        print(json.dumps(dict(library=library, function=name, affected=sorted(added))))


def observe(cmd, bg, root, env):
    args = ["index"] if bg else ["init", "--local-only", "-y", "."]
    sp.run(cmd + args, cwd=root, env=env, capture_output=True, check=True, timeout=30)
    path = root / (".bloodgraph/index.sqlite" if bg else ".codegraph/codegraph.db")
    wal = Path(str(path) + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ValueError("uncheckpointed index")
    with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
        table, file, src, dst = (("symbols", "path", "src", "dst") if bg else
                                 ("nodes", "file_path", "source", "target"))
        paths = {r[0] for r in db.execute(f"SELECT DISTINCT {file} FROM {table}")}
        if paths != {str(p.relative_to(FIXTURE)) for p in FIXTURE.rglob("*.dart")}:
            raise ValueError(f"unexpected file coverage: {paths}")
        return Counter(db.execute(f"""SELECT a.{file},a.name,e.line,b.{file},b.name FROM edges e
            JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
            WHERE e.kind='calls' AND a.{file}!=b.{file}"""))


def main(args):
    binary = args.bin_dir.resolve() / "bloodgraph"
    commands = {"bloodgraph": [binary]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    manifest = {str(p.relative_to(FIXTURE)): sha256(p.read_bytes()).hexdigest()
                for p in sorted(FIXTURE.rglob("*.dart"))}
    print(json.dumps(dict(files=manifest, pins=PINS,
                          worker=sha256((binary.parent / "bloodgraph-worker").read_bytes()).hexdigest())))
    expected = Counter((f"src/{s}.dart", fn, line, f"api/{t}.dart", name)
                       for s, fn, line, t, name in SITES)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        for label in ["analyzer", *commands]:
            root = base / label
            home = base / (label + "-home")
            home.mkdir()
            shutil.copytree(FIXTURE, root)
            env = dict(os.environ, HOME=str(home), CODEGRAPH_NO_DOWNLOAD="1",
                       CODEGRAPH_NO_DAEMON="1", CODEGRAPH_NO_UPDATE_CHECK="1",
                       CODEGRAPH_NO_WATCH="1", CODEGRAPH_TELEMETRY="0", DART_SUPPRESS_ANALYTICS="true")
            if label == "analyzer":
                analyze(args.dart.resolve(), root, env)
                continue
            actual = observe(commands[label], label == "bloodgraph", root, env)
            print(json.dumps(dict(engine=label, matched=sum((actual & expected).values()),
                                  expected=sorted(expected.elements()), observed=sorted(actual.elements()),
                                  missing=sorted((expected-actual).elements()),
                                  extra=sorted((actual-expected).elements()))))
            if label == "bloodgraph":
                passed = expected == actual
    if not passed:
        raise SystemExit("Dart cross-library call mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--builds", required=True, type=Path)
    parser.add_argument("--node", required=True)
    parser.add_argument("--dart", required=True, type=Path)
    main(parser.parse_args())
