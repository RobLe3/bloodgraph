"""Check the supplied C++17 fixtures using Clang's selected constructor types.

Only these fixed, header-free controls are supported. No generated code is run.
"""

from argparse import ArgumentParser
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

FIXTURES = Path(__file__).parent / "fixtures/cpp147"


def expected(source, ast):
    """Match the selected overload to a unique body in this namespace."""
    bodies = {}
    sites = []

    def line(offset):
        return source.count(b"\n", 0, offset) + 1

    def visit(node, ns="", caller=""):
        kind = node.get("kind")
        children = node.get("inner", [])
        if kind == "NamespaceDecl":
            ns = node["name"] + "::"
        if kind == "FunctionDecl":
            caller = ns + node["name"]
        if (
            kind == "CXXConstructorDecl"
            and not node.get("isImplicit")
            and any(x["kind"] == "CompoundStmt" for x in children)
        ):
            key = ns + node["name"], node["type"]["qualType"]
            if key in bodies:
                raise ValueError(f"duplicate body: {key}")
            bodies[key] = line(node["loc"]["offset"])
        if caller.endswith("collect") and "ctorType" in node:
            if kind not in ("CXXConstructExpr", "CXXTemporaryObjectExpr"):
                raise ValueError(kind)
            ty = node["type"].get("desugaredQualType", node["type"]["qualType"])
            ty = ty.removesuffix("<int>")
            site = line(node["range"]["begin"]["offset"])
            sites.append((caller, site, ty, node["ctorType"]["qualType"]))
        for child in children:
            visit(child, ns, caller)

    visit(ast)
    return sorted(
        (owner, site, ty + "::" + ty.split("::")[-1], bodies[ty, signature])
        for owner, site, ty, signature in sites
    )


def calls(db):
    return sorted(
        db.execute("""
       SELECT a.q,e.line,b.q,b.start FROM edges e
       JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
       WHERE e.kind IN ('calls','callback_calls') AND b.kind != 'constant'
    """)
    )


def run(folder):
    exe = (folder / "bloodgraph").resolve()
    for name in ("local", "shadows"):
        path = FIXTURES / (name + ".cpp")
        src = path.read_bytes()
        ast = json.loads(
            sp.check_output(
                [
                    "clang++",
                    "-std=c++17",
                    "-fsyntax-only",
                    "-Xclang",
                    "-ast-dump=json",
                    str(path),
                ],
                timeout=20,
            )
        )
        want = expected(src, ast)
        if len(want) != {"local": 11, "shadows": 0}[name]:
            raise ValueError("unexpected compiler control count")
        with TemporaryDirectory() as work:
            root = Path(work).resolve()
            (root / path.name).write_bytes(src)
            sp.run(
                [exe, "index"], cwd=root, check=True, capture_output=True, timeout=30
            )
            index = root / ".bloodgraph/index.sqlite"
            wal = Path(str(index) + "-wal")
            if wal.exists() and wal.stat().st_size:
                raise ValueError("uncheckpointed index")
            with closing(
                sqlite3.connect(index.as_uri() + "?immutable=1", uri=True)
            ) as db:
                got = calls(db)
                if db.execute(
                    "SELECT COUNT(*) FROM files WHERE error != ''"
                ).fetchone()[0]:
                    raise ValueError("diagnostic in control")
        print(
            json.dumps(
                dict(
                    fixture=name,
                    source_sha256=sha256(src).hexdigest(),
                    expected=want,
                    actual=got,
                )
            )
        )
        if got != want:
            raise ValueError(f"{name}: constructor calls differ")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, default=Path("dist"))
    run(parser.parse_args().bin_dir)
