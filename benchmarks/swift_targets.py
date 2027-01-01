"""Swift target membership and receiver controls. Only our own fixed manifest is evaluated."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from competitive import PINS
from language_cells import indexed

MANIFEST = """// swift-tools-version: 5.9
import PackageDescription
let package = Package(name: "Store", targets: [
    .target(name: "Core"),
    .target(name: "Other")
])
"""
CALLER = """func query(_ item: Alpha, other b: Beta?) -> Int {
    if let item = b { return item.score() }
    return item.score()
}
func guarded(_ item: Alpha, _ b: Beta?) -> Int {
    guard let item = b else { return 0 }
    return item.score()
}
func loop(_ item: Alpha, _ b: [Beta]) -> Int {
    for item in b { return item.score() }
    return item.score()
}
func direct(_ item: Alpha) -> Int { return item.score() }
func second(_ item: Beta) -> Int { return item.score() }
"""
TYPES = """struct Alpha { func score() -> Int { 1 } }
struct Beta { func score() -> Int { 2 } }
"""
ENTRY = "Sources/Core/Caller.swift"
PROVIDER = "Sources/Core/Models/Types.swift"
DECOY = "Sources/Other/Types.swift"
INPUTS = {"Package.swift": MANIFEST, ENTRY: CALLER, PROVIDER: TYPES, DECOY: TYPES}
SIBLING = """final class Session {
    func ready() -> Bool { true }
    func update() -> Bool { !ready() }
}
extension Session { func current() -> Session? { self } }
func wrapped() -> Session? { nil }
"""
SIBLINGS = {**INPUTS, PROVIDER: TYPES + SIBLING + "extension Alpha { func extra() {} }\n",
            DECOY: TYPES + SIBLING}
SITES = {2: ("query", 2), 3: ("query", 1), 7: ("guarded", 2), 10: ("loop", 2),
         11: ("loop", 1), 13: ("direct", 1), 14: ("second", 2)}


def oracle(tree, tmp, siblings=False):
    # SwiftPM can run arbitrary code. Never accept a manifest or path argument
    # from an indexed repo. The only evaluated manifest is generated here.
    work = tmp / "compiler"
    shutil.copytree(tree, work)
    env = dict(os.environ, HOME=str(tmp), SWIFTPM_MODULECACHE_OVERRIDE=str(tmp / "cache"),
               CLANG_MODULE_CACHE_PATH=str(tmp / "cache"))
    result = sp.run(["swift", "package", "describe", "--type", "json"], cwd=work, env=env,
                    timeout=60, capture_output=True, check=True, text=True)
    spec = json.loads(result.stdout)
    targets = {t["name"]: sorted(t["path"] + "/" + s for s in t["sources"]) for t in spec["targets"]}
    if targets != {"Core": [ENTRY, PROVIDER], "Other": [DECOY]}:
        raise ValueError(f"unexpected SwiftPM membership: {targets}")
    print(json.dumps(targets), file=sys.stderr)
    run = sp.run(["swiftc", "-module-cache-path", tmp / "cache", "-module-name", "Core",
                  "-dump-ast", *targets["Core"]], cwd=work, env=env,
                 timeout=60, check=True, capture_output=True, text=True)
    if siblings:
        for module, path in (("Core", PROVIDER), ("Other", DECOY)):
            checked = run if module == "Core" else sp.run(
                ["swiftc", "-module-cache-path", tmp / "cache", "-module-name", module,
                 "-dump-ast", path], cwd=work, env=env, timeout=60, check=True,
                capture_output=True, text=True)
            refs = [line.strip() for line in (checked.stdout + checked.stderr).splitlines()
                    if "declref_expr " in line and f"location={path}:5:" in line
                    and f".ready()@{path}:4:" in line]
            if len(refs) != 1:
                raise ValueError(f"unverified {module} Session.ready binding: {refs}")
            print(refs[0], file=sys.stderr)
    expected = Counter()
    for line in (run.stdout + run.stderr).splitlines():
        if "declref_expr " not in line or ".score()@" not in line:
            continue
        print(line.strip(), file=sys.stderr)
        site = int(line.split(f"location={ENTRY}:")[1].split(":")[0])
        target = int(line.split(f".score()@{PROVIDER}:")[1].split(":")[0])
        expected[(SITES[site][0], site, PROVIDER, "score", target)] += 1
    if expected != Counter((fn, line, PROVIDER, "score", target)
                           for line, (fn, target) in SITES.items()):
        raise ValueError(f"unexpected Swift destinations: {expected}")
    return expected


def answers(db, native):
    files = {path for path, in db.execute("SELECT path FROM files")}
    if files != set(INPUTS):
        raise ValueError(f"file coverage changed: {files}")
    nodes = {i: (path, name, line) for i, path, name, line in db.execute(
        "SELECT id,path,name,start FROM symbols" if native else
        "SELECT id,file_path,name,start_line FROM nodes")}
    for provider in [PROVIDER, DECOY]:
        if sorted(n for path, name, n in nodes.values() if path == provider and name == "score") != [1, 2]:
            raise ValueError("provider or decoy missing")
    if Counter(name for path, name, n in nodes.values() if path == ENTRY and name in
               {f for f, _ in SITES.values()}) != Counter({f: 1 for f, _ in SITES.values()}):
        raise ValueError("incomplete or duplicate callers")
    calls = db.execute("SELECT src,dst,line FROM edges WHERE kind='calls'" if native else
                       "SELECT source,target,line FROM edges WHERE kind='calls'")
    return Counter((nodes[x][1], line, *nodes[y]) for x, y, line in calls if nodes[x][0] == ENTRY)


def sibling_answers(db, native):
    nodes = {i: (path, name, line) for i, path, name, line in db.execute(
        "SELECT id,path,name,start FROM symbols" if native else
        "SELECT id,file_path,name,start_line FROM nodes")}
    rows = db.execute("SELECT src,dst,kind,line FROM edges" if native else
                      "SELECT source,target,kind,line FROM edges")
    return Counter((*nodes[x], kind, line, *nodes[y]) for x, y, kind, line in rows
                   if nodes[x][0] in (PROVIDER, DECOY) and nodes[x][1] in
                   ("update", "current", "wrapped") and kind in ("calls", "references"))


def sibling_expected():
    return Counter((path, src, line, kind, line, path, dst, start)
                   for path in (PROVIDER, DECOY)
                   for src, line, kind, dst, start in [
                       ("update", 5, "calls", "ready", 4),
                       ("current", 7, "references", "Session", 3),
                       ("wrapped", 8, "references", "Session", 3)])


def run(args):
    inputs = SIBLINGS if args.siblings else INPUTS
    sites = {}
    commands = {"bloodgraph": [args.bin_dir.resolve() / "bloodgraph"]}
    if args.baseline_dir:
        commands["baseline"] = [args.baseline_dir.resolve() / "bloodgraph"]
    for pin, sha in PINS.items():
        repo = (args.builds / pin).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != sha:
            raise ValueError(f"wrong {pin} pin")
        commands[pin] = [args.node, repo / "dist/bin/codegraph.js"]
    rows = csv.writer(sys.stdout, lineterminator="\n")
    rows.writerow(["input_sha256", "engine", "caller", "line", "path", "method", "target",
                   "expected", "observed"])
    with TemporaryDirectory() as work:
        tmp = Path(work).resolve()
        tree = tmp / "tree"
        for name, body in inputs.items():
            (tree / name).parent.mkdir(exist_ok=True, parents=True)
            (tree / name).write_bytes(body.encode())
        sha = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        expected = oracle(tree, tmp, args.siblings)
        for label, cmd in commands.items():
            with indexed("bloodgraph" if label == "baseline" else label, cmd, tree, tmp / label) as (db, native):
                observed = answers(db, native)
                if args.siblings:
                    local = sibling_answers(db, native)
                    sites[label] = sorted(local.elements())
                    print(label, "sibling sites", sorted(local.items()), file=sys.stderr)
                    if label == "bloodgraph" and local != sibling_expected() and not args.diagnose:
                        raise ValueError("Swift target-local call or reference mismatch")
            for key in sorted(expected.keys() | observed.keys()):
                rows.writerow([sha, label, *key, expected[key], observed[key]])
            print(label, "correct", (expected & observed).total(), "missing",
                  (expected-observed).total(), "extra", (observed-expected).total(), file=sys.stderr)
            if label == "bloodgraph" and observed != expected and not args.diagnose:
                raise ValueError("Swift target mismatch; use --diagnose for comparisons")

        if args.siblings:
            with args.siblings.open("x") as output:
                json.dump({"input_sha256": sha, "observed": sites}, output, sort_keys=True, indent=2)
                output.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, required=True)
    parser.add_argument("--baseline-dir", type=Path)
    parser.add_argument("--builds", type=Path, required=True)
    parser.add_argument("--node", required=True)
    parser.add_argument("--siblings", type=Path, metavar="NEW_JSON",
                        help="add duplicate local names in sibling targets and an unrelated extension")
    parser.add_argument("--diagnose", action="store_true")
    run(parser.parse_args())
