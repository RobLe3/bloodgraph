"""Swift direct-call control. Compare source sites and declaration lines, including duplicates."""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS

SOURCE = """func valid() -> Bool { false }
final class Editor {
    func valid() -> Bool { true }
    func save() -> Bool { !valid() || valid() }
    func test(valid: () -> Bool) -> Bool { valid() }
    func confirm() -> Bool { self.valid() }
    func check(_ input: Bool) throws -> Bool { input }
    func run() throws -> Bool { try !check(true) }
    func rows(in page: Int) -> [Int] { [page] }
    func refresh() -> [Int] {
        let rows = rows(in: 1).map { $0 + 1 }
        return rows
    }
}
struct Badge {
    func valid() -> Bool { false }
    func show() -> Bool { valid() }
}
"""


def oracle(work):
    (work / "Input.swift").write_text(SOURCE)
    ast = sp.check_output(["swiftc", "-typecheck", "-dump-ast", "Input.swift"],
                          cwd=work, text=True, timeout=30)
    # Swift may dump both the original and the processed initializer.
    # Collapse the same expression, not two columns on one line.
    sites = {}
    parameter = False
    for line in ast.splitlines():
        if "(declref_expr " not in line:
            continue
        match = re.search(r'location=.*?Input.swift:(\d+):(\d+) .*decl="(.+?)@.*?Input.swift:(\d+):', line)
        if not match:
            continue
        use, column, symbol, target = match.groups()
        if use == "5" and symbol.endswith(".test(valid:).valid"):
            parameter = True
        if not re.search(r'\.(valid|check|rows)(\(.*?\))?$', symbol) or target not in {"1","3","7","9","16"}:
            continue
        site = int(use), int(column)
        if sites.setdefault(site, int(target)) != int(target):
            raise ValueError(f"conflicting declarations at {site}")
    callers = {4: 4, 6: 6, 8: 8, 11: 10, 17: 17}
    if not parameter or Counter(line for line, _ in sites) != Counter([4, 4, 6, 8, 11, 17]):
        raise ValueError(f"unexpected compiler evidence: {parameter}, {sites}")
    return Counter((callers[line], line, target) for (line, _), target in sites.items())


def value_oracle(work, source):
    """Use compiler-selected declarations, not the engines' function-ref guesses."""
    (work / "Values.swift").write_text(source)
    ast = sp.check_output(["swiftc", "-typecheck", "-dump-ast", "Values.swift"],
                          cwd=work, text=True, timeout=30)
    # This fixture has one declaration of each type. Lines identify callers;
    # explicitly distinguish the two declarations on line 18 by name.
    sites = {}
    negatives = set()
    for line in ast.splitlines():
        if "declref_expr " not in line:
            continue
        match = re.search(r'location=.*?Values.swift:(\d+):(\d+) .*decl="(.+?)@.*?Values.swift:(\d+):', line)
        if not match:
            continue
        use, column, symbol, target = match.groups()
        use, target = int(use), int(target)
        if use in (16, 17, 19) and target == use and "function_ref=unapplied" in line:
            negatives.add(use)
            continue
        if target in (1, 2, 3, 18) and "function_ref=unapplied" in line:
            kind = "references"
        elif target in (4, 5, 40) and "function_ref=single" in line:
            kind = "calls"
        elif target == 20 and ".Packet.init(" in symbol:
            kind = "instantiates"
        else:
            continue
        owner = 6 if use in range(7, 13) else 20 if use == 22 else use
        # The AST repeats processed initializers but two columns are two sites.
        edge = owner, use, target, kind
        if sites.setdefault((use, column), edge) != edge:
            raise ValueError(f"conflicting call evidence: {line}")
    expected = Counter(sites.values())
    if negatives != {16, 17, 19} or sum(expected.values()) != 18:
        raise ValueError(f"unrecognized Swift AST: {negatives}, {expected}")
    for proof, edge in [
        (r'func_decl .*Values.swift:26:.*"make\(\)" .*-> State"', (26, 26, 24, "references")),
        (r'type_expr type="Packet.Type" location=.*Values.swift:29:', (28, 29, 20, "references")),
        (r'type_expr type="State.Type" location=.*Values.swift:30:', (28, 30, 24, "references")),
        (r'id="Listener" bind=".*Panel.Listener@.*Values.swift:34:', (33, 35, 34, "references")),
    ]:
        if not re.search(proof, ast):
            raise ValueError(f"missing compiler evidence: {edge}")
        expected[edge] += 1
    return expected


def stored_oracle(work, source):
    """Check SwiftUI property binding against the installed Apple SDK, not a stand-in."""
    (work / "Screen.swift").write_text(source)
    ast = sp.check_output(["swiftc", "-typecheck", "-dump-ast", "Screen.swift"],
                          cwd=work, text=True, timeout=30)
    for proof in (
        r'member_ref_expr type="@lvalue Document" location=.*Screen.swift:12:41 .*Screen.document@.*Screen.swift:10:',
        r'declref_expr .*location=.*Screen.swift:12:50 .*Document.refresh\(\)@.*Screen.swift:6:.*function_ref=single',
    ):
        if not re.search(proof, ast):
            raise ValueError(f"unrecognized SwiftUI compiler evidence: {proof}")
    return Counter([(11, 12, 6)])


def shadow_oracle(work, source):
    (work / "Shadow.swift").write_text(source)
    ast = sp.check_output(["swiftc", "-typecheck", "-dump-ast", "Shadow.swift"],
                          cwd=work, text=True, timeout=30)
    for proof in (
        r'member_ref_expr type="Local" location=.*Shadow.swift:5:.*Screen.State@.*Shadow.swift:4:',
        r'func_decl .*Shadow.swift:9:.*"current\(\)" .*-> Nested.State"',
    ):
        if not re.search(proof, ast):
            raise ValueError(f"unrecognized shadow binding: {proof}")
    return Counter([(5, 5, 4), (9, 9, 8)])


def observe(work, cmd, bg, source, filename):
    root, home = work / "source", work / "home"
    root.mkdir(parents=True)
    home.mkdir()
    (root / filename).write_text(source)
    args = ["index"] if bg else ["init", "--local-only", "-y", "."]
    sp.run(cmd + args, cwd=root, capture_output=True, check=True, timeout=30,
           env=dict(os.environ, HOME=str(home), CODEGRAPH_NO_DOWNLOAD="1",
                    CODEGRAPH_NO_DAEMON="1", CODEGRAPH_NO_UPDATE_CHECK="1",
                    CODEGRAPH_NO_WATCH="1", CODEGRAPH_TELEMETRY="0"))
    path = root / (".bloodgraph/index.sqlite" if bg else ".codegraph/codegraph.db")
    wal = Path(str(path) + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ValueError("uncheckpointed index")
    with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
        table, start, src, dst = (("symbols", "start", "src", "dst") if bg else
                                  ("nodes", "start_line", "source", "target"))
        if filename == "Shadow.swift":
            return Counter(db.execute(f"""SELECT a.{start},e.line,b.{start} FROM edges e
                JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
                WHERE e.kind='references' AND a.name='current'"""))
        if filename == "Screen.swift":
            # Score the computed property only. Constructor kind is separate.
            return Counter(db.execute(f"""SELECT a.{start},e.line,b.{start} FROM edges e
                JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
                WHERE e.kind='calls' AND a.name='body'"""))
        if filename == "Values.swift":
            # Line 18 declares both nested and its local handle. A recursive
            # self-reference must not earn credit for the local function.
            for caller, target, owner, name in db.execute(f"""
                    SELECT a.{start},b.{start},a.name,b.name FROM edges e
                    JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
                    WHERE e.kind IN ('calls','instantiates','references')
                      AND (a.{start}=18 OR b.{start}=18)"""):
                if (caller == 18 and owner != "nested") or (target == 18 and name != "handle"):
                    raise ValueError(f"unexpected same-line endpoint: {owner} -> {name}")
            return Counter(db.execute(f"""SELECT a.{start},e.line,b.{start},e.kind FROM edges e
                JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
                WHERE e.kind IN ('calls','instantiates','references')"""))
        return Counter(db.execute(f"""SELECT a.{start},e.line,b.{start} FROM edges e
            JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
            WHERE e.kind='calls'"""))


def main(args):
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures/swift"
    filename = args.fixture
    source = SOURCE if filename == "Input.swift" else (fixtures / filename).read_text()
    binary = args.bin_dir.resolve() / "bloodgraph"
    commands = {"bloodgraph": [binary]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps({"swiftc": sp.check_output(["swiftc", "--version"], text=True).strip(),
                      "source": sha256(source.encode()).hexdigest(),
                      "worker": sha256((binary.parent / "bloodgraph-worker").read_bytes()).hexdigest()}))
    with TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        checks = {"Screen.swift": stored_oracle, "Shadow.swift": shadow_oracle,
                  "Values.swift": value_oracle}
        expected = checks[filename](work, source) if filename in checks else oracle(work)
        for name, cmd in commands.items():
            actual = observe(work / name, cmd, name == "bloodgraph", source, filename)
            print(json.dumps(dict(engine=name, expected=sorted(expected.elements()),
                                  observed=sorted(actual.elements()),
                                  missing=sorted((expected-actual).elements()),
                                  extra=sorted((actual-expected).elements()))))
            if name == "bloodgraph":
                passed = expected == actual
    if not passed:
        raise SystemExit("Swift relationships differ from swiftc")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--builds", required=True, type=Path)
    parser.add_argument("--node", required=True)
    suite = parser.add_mutually_exclusive_group()
    parser.set_defaults(fixture="Input.swift")
    suite.add_argument("--shadow", action="store_const", const="Shadow.swift", dest="fixture",
                       help="compare member shadowing of file-level types")
    suite.add_argument("--stored", action="store_const", const="Screen.swift", dest="fixture", help="compare SwiftUI stored-property dispatch with Xcode")
    suite.add_argument("--values", action="store_const", const="Values.swift", dest="fixture", help="compare callable values, types and direct calls")
    main(parser.parse_args())
