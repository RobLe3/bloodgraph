"""Small application/vendor controls for declarations and directed calls, not speed."""

from argparse import ArgumentParser
from contextlib import closing, contextmanager
import csv
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from m1 import ROOT, references

EXTENSIONS = ("ts", "tsx", "js", "jsx", "rs", "blood", "rb")


def fixture(ext, group):
    prefix = ("app" if group == "src" else "dependency") + "_" + ext + "_"
    leaf, entry, decoy = [prefix + name for name in ("leaf", "entry", "unused")]
    if ext == "rb":
        source = f"""class {prefix.title().replace("_", "")}
  def {leaf}
    7
  end
  def {entry}
    self.{leaf}()
  end
  def {decoy}
    3
  end
end
"""
        lines = (2, 5, 8)
    elif ext == "blood":
        source = f"""namespace cases

pub fn {leaf}() -> u64 {{ 7 }}
pub fn {entry}() -> u64 {{ {leaf}() }}
pub fn {decoy}() -> u64 {{ 3 }}
"""
        lines = (3, 4, 5)
    elif ext == "rs":
        source = f"""pub fn {leaf}() -> u32 {{ 7 }}
pub fn {entry}() -> u32 {{ {leaf}() }}
pub fn {decoy}() -> u32 {{ 3 }}
"""
        lines = (1, 2, 3)
    else:
        decl = ": number" if ext in ("ts", "tsx") else ""
        call = leaf + "()"
        if ext in ("tsx", "jsx"):
            call = "<span>{" + call + "}</span>"
        source = f"""export function {leaf}(){decl} {{ return 7; }}
export function {entry}() {{ return {call}; }}
export function {decoy}(){decl} {{ return 3; }}
"""
        lines = (1, 2, 3)
    return source, dict(zip((leaf, entry, decoy), lines, strict=True)), (entry, leaf)


def compile_examples(tree, base, args):
    # The source strings above are authored here, never read from a user's repo.
    def run(*cmd, cwd=base):
        sp.run(cmd, cwd=cwd, check=True, timeout=60,stdout=sys.stderr)

    js = []
    for group in ("src", "vendor"):
        stem = tree / group
        run(
            "rustc",
            "--edition=2021",
            "--crate-type=lib",
            "--emit=metadata",
            stem / "case.rs",
            "-o",
            base / (group + ".rmeta"),
        )
        run("ruby", "-c", stem / "case.rb")
        js.extend(stem / ("case." + ext) for ext in ("ts", "tsx", "js", "jsx"))
    run(
        args.node,
        args.oracle / "node_modules/typescript/bin/tsc",
        "--allowJs",
        "--checkJs",
        "--noEmit",
        "--skipLibCheck",
        "--jsx",
        "preserve",
        "--target",
        "es2022",
        *js,
    )
    package = base / "blood-fixture"
    (package / "src").mkdir(parents=True)
    (package / "package.blood").write_text(
        'Package { name: "cases", version: "0.0.0", toolchain: "0.0.28", entry: "cases.main", src: "src" }'
    )
    (package / "src/main.blood").write_text(
        "namespace cases\n\npub fn main() -> u8 { 0 }\n"
    )
    for group in ("src", "vendor"):
        shutil.copyfile(
            tree / group / "case.blood", package / "src" / (group + ".blood")
        )
    run("blood", "check", cwd=package)


def score(db, native, group, ext, item):
    file = f"{group}/case.{ext}"
    _, expected, (caller, callee) = item
    data = db.execute(
        (
            "SELECT id,name,start FROM symbols WHERE path=?"
            if native
            else "SELECT id,name,start_line FROM nodes WHERE file_path=?"
        ),
        [file],
    ).fetchall()
    ids = {key for key, name, ln in data if name in expected}
    # Match the entire local named neighborhood including unexpected files.
    graph = db.execute(
        """SELECT a.id,b.id,a.name,b.name FROM edges e
        JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst WHERE e.kind IN ('calls','callback_calls')"""
        if native
        else """SELECT a.id,b.id,a.name,b.name FROM edges e
        JOIN nodes a ON a.id=e.source JOIN nodes b ON b.id=e.target WHERE e.kind='calls'"""
    )
    edges = {(a, b, x, y) for a, b, x, y in graph if a in ids or b in ids}
    correct = [(key, name) for key, name, ln in data if expected.get(name) == ln]
    exact = {name for name in expected if sum(n == name for k, n in correct) == 1}
    matches = sum(
        a in ids and b in ids and x == caller and y == callee for a, b, x, y in edges
    )
    return dict(
        declarations=len(exact),
        expected_declarations=3,
        call=int(matches == 1),
        extra=len(edges) - int(matches > 0),
        exact=int(len(exact) == 3 and len(ids) == 3 and len(edges) == matches == 1),
    )


@contextmanager
def indexed(label, cmd, tree, base, *, timeout=60, diagnose=False):
    native = label == "bloodgraph"
    home = base / "home"
    home.mkdir(parents=True)
    work = base / "work"
    shutil.copytree(tree, work)
    env = dict(
        os.environ,
        HOME=str(home),
        CODEGRAPH_TELEMETRY="0",
        CODEGRAPH_NO_DAEMON="1",
        CODEGRAPH_NO_UPDATE_CHECK="1",
    )
    if native:
        env["PATH"] = ""
    result = sp.run(
        cmd + (["index"] if native else ["init", "--local-only", "-y", "."]),
        cwd=work,
        env=env,
        capture_output=True,
        check=True,
        text=True,
        timeout=timeout,
    )
    if native and json.loads(result.stdout)["incomplete"] and not diagnose:
        raise ValueError("incomplete native fixture")
    file = work / (".bloodgraph/index.sqlite" if native else ".codegraph/codegraph.db")
    with closing(sqlite3.connect(file.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        yield db, native


def compare(label, cmd, tree, base, cases):
    with indexed(label, cmd, tree, base) as (db, native):
        for (group, ext), item in cases.items():
            row = dict(engine=label, group=group, language=ext)
            if not native and ext == "blood":
                yield dict(**row, coverage="not applicable")
                continue
            present = db.execute(
                "SELECT count(*) FROM files WHERE path=?", [f"{group}/case.{ext}"]
            ).fetchone()[0]
            yield dict(
                **row,
                coverage="indexed" if present else "not indexed",
                **score(db, native, group, ext, item),
            )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    args = parser.parse_args()
    args.oracle = args.oracle.resolve()
    engines = references(args)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "tree"
        cases = {}
        for group in ("src", "vendor"):
            (tree / group).mkdir(parents=True)
            for ext in EXTENSIONS:
                cases[group, ext] = fixture(ext, group)
                (tree / group / ("case." + ext)).write_text(cases[group, ext][0])
        compile_examples(tree, base, args)
        rows = [
            row
            for label, cmd in engines.items()
            for row in compare(label, cmd, tree, base / label, cases)
        ]
    out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)


if __name__ == "__main__":
    main()
