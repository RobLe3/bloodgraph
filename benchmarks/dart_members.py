"""Named constructor and static selection sites, checked by Dart analyzer mutations."""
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

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/dart/members"
# Declaration line, declaration name and affected use positions. Each
# owner starts on the use line in this fixture, including the factory.
SITES = [
    (3, "named", [(10, 25), (11, 25), (13, 35), (14, 38), (21, 40)]),
    (4, "_", [(5, 42)]), (5, "make", [(12, 25)]),
    (6, "count", [(15, 24), (18, 26), (18, 42), (22, 31)]),
    (8, "value", [(19, 32)]),
]


def analyze(dart, base):
    root, home = base / "analyzer", base / "home"
    home.mkdir()
    shutil.copytree(FIXTURE, root)
    env = dict(os.environ, HOME=str(home), DART_SUPPRESS_ANALYTICS="true")
    sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
    path = root / "main.dart"
    src = path.read_text()
    for decl, name, positions in SITES:
        lines = src.splitlines(keepends=True)
        lines[decl-1] = lines[decl-1].replace(name + "(", "removed(", 1)
        path.write_text("".join(lines))
        diagnostics = errors(dart, root, env)
        path.write_text(src)
        wanted = [("main.dart", n, c, "NEW_WITH_UNDEFINED_CONSTRUCTOR" if n in (10, 13, 19)
                   else "CONST_WITH_UNDEFINED_CONSTRUCTOR" if n in (11, 14)
                   else "UNDEFINED_METHOD") for n, c in positions]
        if decl == 3:
            wanted.append(("main.dart", 11, 13, "CONST_INITIALIZED_WITH_NON_CONSTANT_VALUE"))
        if sorted(diagnostics) != sorted(wanted):
            raise ValueError(f"unexpected diagnostics for {name}: {diagnostics}")
        print(json.dumps(dict(declaration=name, diagnostics=diagnostics)))

    mask = root / "masked.dart"
    shutil.copyfile(FIXTURE.parent / mask.name, mask)
    text = mask.read_text()
    sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
    for declaration, sites in [(2, [(12, 25), (21, 26)]), (5, [(9, 23), (16, 23)])]:
        lines = text.splitlines(keepends=True)
        lines[declaration-1] = lines[declaration-1].replace("count", "hidden")
        mask.write_text("".join(lines))
        diagnostics = errors(dart, root, env)
        mask.write_text(text)
        if sorted(diagnostics) != [(mask.name, n, c, "UNDEFINED_METHOD") for n, c in sites]:
            raise ValueError(f"unexpected mask results {diagnostics}")
        print(json.dumps(dict(mask=digest(mask), declaration=declaration, diagnostics=diagnostics)))

    adjacent = root / "adjacent.dart"
    shutil.copyfile(FIXTURE.parent / adjacent.name, adjacent)
    text = adjacent.read_text()
    sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
    for declaration, name, wanted in [
        (2, "named", [(6, 15, "NEW_WITH_UNDEFINED_CONSTRUCTOR"),
                      (7, 18, "NEW_WITH_UNDEFINED_CONSTRUCTOR")]),
        (3, "count", [(11, 20, "UNDEFINED_METHOD"),
                      (12, 23, "RETURN_OF_INVALID_TYPE_FROM_CLOSURE")]),
    ]:
        lines = text.splitlines(keepends=True)
        lines[declaration-1] = lines[declaration-1].replace(name + "(", "removed(", 1)
        adjacent.write_text("".join(lines))
        diagnostics = errors(dart, root, env)
        adjacent.write_text(text)
        if sorted(diagnostics) != [(adjacent.name, *site) for site in wanted]:
            raise ValueError(f"unexpected adjacent results {diagnostics}")
        print(json.dumps(dict(adjacent=digest(adjacent), declaration=declaration, diagnostics=diagnostics)))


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
    owners = {5: "method", 10: "constant", 11: "constant", 21: "method", 22: "method"}
    expected = Counter((kind, "main.dart", owners.get(n, "function"), n, n,
                        "main.dart", target, line) for decl, _, sites in SITES
                       for n, _ in sites for kind, target, line in (
                           ("calls", "method", decl), ("references", "class", 1)))
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        analyze(args.dart.resolve(), base)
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
