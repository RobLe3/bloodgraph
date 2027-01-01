"""Correlate Dart typedef uses with four independent declaration changes."""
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

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/dart/aliases"
# Declaration file, line, name and analyzer positions (one-line aliases).
SITES = [
    ("api.dart", 1, "Item", [(11, 20), (12, 23)]),
    ("api.dart", 2, "T", [(13, 18), (13, 31)]),
    ("types.dart", 2, "T", [(4, 16), (7, 44)]),
    ("types.dart", 3, "Item", [(4, 27), (8, 15), (10, 22), (14, 20)]),
]


def analyze(dart, base):
    root, home = base / "analyzer", base / "home"
    home.mkdir()
    shutil.copytree(FIXTURE, root)
    env = dict(os.environ, HOME=str(home), DART_SUPPRESS_ANALYTICS="true")
    sp.run([dart, "analyze", "--format=machine", "."], cwd=root, env=env, check=True, timeout=30)
    for file, decl, name, positions in SITES:
        path = root / file
        src = path.read_text()
        lines = src.splitlines(keepends=True)
        if lines[decl-1].strip() != "class " + name + " {}":
            raise ValueError(f"declaration changed at {file}:{decl}")
        lines[decl-1] = "class Absent {}\n"
        path.write_text("".join(lines))
        diagnostics = errors(dart, root, env)
        path.write_text(src)
        wanted = [("types.dart", line, col, "NON_TYPE_AS_TYPE_ARGUMENT" if line == 10
                   else "UNDEFINED_CLASS") for line, col in positions]
        if sorted(diagnostics) != wanted:
            raise ValueError(f"wrong declaration affected {file}:{decl}: {diagnostics}")
        print(json.dumps(dict(file=file, name=name, diagnostics=diagnostics)))

    (root / "types.dart").write_text(
        "import 'api.dart' as M;\n"
        "typedef Use<M> = M.Item;\n"
        "typedef Inner = M.Item Function<M>();\n"
        "typedef Real = M /* prefix */ .Item;\n"
        "typedef Also<S> = M.Item;\n")
    diagnostics = errors(dart, root, env)
    if sorted(diagnostics) != [("types.dart", n, col, "PREFIX_SHADOWED_BY_LOCAL_DECLARATION")
                               for n, col in [(2, 18), (3, 17)]]:
        raise ValueError(f"unexpected prefix diagnostics {diagnostics}")
    print(json.dumps(dict(prefix_shadowing=diagnostics)))


def audit_prefixes(dart, base, source):
    """Distinguish a missing imported declaration from a same-file class."""
    if source.name != "TortureTypedefs.dart" or source.with_name("model.dart").exists():
        raise ValueError("expected the pinned missing-import fixture")
    root = base / "prefix"
    root.mkdir()
    env = dict(os.environ, HOME=str(base / "home"), DART_SUPPRESS_ANALYTICS="true")
    file = root / source.name
    other = source.with_name("TortureCommentChains.dart")
    shutil.copyfile(other, root / other.name)
    original = source.read_text()
    local = original.replace("class Report {", "class Hidden {").replace(
        "const Report(this.score);", "const Hidden(this.score);").replace("class T {}", "class Gone {}")
    watched = {5, 6, 35, 36, 37, 44, 51, 52, 53, 58, 66, 68}
    invalid = {(58, 30, "INVALID_USE_OF_COVARIANT"), (58, 50, "EXTRANEOUS_MODIFIER")}
    absent = {(n, 8, "URI_DOES_NOT_EXIST") for n in (5, 6)}
    local_uses = {(n, c, "UNDEFINED_CLASS") for n, c in [
        (44, 44), (51, 36), (53, 9), (53, 33), (58, 40),
        (58, 56), (66, 18), (66, 51), (68, 5), (68, 21)]}
    local_uses.add((51, 14, "NON_TYPE_AS_TYPE_ARGUMENT"))
    prefixed = {(35, 20, "UNDEFINED_CLASS"), (36, 25, "UNDEFINED_CLASS"),
                (37, 33, "NON_TYPE_AS_TYPE_ARGUMENT"), (52, 9, "UNDEFINED_CLASS"),
                (52, 33, "UNDEFINED_CLASS")}
    model = "class Box<A> {}\nclass T {}\n"
    for variant, text, overlay, wanted in [
        ("missing library", original, None, absent),
        ("renamed locals", local, None, absent | local_uses),
        ("synthetic library", original, model + "class Report {}\n", set()),
        ("removed imported class", original, model, prefixed),
        ("removed imported generic", original, "class T {}\nclass Report {}\n",
         {(37, 27, "UNDEFINED_CLASS")}),
    ]:
        file.write_text(text)
        if overlay is not None:
            (root / "model.dart").write_text(overlay)
        observed = {(n, c, code) for f, n, c, code in errors(dart, root, env)
                    if f == source.name and n in watched}
        if observed != wanted | invalid:
            raise ValueError(f"{variant}: unexpected diagnostic positions {observed}")
        print(json.dumps(dict(variant=variant, source=digest(file), positions=sorted(observed))))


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
    expected = Counter(("references", "types.dart", "type_alias", n, n, file, "class", decl)
                       for file, decl, _, sites in SITES for n, _ in sites)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        analyze(args.dart.resolve(), base)
        if args.typedef_source:
            audit_prefixes(args.dart.resolve(), base, args.typedef_source)
        for label, cmd in commands.items():
            with indexed(label, cmd, FIXTURE, base / label) as (db, native):
                actual = read(db, native, set(manifest))
            print(json.dumps(dict(engine=label, matched=sum((expected & actual).values()),
                                  extra=sorted((actual - expected).elements()),
                                  missing=sorted((expected - actual).elements()))))
            if native:
                correct = actual == expected
    if not correct:
        raise SystemExit("Dart type references changed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bin-dir", "builds", "dart"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    parser.add_argument("--typedef-source", type=Path)
    run(parser.parse_args())
