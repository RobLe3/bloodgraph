"""Compare declaration kinds and locations for a fixed Clang-checked C++ fixture."""
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from edit_guards import digest
from language_cells import indexed
from review_calls import arguments, calls


SOURCE = Path(__file__).resolve().parents[1] / "tests/fixtures/linkage-aliases/aliases.cpp"


def aliases(ast, source):
    pending = [ast]
    found = []
    while pending:
        node = pending.pop()
        pending.extend(node.get("inner", []))
        if not node.get("isImplicit") and node.get("kind") in ("TypeAliasDecl", "TypedefDecl"):
            offset = node["loc"]["offset"]
            name = node["name"]
            if not source.startswith(name.encode(), offset):
                raise ValueError(f"unmatched source location: {name}")
            found.append((source.count(b"\n", 0, offset) + 1, name))
    if len(found) != 7:
        raise ValueError(f"unexpected alias count: {found}")
    return sorted(found)


def run(args, fixture=SOURCE, declarations=aliases, category="aliases"):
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
        source = fixture.read_bytes()
        (tree / fixture.name).write_bytes(source)
        cmd = ["clang++", "-std=c++17", "-fsyntax-only", "-Xclang", "-ast-dump=json", fixture.name]
        result = sp.run(cmd, cwd=tree, capture_output=True, timeout=60, text=True)
        (args.evidence / fixture.with_suffix(".json").name).write_text(result.stdout)
        (args.evidence / "diagnostics").write_text(result.stderr)
        result.check_returncode()
        oracle = declarations(json.loads(result.stdout), source)
        print(json.dumps(dict(source=digest(fixture), pins=PINS, **{category: oracle},
                              workers={k: digest(v / "bloodgraph-worker") for k, v in readers.items()},
                              clang=sp.check_output(["clang++", "--version"], text=True).splitlines()[0])))
        for key, cmd in commands.items():
            label = "bloodgraph" if key in readers else key
            with indexed(label, cmd, tree, root / key) as (db, native):
                edges = calls(db, native, [fixture.name], fixture.name)
                rows = sorted(db.execute("SELECT start,name,kind FROM symbols WHERE kind!='file'" if native
                                         else "SELECT start_line,name,kind FROM nodes WHERE kind!='file'"))
                print(json.dumps(dict(engine=key, declarations=rows, calls=sorted(edges.elements()))))


if __name__ == "__main__":
    run(arguments(__doc__, archive=False))
