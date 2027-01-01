"""Compare Pascal call sites with Free Pascal 3.2.4 ARM64 assembly and diagnostics."""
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
from pascal_types import observed
from pascal_units import digest

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/pascal/arity/sample.lpr"
LABELS = {
    "SIZE$$LONGINT": 4,
    "REPORT$LONGINT$LONGINT$LONGINT": 8,
    "STAMP": 11,
    "STAMP$LONGINT": 14,
    "LOG$ANSISTRING$LONGINT": 17,
    "LOG$ANSISTRING": 20,
    "SHADOW$TCALLBACK": 24,
    "WORK": 28,
    "_P$SAMPLE$_$WORK_$$_STAMP$LONGINT": 29,
}
CASES = {
    "valid": None,
    "nested": None,
    "too_many": ("Size(); Size();", "Size(); Size(1,2,3,4,5); Size();", 30, "Size"),
    "too_few": ("Report(1, 2);", "Report(1);", 31, "Report"),
    "extra_default": ("Report(1, 2, 3);", "Report(1,2,3,4);", 32, "Report"),
    "wrong_type": ("Stamp(7);", "Stamp('bad');", 33, None),
}


def branches(assembly, nested):
    caller = site = None
    direct, indirect = Counter(), []
    for line in assembly.splitlines():
        if line.startswith("_") and line.endswith(":"):
            caller = LABELS.get(line[:-1].removeprefix("_P$SAMPLE_$$_"))
            site = None
        elif line.strip() == "ret":
            caller = None
        elif caller:
            if row := re.match(r"# \[(\d+)\]", line):
                site = int(row[1])
            elif jump := re.match(r"\s*bl\s+(\S+)", line):
                direct[caller, LABELS[jump[1].removeprefix("_P$SAMPLE_$$_")], site] += 1
            elif re.match(r"\s*blr\s+", line):
                indirect.append((caller, site))
    expected = [(20, 17, 22)]
    if nested:
        expected.extend([(28, 4, 31), (28, 4, 31), (28, 8, 32),
                         (28, 8, 33), (28, 29, 34), (28, 20, 35)])
    else:
        expected.extend([(28, 4, 30), (28, 4, 30), (28, 8, 31),
                         (28, 8, 32), (28, 11, 33), (28, 14, 33), (28, 20, 34)])
    if indirect != [(24, 26)] or direct != Counter(expected):
        raise ValueError(f"unexpected branches: {direct}, {indirect}")
    return direct


def run(args):
    commands = {"bloodgraph": [args.bin_dir.resolve() / "bloodgraph"]}
    if args.baseline_dir:
        commands["baseline"] = [args.baseline_dir.resolve() / "bloodgraph"]
    for engine, pin in PINS.items():
        repo = (args.builds / engine).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {engine} pin")
        commands[engine] = [args.node, repo / "dist/bin/codegraph.js"]
    args.evidence.mkdir()
    print(json.dumps(dict(compiler=digest(args.compiler), rtl=digest(args.rtl / 'system.ppu'),
                          pins=PINS, workers={k: digest(v[0].with_name("bloodgraph-worker"))
                                            for k, v in commands.items() if k not in PINS})))
    passed = True
    for label, edit in CASES.items():
        with TemporaryDirectory() as work:
            base = Path(work).resolve()
            source = base / "source"
            source.mkdir()
            main = source / "sample.lpr"
            original = FIXTURE.read_text()
            if label == "nested":
                original = original.replace("procedure Work;", "procedure Work;\nprocedure Stamp(V: Integer); begin end;")
                original = original.replace("Stamp(); Stamp(7);", "Stamp(7);")
            main.write_text(original if edit is None else original.replace(edit[0], edit[1]))
            compiler = base / "compiler"
            shutil.copytree(source, compiler)
            result = sp.run([args.compiler.resolve(), "-n", "-Fu" + str(args.rtl.resolve()),
                             "-Mdelphi", "-B", "-al", "-s", "sample.lpr"], cwd=compiler,
                            capture_output=True, text=True, timeout=30)
            if edit is None:
                result.check_returncode()
                listing = compiler / "sample.s"
                shutil.copy(listing, args.evidence / (label + ".s"))
                expected = branches(listing.read_text(), label == "nested")
                if label == "valid":
                    valid = expected.copy()
            else:
                message = result.stdout + result.stderr
                (args.evidence / (label + ".txt")).write_text(message)
                diagnostic = (f'Wrong number of parameters specified for call to "{edit[3]}"'
                              if edit[3] else "Incompatible type for arg no. 1")
                if result.returncode <= 0 or not any(
                    f"sample.lpr({edit[2]}," in line and diagnostic in line
                    for line in message.splitlines()
                ):
                    raise ValueError(f"missing compiler rejection for {label}")
                # Rejected programs have no assembly. Keep the unedited
                # controls and subtract only the statement replaced above.
                expected = valid.copy()
                if label != "too_many":
                    del expected[28, 14 if label == "wrong_type" else 8, edit[2]]
            print(json.dumps(dict(variant=label, source=digest(main), expected=sorted(expected.elements()))))
            for engine, cmd in commands.items():
                with indexed("bloodgraph" if engine == "baseline" else engine, cmd, source,
                             base / engine) as (db, native):
                    actual = observed(db, native, dispatch=True)
                print(json.dumps(dict(variant=label, engine=engine, matched=(actual & expected).total(),
                                      missing=sorted((expected-actual).elements()),
                                      extra=sorted((actual-expected).elements()))))
                if engine == "bloodgraph" and actual != expected:
                    passed = False
    if not passed:
        raise SystemExit("Pascal arity mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bin-dir", "builds", "compiler", "rtl", "evidence"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    parser.add_argument("--baseline-dir", type=Path)
    run(parser.parse_args())
