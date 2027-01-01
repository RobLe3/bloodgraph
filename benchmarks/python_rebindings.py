"""Replay the format-114 Python assignment traces on fresh indexes, offline."""
import argparse
import ast
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import zipfile

from competitive import PINS
from edit_guards import digest
from language_cells import indexed

ARCHIVE = "693901d4507df5beb1445b6739e64b31030c330b5f4899a88e78c705a8929c59"
KIT = "d86b3b6bb388955ebd22ba91348cbd2f89317a3cc9c9796b81c936238fa41f79"


def fixtures(archive):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("unrecognized archive")
        with zipfile.ZipFile(f) as z:
            kit = z.read("Bloodgraph-Quickcheck.zip")
            states = json.loads(z.read("b114/quick/assignments.json"))["states"]
    if hashlib.sha256(kit).hexdigest() != KIT:
        raise ValueError("unrecognized quickcheck")
    with zipfile.ZipFile(io.BytesIO(kit)) as z:
        code = ast.parse(z.read("python_assignments.py"))
    cases, = [ast.literal_eval(n.value) for n in code.body if isinstance(n, ast.Assign)
              and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "CASES"]
    for state, a, b in [("initial", "blue", "gold"), ("swapped", "gold", "blue")]:
        expected, = [s["expected"] for s in states if s["state"] == state]
        if (set(expected) != {"ask_" + k for k in cases} or len(cases) != 16
                or sum(map(len, expected.values())) != 12 or sum(map(bool, expected.values())) != 12):
            raise ValueError("incomplete runtime trace")
        entry = (f"from . import {a} as a\nfrom . import {b} as b\n"
                 f"from .{a} import ping\nalias = b.ping\n")
        for key, body in cases.items():
            entry += f"\ndef ask_{key}():\n    " + body.replace("; ", "\n    ") + "\n"
        files = {"duo/__init__.py": "", "duo/entry.py": entry,
                 **{f"duo/{n}.py": f'def ping():\n    return "{n}"\n' for n in (a, b)}}
        yield state, files, Counter(("duo/entry.py", key, *dest)
                                    for key, calls in expected.items() for dest in calls)


def run(args):
    readers = {"baseline": args.baseline_dir, "bloodgraph": args.bin_dir}
    commands = {k: [p.resolve() / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(archive=ARCHIVE, kit=KIT, pins=PINS, workers={
        k: digest(p / "bloodgraph-worker") for k, p in readers.items()})))
    for state, files, expected in fixtures(args.archive):
        with TemporaryDirectory() as td:
            tmp = Path(td)
            tree = tmp / "src"
            (tree / "duo").mkdir(parents=True)
            for rel, text in files.items():
                (tree / rel).write_text(text)
            for label, cmd in commands.items():
                engine = "bloodgraph" if label in readers else label
                with indexed(engine, cmd, tree, tmp / label) as (db, bg):
                    paths = {p for p, in db.execute("SELECT path FROM files")}
                    if paths != set(files):
                        raise ValueError(f"{label} coverage mismatch: {paths ^ set(files)}")
                    nodes = {i: (p, n, line) for i, p, n, line in db.execute(
                        "SELECT id,path,name,start FROM symbols" if bg else
                        "SELECT id,file_path,name,start_line FROM nodes")}
                    edges = db.execute(
                        "SELECT src,dst FROM edges WHERE kind IN ('calls','callback_calls')" if bg else
                        "SELECT source,target FROM edges WHERE kind='calls'")
                    actual = Counter((*nodes[x][:2], *nodes[y]) for x, y in edges)
                    print(json.dumps(dict(engine=label, state=state, files=len(paths),
                                          matched=sum((expected & actual).values()),
                                          missing=sorted((expected-actual).elements()),
                                          extra=sorted((actual-expected).elements()))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "baseline-dir", "bin-dir", "builds"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
