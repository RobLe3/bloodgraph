"""Audit named calls separately from Swift tuple invocations on a fixed fixture."""
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from edit_guards import digest
from language_cells import indexed
from review_calls import arguments
from swift_static import calls


SOURCE = Path(__file__).parent / "fixtures/upstream135/slots.swift"


def slots(ast):
    positions = re.findall(r'tuple_element_expr .*?location=slots\.swift:(\d+):.*?field #=(\d+)', ast)
    if positions != [("5", "0"), ("6", "1")]:
        raise ValueError(f"unexpected tuple evidence: {positions}")
    return positions


def run(args):
    readers = {"baseline": args.baseline_dir.resolve(), "bloodgraph": args.bin_dir.resolve()}
    commands = {key: [path / "bloodgraph"] for key, path in readers.items()}
    for key, rev in PINS.items():
        repo = (args.builds / key).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[key] = [args.node, repo / "dist/bin/codegraph.js"]
    args.evidence.mkdir()
    with TemporaryDirectory() as work:
        root = Path(work).resolve()
        tree = root / "src"
        tree.mkdir()
        (tree / SOURCE.name).write_bytes(SOURCE.read_bytes())
        result = sp.run(["swiftc", "-module-cache-path", root / "cache",
                         "-typecheck", "-dump-ast", SOURCE.name], cwd=tree,
                        capture_output=True, timeout=60, text=True)
        ast = result.stdout + result.stderr
        (args.evidence / "slots.ast").write_text(ast)
        result.check_returncode()
        print(json.dumps(dict(source=digest(SOURCE), positions=slots(ast), pins=PINS,
                              workers={k: digest(v / "bloodgraph-worker") for k, v in readers.items()},
                              swift=sp.check_output(["swiftc", "--version"], text=True).splitlines()[0])))
        for key, cmd in commands.items():
            label = "bloodgraph" if key in readers else key
            with indexed(label, cmd, tree, root / key) as (db, native):
                edges = calls(db, native, [SOURCE.name], SOURCE.name)
                sql = ("SELECT line,name FROM refs WHERE kind='calls'" if native else
                       "SELECT line,reference_name FROM unresolved_refs WHERE reference_kind='calls'")
                raw = sorted(db.execute(sql))
                indirect = sorted(db.execute("SELECT line,name FROM refs WHERE kind='swift_tuple_call'")) if native else None
                print(json.dumps(dict(engine=key, named_rows=raw, slots=indirect,
                                      calls=sorted(edges.elements()))))


if __name__ == "__main__":
    run(arguments(__doc__, archive=False))
