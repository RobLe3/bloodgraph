"""Audit class and record helper sites, forward inheritance, callbacks and inherited calls."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from language_cells import indexed
from pascal_units import digest

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/pascal/forward"


def evidence(assembly, shadow):
    vmt = re.search(r"^_VMT_\$P\$SAMPLE_\$\$_TCHILD:\n[^\n]*\n[^\n]*", assembly, re.M)
    if not vmt or not vmt[0].endswith("_VMT_$P$SAMPLE_$$_TBASE$indirect"):
        raise ValueError("compiler did not establish the parent")
    body = re.search(r"^_P\$SAMPLE\$_\$TTOOLS_\$__\$\$_STEP[^:]*:(.*?)^\s*ret\s*$",
                     assembly, re.M | re.S)
    if not body:
        raise ValueError("missing helper code")
    direct = re.findall(r"^\s*bl\s+(\S+)", body[1], re.M)
    indirect = re.findall(r"^\s*blr\s+(\S+)", body[1], re.M)
    if shadow:
        if direct or len(indirect) != 1:
            raise ValueError("expected only the callback")
    elif indirect or direct != ["_P$SAMPLE$_$TBASE_$__$$_WALK"]:
        raise ValueError("expected only the base method")
    # Helper 'for' clauses are explicit source facts, not inferred from codegen.
    n = int(shadow)
    wanted = Counter([
        ("TChild", "extends", "TBase", 7+n, 10+n),
        ("TTools", "references", "TBase", 7+n, 12+n),
        ("TExtra", "references", "TPair", 15+n, 18+n),
    ])
    if not shadow:
        wanted["Step", "calls", "Walk", 21, 26] = 1
    return wanted


def inherited(assembly):
    # The arm64 listing records a single source marker even for two
    # branches on that line. Preserve both destinations and the caller.
    methods = {"STEP": (23, 14), "STEP$LONGINT": (28, 18), "SIZE$$LONGINT": (40, 35)}
    observed = Counter()
    caller = line = None
    for row in assembly.splitlines():
        if row.startswith("_P$SAMPLE$_$TCHILD_$__$$_") and row.endswith(":"):
            caller = methods[row.split("_$__$$_")[1][:-1]][0]
            line = None
        elif row.strip() == "ret":
            caller = None
        elif caller:
            if site := re.match(r"# \[(\d+)\]", row):
                line = int(site[1])
            elif jump := re.match(r"\s*bl\s+_P\$SAMPLE\$_\$TBASE_\$__\$\$_(\S+)", row):
                observed[caller, methods[jump[1]][1], line] += 1
            elif re.match(r"\s*blr?\s+", row):
                raise ValueError(f"unexpected branch in child: {row}")
    expected = Counter([(23, 14, 25), (28, 18, 30), (28, 18, 31),
                        (28, 14, 32), (28, 18, 32), (40, 35, 42)])
    if observed != expected:
        raise ValueError(f"unexpected inherited calls: {observed}")
    return observed


def implicit(assembly, nested):
    # Check the nested declaration against a distinct branch label, not
    # just the same spelling as the outer method.
    labels = {
        "_P$SAMPLE$_$TLEFT_$__$$_APPLY": 15,
        "_P$SAMPLE$_$TLEFT_$__$$_READY": 23,
        "_P$SAMPLE$_$TLEFT_$_APPLY_$$_READY": 16,
        "_P$SAMPLE$_$TLEFT_$__$$_SIZE$$LONGINT": 27,
        "_P$SAMPLE$_$TLEFT_$__$$_SHADOW$TCALLBACK": 32,
        "_P$SAMPLE$_$TRIGHT_$__$$_READY": 37,
        "_P$SAMPLE$_$TRIGHT_$__$$_APPLY": 41,
        "_P$SAMPLE_$$_SIZE$$LONGINT": 46,
        "_P$SAMPLE_$$_WORK": 51,
    }
    observed, indirect = Counter(), []
    caller = line = None
    for row in assembly.splitlines():
        if row.startswith("_") and row.endswith(":"):
            caller, line = labels.get(row[:-1]), None
        elif row.strip() == "ret":
            caller = None
        elif caller:
            if site := re.match(r"# \[(\d+)\]", row):
                line = int(site[1])
            elif jump := re.match(r"\s*bl\s+(\S+)", row):
                observed[caller, labels[jump[1]], line] += 1
            elif re.match(r"\s*blr\s+", row):
                indirect.append((caller, line))
    expected = Counter([(15, 16 if nested else 23, 19), (15, 27, 20),
                        (41, 37, 43), (41, 37, 43), (51, 46, 55)])
    if observed != expected or indirect != [(32, 34)]:
        raise ValueError(f"unexpected direct/indirect calls: {observed}, {indirect}")
    return observed


def observed(db, native, dispatch=False):
    table, path, start, src, dst = (("symbols", "path", "start", "src", "dst") if native else
                                    ("nodes", "file_path", "start_line", "source", "target"))
    paths = {r[0] for r in db.execute(f"SELECT DISTINCT {path} FROM {table}")}
    if paths != {"sample.lpr"}:
        raise ValueError(f"unequal files {paths}")
    if dispatch:
        return Counter(db.execute(f"""SELECT a.{start},b.{start},e.line
            FROM edges e JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
            WHERE e.kind='calls'"""))
    return Counter(db.execute(f"""SELECT a.name,e.kind,b.name,b.{start},e.line
        FROM edges e JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
        WHERE e.kind IN ('extends','references','calls')"""))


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
    for label in ("direct", "callback", "inherited", "implicit", "nested"):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            source = base / "source"
            dispatch = label in ("inherited", "implicit", "nested")
            folder = "dispatch" if label == "inherited" else "implicit"
            shutil.copytree(FIXTURE.with_name(folder) if dispatch else FIXTURE, source)
            main = source / "sample.lpr"
            if label == "nested":
                main.write_text(main.read_text().replace("var I: Integer;",
                                "var I: Integer; procedure Ready; begin end;", 1))
            if label == "callback":
                main.write_text(main.read_text().replace("type\n", "type\n  TProc = procedure;\n")
                                .replace("procedure Step;", "procedure Step(Walk: TProc);")
                                .replace("procedure TTools.Step;", "procedure TTools.Step(Walk: TProc);"))
            compiler = base / "compiler"
            shutil.copytree(source, compiler)
            sp.run([args.compiler.resolve(), "-n", "-Fu" + str(args.rtl.resolve()),
                    "-Mdelphi", "-B", "-al", "-s", "sample.lpr"], cwd=compiler,
                   check=True, timeout=30)
            assembly = compiler / "sample.s"
            if label == "inherited":
                expected = inherited(assembly.read_text())
            elif dispatch:
                expected = implicit(assembly.read_text(), label == "nested")
            else:
                expected = evidence(assembly.read_text(), label == "callback")
            if args.assembly:
                shutil.copy(assembly, args.assembly / (label + ".s"))
            print(json.dumps(dict(variant=label, expected=sorted(expected.elements()), source=digest(main))))
            for engine, cmd in commands.items():
                with indexed(engine, cmd, source, base / engine) as (db, native):
                    actual = observed(db, native, dispatch)
                print(json.dumps(dict(engine=engine, variant=label, matched=sum((actual & expected).values()),
                                      missing=sorted((expected-actual).elements()),
                                      extra=sorted((actual-expected).elements()))))
                if engine == "bloodgraph" and actual != expected:
                    passed = False
    if not passed:
        raise SystemExit("Pascal type relationship mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bin-dir", "builds", "compiler", "rtl"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    parser.add_argument("--assembly", type=Path)
    run(parser.parse_args())
