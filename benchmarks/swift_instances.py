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


def observe(work, cmd, bg):
    root, home = work / "source", work / "home"
    root.mkdir(parents=True)
    home.mkdir()
    (root / "Input.swift").write_text(SOURCE)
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
        return Counter(db.execute(f"""SELECT a.{start},e.line,b.{start} FROM edges e
            JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
            WHERE e.kind='calls'"""))


def main(args):
    binary = args.bin_dir.resolve() / "bloodgraph"
    commands = {"bloodgraph": [binary]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps({"swiftc": sp.check_output(["swiftc", "--version"], text=True).strip(),
                      "source": sha256(SOURCE.encode()).hexdigest(),
                      "worker": sha256((binary.parent / "bloodgraph-worker").read_bytes()).hexdigest()}))
    with TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        expected = oracle(work)
        for name, cmd in commands.items():
            actual = observe(work / name, cmd, name == "bloodgraph")
            print(json.dumps(dict(engine=name, expected=sorted(expected.elements()),
                                  observed=sorted(actual.elements()),
                                  missing=sorted((expected-actual).elements()),
                                  extra=sorted((actual-expected).elements()))))
            if name == "bloodgraph":
                passed = expected == actual
    if not passed:
        raise SystemExit("Swift instance dispatch differs from swiftc")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--builds", required=True, type=Path)
    parser.add_argument("--node", required=True)
    main(parser.parse_args())
