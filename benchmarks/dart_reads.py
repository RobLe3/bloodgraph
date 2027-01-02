"""Compare static fields, declared getters and method values on exact Dart sites."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from dart_imports import errors
from dart_values import digest, read
from language_cells import indexed

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/dart/reads"
# Declaration, name, and (use line, member column, qualifier line, relationship).
# Moving the member to another line must not move the class token.
SITES = [
    (2, "instance", [(8, 23, 8, "references"), (9, 38, 9, "references"),
                     (17, 6, 16, "references")]),
    (3, "limit", [(11, 24, 11, "references"), (11, 39, 11, "references")]),
    (4, "shared", [(10, 23, 10, "calls"), (19, 24, 19, "calls")]),
    (5, "run", [(12, 35, 12, "references"), (15, 24, 15, "calls")]),
]


def analyze(dart, base):
    root, home = base / "analyzer", base / "home"
    home.mkdir()
    shutil.copytree(FIXTURE, root)
    env = dict(os.environ, HOME=str(home), DART_SUPPRESS_ANALYTICS="true")
    sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
    path = root / "reads.dart"
    src = path.read_text()
    for decl, name, positions in SITES:
        lines = src.splitlines(keepends=True)
        lines[decl-1] = lines[decl-1].replace(name, "hidden", 1)
        path.write_text("".join(lines))
        diagnostics = errors(dart, root, env)
        path.write_text(src)
        wanted = [(path.name, n, c, "UNDEFINED_METHOD" if n == 15 else "UNDEFINED_GETTER")
                  for n, c, _, _ in positions]
        if sorted(diagnostics) != sorted(wanted):
            raise ValueError(f"unexpected diagnostics for {name}: {diagnostics}")
        print(json.dumps(dict(declaration=name, diagnostics=diagnostics)))


def verify_members(dart, base, pinned):
    root, home = base / "additional", base / "home"
    root.mkdir()
    env = dict(os.environ, HOME=str(home), DART_SUPPRESS_ANALYTICS="true")
    for name in ("caps.dart", "nested.dart"):
        shutil.copyfile(FIXTURE.parent / name, root / name)
    sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
    for name, line, field, expected in [
        ("caps", 2, "LIMIT", [(3, 23, "UNDEFINED_IDENTIFIER"), (5, 22, "UNDEFINED_GETTER"),
                             (5, 37, "UNDEFINED_GETTER")]),
        ("nested", 2, "size", [(7, 21, "UNDEFINED_GETTER")]),
        ("nested", 3, "age", [(7, 10, "RETURN_OF_INVALID_TYPE"), (7, 35, "UNDEFINED_METHOD")]),
        ("TortureCommentChains", 7, "instance", [(24, 6, "UNDEFINED_GETTER"),
                                                 (64, 10, "UNDEFINED_GETTER"),
                                                 (67, 38, "UNDEFINED_GETTER"),
                                                 (75, 12, "RETURN_OF_INVALID_TYPE")]),
        ("TortureDoubleWalk", 61, "retries", [(65, 11, "UNDEFINED_GETTER")]),
        ("TortureVrefDart", 9, "COL_LIMIT", [(13, 15, "UNDEFINED_GETTER")]),
        ("TortureReadsTypes", 78, "instance", [(87, 20, "UNDEFINED_GETTER"),
                                               (92, 10, "UNDEFINED_GETTER")]),
    ]:
        path = root / (name + ".dart")
        # The pinned fragments contain unrelated errors. Check the exact
        # diagnostic delta in isolation; never change a reference checkout.
        imported = name.startswith("Torture")
        before = set()
        if imported:
            shutil.copyfile(pinned / path.name, path)
            before = set(errors(dart, root, env))
        original = path.read_text()
        lines = original.splitlines(keepends=True)
        lines[line-1] = lines[line-1].replace(field, "hidden", 1)
        path.write_text("".join(lines))
        after = set(errors(dart, root, env))
        path.write_text(original)
        if before - after or sorted(after - before) != [(path.name, *item) for item in expected]:
            raise ValueError(f"{name}: removed {before - after}, added {after - before}")
        print(json.dumps(dict(source=path.name, sha256=digest(path), line=line, field=field,
                              diagnostics=sorted(after - before))))
        if imported:
            path.unlink()


def run(args):
    binary = args.bin_dir.resolve() / "bloodgraph"
    commands = {"bloodgraph": [binary]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    manifest = {f.name: digest(f) for f in sorted(FIXTURE.glob("*.dart"))}
    print(json.dumps(dict(files=manifest, pins=PINS, dart=digest(args.dart),
                          worker=digest(binary.parent / "bloodgraph-worker"))))
    owners = {16: "constant", 19: "method"}
    expected = Counter()
    for decl, _, sites in SITES:
        for line, _, start, relation in sites:
            owner = ("reads.dart", owners.get(start, "function"), start)
            target = "constant" if decl in (2, 3) else "method"
            expected[relation, *owner, line, "reads.dart", target, decl] += 1
            expected["references", *owner, start, "reads.dart", "class", 1] += 1
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        analyze(args.dart.resolve(), base)
        verify_members(args.dart.resolve(), base, args.builds / "development/__tests__/fixtures/kernel-parity")
        for label, cmd in commands.items():
            with indexed(label, cmd, FIXTURE, base / label) as (db, native):
                actual = read(db, native, set(manifest))
            matched = Counter(edge[0] for edge in (actual & expected).elements())
            print(json.dumps(dict(engine=label, matched=matched,
                                  extra=sorted((actual - expected).elements()),
                                  missing=sorted((expected - actual).elements()))))
            if native:
                correct = actual == expected
    if not correct:
        raise SystemExit("Dart class member call or reference mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bin-dir", "builds", "dart"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
