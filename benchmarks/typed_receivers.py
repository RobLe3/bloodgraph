"""Cross-file typed parameter controls with an equally shaped namesake."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from competitive import PINS
from language_cells import indexed

# Same method spelling and signature, different declared owner and result.
# Site lines and target lines refer to the unmodified files below.
CASES = {
    "java": ("Caller.java", "Types.java",
             "class Caller {\n  int query(Alpha item) { return item.score(); }\n}\n",
             "class Alpha {\n  int score() { return 1; }\n}\n"
             "class Beta {\n  int score() { return 2; }\n}\n", 2, 2, 5),
    "go": ("caller.go", "types.go",
           "package example\nfunc query(item Alpha) int { return item.score() }\n",
           "package example\ntype Alpha struct{}\nfunc (a Alpha) score() int { return 1 }\n"
           "type Beta struct{}\nfunc (b Beta) score() int { return 2 }\n", 2, 3, 5),
    "rs": ("lib.rs", "types.rs",
           "mod types;\npub fn query(item: types::Alpha) -> i32 { item.score() }\n",
           "pub struct Alpha;\nimpl Alpha {\n pub fn score(&self) -> i32 { 1 }\n}\n"
           "pub struct Beta;\nimpl Beta {\n pub fn score(&self) -> i32 { 2 }\n}\n", 2, 3, 7),
    "swift": ("Caller.swift", "Types.swift",
              "func query(_ item: Alpha) -> Int {\n  return item.score()\n}\n",
              "struct Alpha {\n  func score() -> Int { 1 }\n}\n"
              "struct Beta {\n  func score() -> Int { 2 }\n}\n", 2, 2, 5),
    "dart": ("caller.dart", "types.dart",
             "import 'types.dart' as t;\nint query(t.Alpha item) => item.score();\n",
             "class Alpha {\n  int score() => 1;\n}\n"
             "class Beta {\n  int score() => 2;\n}\n", 2, 2, 5),
}


def compiler(ext, entry, types, dart, tmp):
    return {
        "java": ["javac", "-proc:none", "-d", tmp, entry, types],
        "go": ["go", "tool", "compile", "-o", tmp / "api.o", entry, types],
        "rs": ["rustc", "--edition=2021", "--crate-type=lib", "--emit=metadata",
               "-o", tmp / "api.rmeta", entry],
        "swift": ["swiftc", "-module-cache-path", tmp / "cache", "-typecheck", entry, types],
        "dart": [dart, "analyze", "--format=machine", "."],
    }[ext]


def verify(ext, tree, tmp, dart, line):
    entry, types, _, source, *_ = CASES[ext]
    env = dict(os.environ, HOME=str(tmp), GOTOOLCHAIN="local", GOENV="off",
               GOWORK="off", DART_SUPPRESS_ANALYTICS="true")
    cmd = compiler(ext, entry, types, dart, tmp)
    path = tree / types
    for change in (False, True):
        lines = source.splitlines(keepends=True)
        if change:
            lines[line-1] = lines[line-1].replace("score", "absent")
        path.write_text("".join(lines))
        run = sp.run(cmd, cwd=tree, env=env, timeout=30, text=True, capture_output=True)
        log = run.stdout + run.stderr
        print(json.dumps(dict(language=ext, mutation=change, target=line, code=run.returncode,
                              diagnostic=log)), file=sys.stderr)
        location = entry + ("|2|" if ext == "dart" else ":2:")
        if change and (run.returncode <= 0 or "score" not in log or location not in log):
            raise ValueError(f"{ext} did not reject removal on the intended caller")
        if not change and run.returncode:
            raise ValueError(f"{ext} rejected the positive control")
    path.write_text(source)


def run(args):
    commands = {"bloodgraph": [args.bin_dir.resolve() / "bloodgraph"]}
    for pin, sha in PINS.items():
        repo = (args.builds / pin).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != sha:
            raise ValueError(f"wrong {pin} pin")
        commands[pin] = [args.node, repo / "dist/bin/codegraph.js"]
    rows = csv.writer(sys.stdout, lineterminator="\n")
    rows.writerow(["language", "receiver", "engine", "input_sha256", "target", "actual", "exact"])
    for ext, (entry, types, caller, source, site, first, second) in CASES.items():
        for receiver, target in [("Alpha", first), ("Beta", second)]:
            with TemporaryDirectory() as work:
                tmp = Path(work).resolve()
                tree = tmp / "src"
                tree.mkdir()
                (tree / entry).write_text(caller.replace("Alpha", receiver))
                verify(ext, tree, tmp, args.dart.resolve(), target)
                sha = hashlib.sha256((tree / entry).read_bytes() + b"\0" + (tree / types).read_bytes()).hexdigest()
                for label, cmd in commands.items():
                    with indexed(label, cmd, tree, tmp / label) as (db, bg):
                        nodes = {i: (path, name, line) for i, path, name, line in db.execute(
                            "SELECT id,path,name,start FROM symbols" if bg else
                            "SELECT id,file_path,name,start_line FROM nodes")}
                        if (sum(n[:2] == (entry, "query") for n in nodes.values()) != 1
                                or sorted(n[2] for n in nodes.values() if n[:2] == (types, "score"))
                                != [first, second]):
                            raise ValueError(f"{label} {ext}: incomplete or duplicate declarations")
                        calls = db.execute("SELECT src,dst,line FROM edges WHERE kind='calls'" if bg else
                                           "SELECT source,target,line FROM edges WHERE kind='calls'")
                        actual = sorted([nodes[y] for x, y, n in calls
                                         if nodes[x][:2] == (entry, "query") and n == site])
                        if {r[0] for r in nodes.values()} != {entry, types}:
                            raise ValueError("coverage mismatch")
                        print(json.dumps(dict(language=ext, receiver=receiver, engine=label,
                                              symbols=[r for r in nodes.values() if r[1] in ("query", "score")],
                                              actual=actual)), file=sys.stderr)
                        rows.writerow([ext, receiver, label, sha, target, json.dumps(actual),
                                       int(actual == [(types, "score", target)])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bin-dir", "builds", "dart"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
