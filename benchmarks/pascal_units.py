"""Check Delphi-mode Pascal unit calls against Free Pascal's annotated arm64 assembly."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from language_cells import indexed

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/pascal/units"


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def calls(root, imported):
    paths = {f.stem.upper(): f.name for f in FIXTURE.iterdir()}
    found = Counter()
    for module, file in paths.items():
        owner = line = None
        for text in (root / Path(file).with_suffix(".s")).read_text().splitlines():
            if text == "_PASCALMAIN:":
                owner, line = file, None
            if label := re.fullmatch(r"_(?:P\$)?(\w+)_\$\$_(\w+)(?:\$.*)?:", text):
                if label[1] != module:
                    raise ValueError(f"unrecognized module {text}")
                owner, line = label[2].lower(), None
            if mark := re.match(r"# \[(\d+)\]", text):
                line = int(mark[1])
            if call := re.fullmatch(r"\s*bl\s+_(?:P\$)?(\w+)_\$\$_(\w+)(?:\$.*)?", text):
                if owner is None or line is None:
                    raise ValueError(f"unattributed call {text}")
                found[file, owner, line, paths[call[1]], call[2].lower()] += 1
    if sum(found.values()) != 16 or sum(n for k, n in found.items() if k[0] != k[3]) != imported:
        raise ValueError(f"incomplete compiler evidence {found}")
    return found


def observed(db, native):
    table, path, src, dst = (("symbols", "path", "src", "dst") if native else
                             ("nodes", "file_path", "source", "target"))
    paths = {r[0] for r in db.execute(f"SELECT DISTINCT {path} FROM {table}")}
    if paths != {f.name for f in FIXTURE.iterdir()}:
        raise ValueError(f"unequal files {paths}")
    return Counter(db.execute(f"""SELECT a.{path},lower(a.name),e.line,b.{path},lower(b.name)
        FROM edges e JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
        WHERE e.kind='calls'"""))


def run(args):
    commands = {"bloodgraph": [args.bin_dir.resolve() / "bloodgraph"]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    if args.assembly:
        args.assembly.mkdir()
    print(json.dumps(dict(compiler=digest(args.compiler), rtl=digest(args.rtl / 'system.ppu'),
                          worker=digest(args.bin_dir / "bloodgraph-worker"), pins=PINS)))
    passed = True
    variants = [
        ("original", "", "", 0, ""),
        ("reversed", "Other, MathOps", "MathOps, Other", 0, ""),
        ("shadow", "uses Other;", "uses Other;\nprocedure Tick; begin end;", 0, ""),
        ("private", "  Tick;", "  MathOps.Local;", 5, 'Identifier not found "Local"'),
        ("missing", "uses Other, MathOps", "uses MathOps", 9, 'Identifier not found "Other"'),
        ("arity", "  Tick;", "  Tick(4);", 5, 'Wrong number of parameters'),
    ]
    for label, old, new, denied, error in variants:
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            source = base / "source"
            shutil.copytree(FIXTURE, source)
            main = source / ("adapter.pas" if label == "shadow" else "sample.lpr")
            if old:
                before = main.read_text()
                if old not in before:
                    raise ValueError(f"missing variant {label}")
                main.write_text(before.replace(old, new, 1))
            compiler = base / "compiler"
            shutil.copytree(source, compiler)
            # Ignore local config. Stop before assembling, linking or running code.
            result = sp.run([args.compiler.resolve(), "-n", "-Fu" + str(args.rtl.resolve()),
                             "-Mdelphi", "-B", "-al", "-s", "sample.lpr"], cwd=compiler,
                            capture_output=True, text=True, timeout=30)
            log = result.stdout + result.stderr
            if denied:
                if result.returncode != 1 or not any(
                    line.startswith(f"sample.lpr({denied},") and error in line
                    for line in log.splitlines()
                ):
                    raise ValueError(f"wrong compiler rejection: {log}")
                expected = Counter()
            else:
                result.check_returncode()
                expected = calls(compiler, 13 if label == "shadow" else 14)
            print(json.dumps(dict(variant=label, expected=sorted(expected.elements()),
                                  inputs={p.name: digest(p) for p in sorted(source.iterdir())},
                                  denied_line=denied, diagnostics=log)))
            if args.assembly:
                dest = args.assembly / label
                dest.mkdir()
                for f in compiler.glob("*.s"):
                    shutil.copy(f, dest)
            for engine, cmd in commands.items():
                with indexed(engine, cmd, source, base / engine) as (db, native):
                    actual = observed(db, native)
                if denied:
                    actual = Counter({k: n for k, n in actual.items()
                                      if k[0] == "sample.lpr" and k[2] == denied})
                print(json.dumps(dict(engine=engine, variant=label, matched=sum((actual & expected).values()),
                                      missing=sorted((expected-actual).elements()),
                                      extra=sorted((actual-expected).elements()))))
                if engine == "bloodgraph" and actual != expected:
                    passed = False
    if not passed:
        raise SystemExit("Pascal call mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bin-dir", "builds", "compiler", "rtl"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    parser.add_argument("--assembly", type=Path)
    run(parser.parse_args())
