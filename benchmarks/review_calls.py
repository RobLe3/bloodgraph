"""Compare full directed call multisets on the same small review projects."""
import argparse
import ast
import gzip
import hashlib
import zipfile
from textwrap import dedent
from collections import Counter
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from edit_guards import ARCHIVE, ROOT, digest
from language_cells import indexed


def script_fixtures(archive, language, paths, *, group="dynamic", decoy="zone_rate"):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("unrecognized archive")
        with zipfile.ZipFile(f) as z:
            code = ast.parse(z.read(f"Bloodgraph-108-Evidence/testnext/probe_{group}.py"))
            rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    call, = [n for n in ast.walk(code) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == "add" and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == language]
    for variant in ("duplicate", "distinct"):
        files = {path: dedent(src).strip() + "\n" for path, src in zip(
            paths, map(ast.literal_eval, call.args[2:5]), strict=True)}
        if variant == "distinct":
            files[paths[2]] = files[paths[2]].replace(decoy, decoy + "x")
        row, = [r for r in rows if r["language"] == language and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


def static_fixtures(archive, language):
    if digest(archive) != ARCHIVE:
        raise ValueError("unrecognized archive")
    with zipfile.ZipFile(archive) as z:
        code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_static.py"))
        rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    call, = [n for n in ast.walk(code) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == "add" and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == language]
    for variant in ("duplicate", "distinct"):
        files = {}
        for arg in call.args[1:4]:
            path, src = ast.literal_eval(arg)
            if variant == "distinct" and path.lower().startswith("reserve."):
                src = src.replace("commonStone", "commonStonex")
            files[path] = src.strip() + "\n"
        row, = [r for r in rows if r["language"] == language and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


def calls(db, native, files, caller):
    if {p for p, in db.execute("SELECT path FROM files")} != set(files):
        raise ValueError("incomplete input coverage")
    nodes = {i: (p, n, s) for i, p, n, s in db.execute(
        "SELECT id,path,name,start FROM symbols" if native else
        "SELECT id,file_path,name,start_line FROM nodes")}
    rows = db.execute("SELECT src,dst,line FROM edges WHERE kind='calls'" if native else
                      "SELECT source,target,line FROM edges WHERE kind='calls'")
    return Counter((nodes[x][1], line, *nodes[y]) for x, y, line in rows if nodes[x][0] == caller)


def compare(args, fixtures, verify, entry, expected_calls, versions, *, undiscovered=()):
    readers = {"baseline": args.baseline_dir, "bloodgraph": args.bin_dir}
    commands = {k: [p.resolve() / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(archive=ARCHIVE, pins=PINS, workers={
        k: digest(p / "bloodgraph-worker") for k, p in readers.items()},
        **versions)))
    args.evidence.mkdir()
    for variant, files in fixtures(args.archive):
        with TemporaryDirectory() as td:
            tmp = Path(td)
            tree = tmp / "src"
            tree.mkdir()
            for rel, text in files.items():
                (tree / rel).write_text(text)
            verify(tree, args.evidence / variant)
            for label, cmd in commands.items():
                engine = "bloodgraph" if label in readers else label
                with indexed(engine, cmd, tree, tmp / label) as (db, bg):
                    seen = {p for p, in db.execute("SELECT path FROM files")}
                    if not seen and label in undiscovered:
                        print(json.dumps(dict(engine=label, variant=variant, indexed=0,
                                              status="undiscovered")), flush=True)
                        continue
                    if seen != set(files):
                        raise ValueError("file coverage mismatch")
                    nodes = {i: (p, n) for i, p, n in db.execute(
                        "SELECT id,path,name FROM symbols" if bg else
                        "SELECT id,file_path,name FROM nodes")}
                    edges = db.execute("SELECT src,dst FROM edges WHERE kind='calls'" if bg else
                                       "SELECT source,target FROM edges WHERE kind='calls'")
                    actual = Counter((*nodes[x], *nodes[y]) for x, y in edges)
                    expected = Counter((entry, *row) for row in expected_calls.elements())
                    print(json.dumps(dict(engine=label, variant=variant,
                                          matched=sum((expected & actual).values()),
                                          missing=sorted((expected-actual).elements()),
                                          extra=sorted((actual-expected).elements()))), flush=True)


def arguments(doc, *, ir=False, archive=True):
    parser = argparse.ArgumentParser(description=doc)
    if archive:
        parser.add_argument("--archive", type=Path, required=True)
    for name in ("baseline-dir", "bin-dir", "builds", "evidence"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    if ir:
        parser.add_argument("--ir", type=Path, required=True)
    return parser.parse_args()
