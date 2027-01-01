"""Compare full directed call multisets on the same small review projects."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from edit_guards import ARCHIVE, digest
from language_cells import indexed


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


def arguments(doc):
    parser = argparse.ArgumentParser(description=doc)
    for name in ("archive", "baseline-dir", "bin-dir", "builds", "evidence"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    return parser.parse_args()
