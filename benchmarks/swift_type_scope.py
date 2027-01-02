"""Check class ownership, extensions and partial Swift expressions on macOS."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

LOCAL = """final class Session {
    static let count = 1
    func request() -> Int { Session.count }
}
extension Session { func current() -> Session? { self } }
func wrapped() -> Session? { nil }
func plain() -> Session { Session() }
func nested() -> [Session]? { nil }
"""
EXPECTED = [("Session::request", 3, 1), ("Session::current", 5, 1),
            ("wrapped", 6, 1), ("plain", 7, 1)]


def compiler(tmp):
    cases = {
        "Local.swift": (LOCAL, None),
        "Other.swift": ("final class Session {}\n", "invalid redeclaration of 'Session'"),
        "Unbound.swift": ("struct Owner { let forced: Int }\nfunc f() { y!.forced() }\n",
                          "cannot find 'y' in scope"),
        "Selector.swift": ("import Foundation\nfunc callback() {}\n"
                           "func register() -> Selector { #selector(callback) }\n",
                           "cannot refer to global function 'callback()'"),
    }
    for name, (body, error) in cases.items():
        (tmp / name).write_text(body)
        files = ["Local.swift", name] if name == "Other.swift" else [name]
        run = sp.run(["swiftc", "-module-cache-path", tmp / "cache", "-module-name", "Control",
                      "-typecheck", *files], cwd=tmp, text=True, capture_output=True, timeout=60)
        print(json.dumps({"files": files, "exit": run.returncode, "stderr": run.stderr}))
        if error is None and run.returncode or error and (run.returncode <= 0 or error not in run.stderr):
            raise ValueError(f"unexpected compiler decision for {files}")


def observe(tmp, label, directory):
    project = tmp / label
    project.mkdir()
    (project / "Local.swift").write_text(LOCAL)
    sp.run([directory.resolve() / "bloodgraph", "index", "--json"], cwd=project, check=True,
           env={"HOME": str(tmp), "PATH": ""}, timeout=30, capture_output=True)
    with closing(sqlite3.connect((project / ".bloodgraph/index.sqlite").as_uri() + "?mode=rw",
                                 uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        rows = db.execute("""SELECT a.q, e.line, b.start FROM edges e
            JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
            WHERE e.kind='references' AND b.q='Session' ORDER BY e.line""").fetchall()
        decls = db.execute("SELECT start FROM symbols WHERE q='Session' ORDER BY start").fetchall()
    print(json.dumps({"build": label, "references": rows, "declarations": decls}))
    if decls != [(1,), (5,)] or label == "candidate" and rows != EXPECTED:
        raise ValueError("unexpected declaration or reference identities")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, required=True)
    parser.add_argument("--baseline-dir", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        root = Path(work).resolve()
        compiler(root)
        if args.baseline_dir:
            observe(root, "baseline", args.baseline_dir)
        observe(root, "candidate", args.bin_dir)
