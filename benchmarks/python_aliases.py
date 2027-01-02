"""Replay the format-108 Python scope cases without executing reviewer code."""
import argparse
import ast
import hashlib
from collections import Counter
import json
from pathlib import Path
import subprocess as sp
import symtable
from tempfile import TemporaryDirectory
import zipfile

from competitive import PINS
from edit_guards import ARCHIVE, ROOT, digest
from language_cells import indexed


def fixtures(archive):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("unrecognized archive")
        with zipfile.ZipFile(f) as z:
            code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/extra_scope.py"))
            runtime = json.loads(z.read(ROOT + "scope.json"))
    cases, = [ast.literal_eval(n.value) for n in code.body if isinstance(n, ast.Assign)
              and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "CASES"]
    truth = {key: dest for key, _, _, dest in cases}
    if (len(truth) != 12 or len(cases) != 12 or len(runtime) != 2 or
            {r["reverse_creation"] for r in runtime} != {False, True} or
            any(r["runtime"] != truth for r in runtime)):
        raise ValueError("review expectations disagree")
    files = {"pair/__init__.py": "", "pair/left.py": 'def ping(): return "left"\n',
             "pair/right.py": 'def ping(): return "right"\n',
             "pair/gateway.py": "from .right import ping as relay\n"}
    expected = Counter()
    saved = {}
    for key, pre, body, dest in cases:
        path = f"pair/test_{key}.py"
        source = f"{pre}\n\ndef ask_{key}():\n    {body}\n"
        files[path] = source
        expected[path, "ask_" + key, "pair/" + dest + ".py", "ping"] += 1
        fn = ast.parse(source).body[-1]
        scope, = symtable.symtable(source, path, "exec").get_children()
        for stmt in fn.body:
            if isinstance(stmt, ast.Assign):
                name = stmt.targets[0].id
                binding = scope.lookup(name)
                call = fn.body[-1].value.func
                root = call.value if isinstance(call, ast.Attribute) else call
                if root.id != name or not binding.is_local() or not binding.is_assigned():
                    raise ValueError("expected local call receiver")
                saved[key] = ast.unparse(stmt)
    return files, expected, saved


def run(args):
    files, expected, saved = fixtures(args.archive)
    readers = {"baseline": args.baseline_dir, "bloodgraph": args.bin_dir}
    commands = {k: [p.resolve() / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(archive=ARCHIVE, pins=PINS, saved=saved, workers={
        k: digest(p / "bloodgraph-worker") for k, p in readers.items()})))
    with TemporaryDirectory() as td:
        tmp = Path(td)
        tree = tmp / "src"
        (tree / "pair").mkdir(parents=True)
        for rel, text in files.items():
            (tree / rel).write_text(text)
        for label, cmd in commands.items():
            engine = "bloodgraph" if label in readers else label
            with indexed(engine, cmd, tree, tmp / label) as (db, bg):
                paths = {p for p, in db.execute("SELECT path FROM files")}
                if paths != set(files):
                    raise ValueError(f"{label} coverage mismatch: {paths ^ set(files)}")
                nodes = {i: (p, n) for i, p, n in db.execute(
                    "SELECT id,path,name FROM symbols" if bg else
                    "SELECT id,file_path,name FROM nodes")}
                edges = db.execute("SELECT src,dst FROM edges WHERE kind='calls'" if bg else
                                   "SELECT source,target FROM edges WHERE kind='calls'")
                actual = Counter((*nodes[x], *nodes[y]) for x, y in edges)
                print(json.dumps(dict(engine=label, files=len(paths),
                                      matched=sum((expected & actual).values()),
                                      missing=sorted((expected-actual).elements()),
                                      extra=sorted((actual-expected).elements()))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "baseline-dir", "bin-dir", "builds"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
