"""Compare Swift calls with and without explicit module evidence, never running project code."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from edit_guards import ARCHIVE, digest
from language_cells import indexed
from review_calls import arguments, static_fixtures
from swift_targets import MANIFEST


FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/swift-static"


def inputs(archive):
    # No arbitrary manifest: this is swift_targets' literal two-target package.
    names = ["Package.swift", "Sources/Core/Client.swift", "Sources/Core/Prices.swift",
             "Sources/Other/Decoy.swift"]
    for case, folder in (("roles", FIXTURE), ("dual", FIXTURE.with_name("swift-dual"))):
        files = {name: (folder / name).read_text() for name in names}
        if files["Package.swift"] != MANIFEST:
            raise ValueError("unexpected test manifest")
        yield case, files, names[1]
    for layout, files in static_fixtures(archive, "Swift"):
        yield "bare-" + layout, files, "Counter.swift"
        package = {"Package.swift": MANIFEST}
        for name, body in files.items():
            target = "Other" if name == "Reserve.swift" else "Core"
            package[f"Sources/{target}/{name}"] = body
        yield "package-" + layout, package, "Sources/Core/Counter.swift"


def oracle(case, tree, files, caller, cache, evidence):
    # A compiler invocation explicitly supplies a module even when the
    # source-only indexer has no such proof. Do not mix those two scores.
    core = sorted(p for p in files if case.startswith("bare-") or p.startswith("Sources/Core/"))
    cmd = ["swiftc", "-module-cache-path", str(cache), "-module-name", "Core",
           "-typecheck", "-dump-ast", *core]
    run = sp.run(cmd, cwd=tree, capture_output=True, timeout=60, text=True)
    ast = run.stdout + run.stderr
    (evidence / (case + ".ast")).write_text(ast)
    run.check_returncode()
    owners = {}
    current = None
    for i, line in enumerate(files[caller].splitlines(), 1):
        if line.startswith("func "):
            current = line.split()[1].split("(")[0]
        owners[i] = current
    expected, reads = Counter(), []
    for line in ast.splitlines():
        if "declref_expr " not in line or "location=" + caller + ":" not in line:
            continue
        target = re.search(r'decl="Core\.\(file\)\.(?:\w+\.)?(\w+)\(\)@([^:]+):(\d+):', line)
        if not target:
            continue
        name, path, start = target.groups()
        site = int(line.split("location=" + caller + ":")[1].split(":")[0])
        key = (owners[site], site, path, name, int(start))
        if "function_ref=unapplied" in line:
            reads.append(key)
        elif "function_ref=single apply" in line:
            expected[key] += 1
        else:
            raise ValueError(f"unclassified compiler site {key}")
    if (expected.total(), len(reads)) != {"roles": (13, 1), "dual": (4, 0)}.get(case, (3, 0)):
        raise ValueError(f"incomplete compiler control: {expected}, {reads}")
    return expected, reads


def calls(db, native, files, caller):
    if {p for p, in db.execute("SELECT path FROM files")} != set(files):
        raise ValueError("incomplete input coverage")
    nodes = {i: (p, n, s) for i, p, n, s in db.execute(
        "SELECT id,path,name,start FROM symbols" if native else
        "SELECT id,file_path,name,start_line FROM nodes")}
    rows = db.execute("SELECT src,dst,line FROM edges WHERE kind='calls'" if native else
                      "SELECT source,target,line FROM edges WHERE kind='calls'")
    return Counter((nodes[x][1], line, *nodes[y]) for x, y, line in rows if nodes[x][0] == caller)


def run(args):
    readers = {"baseline": args.baseline_dir.resolve(), "bloodgraph": args.bin_dir.resolve()}
    commands = {k: [p / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    args.evidence.mkdir()
    print(json.dumps(dict(archive=ARCHIVE, pins=PINS, workers={
        k: digest(p / "bloodgraph-worker") for k, p in readers.items()},
        swift=sp.check_output(["swiftc", "--version"], text=True).splitlines()[0])))
    with TemporaryDirectory() as work:
        root = Path(work).resolve()
        for case, files, caller in inputs(args.archive):
            tree = root / case / "src"
            for name, body in files.items():
                target = tree / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(body.encode())
            expected, reads = oracle(case, tree, files, caller, root / "cache", args.evidence)
            result = dict(case=case, files={p: hashlib.sha256(s.encode()).hexdigest()
                                           for p, s in files.items()},
                          expected=sorted(expected.elements()), reads=reads, engines={})
            for label, cmd in commands.items():
                engine = "bloodgraph" if label in readers else label
                with indexed(engine, cmd, tree, tree.parent / label) as (db, native):
                    actual = calls(db, native, files, caller)
                    result["engines"][label] = dict(matched=(expected & actual).total(),
                                                     missing=sorted((expected-actual).elements()),
                                                     extra=sorted((actual-expected).elements()))
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    run(arguments(__doc__))
