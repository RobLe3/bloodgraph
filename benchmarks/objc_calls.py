"""Check static Objective-C class receivers and selector implementations using Clang."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import subprocess as sp
import zipfile

from edit_guards import ARCHIVE, ROOT
from review_calls import arguments, compare

EXPECTED = Counter([
    ("mintHere", "Counter.m", "localStone"),
    ("mintFresh", "Quarry.m", "freshStone"),
    ("mintNamed", "Quarry.m", "commonStone"),
])


def fixtures(archive):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("unrecognized archive")
        with zipfile.ZipFile(f) as z:
            code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_static.py"))
            rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    call, = [n for n in ast.walk(code) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == "add" and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == "Objective-C"]
    for variant in ("duplicate", "distinct"):
        files = {path: src.strip() + "\n" for path, src in map(ast.literal_eval, call.args[1:4])}
        files.update(ast.literal_eval(call.args[5]))
        if variant == "distinct":
            files["Reserve.m"] = files["Reserve.m"].replace("commonStone", "commonStonex")
        row, = [r for r in rows if r["language"] == "Objective-C" and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


def walk(node):
    yield node
    for child in node.get("inner", []):
        yield from walk(child)


def verify(tree, evidence):
    evidence.mkdir()
    calls, definitions, declarations = Counter(), Counter(), Counter()
    for path in sorted(tree.glob("*.m")):
        result = sp.run(["clang", "-x", "objective-c", "-fsyntax-only", "-Werror",
                         "-Xclang", "-ast-dump=json", path.name],
                        cwd=tree, capture_output=True, timeout=15, check=True)
        (evidence / (path.name + ".ast")).write_bytes(result.stdout)
        for node in json.loads(result.stdout)["inner"]:
            kind = node["kind"]
            if kind in {"ObjCImplementationDecl", "ObjCInterfaceDecl"}:
                for method in node.get("inner", []):
                    if method["kind"] == "ObjCMethodDecl" and not method["instance"]:
                        target = (path.name, node["name"], method["name"])
                        if kind == "ObjCInterfaceDecl":
                            declarations[target] += 1
                        elif any(n["kind"] == "CompoundStmt" for n in method.get("inner", [])):
                            definitions[target] += 1
            if kind == "FunctionDecl":
                for expr in walk(node):
                    if expr["kind"] == "ObjCMessageExpr":
                        if expr["receiverKind"] != "class":
                            raise ValueError("not a class message")
                        calls[node["name"], expr["classType"]["qualType"], expr["selector"]] += 1
                    elif expr["kind"] == "CallExpr":
                        ref, = [n["referencedDecl"] for n in walk(expr) if n["kind"] == "DeclRefExpr"]
                        calls[node["name"], "", ref["name"]] += 1
    expected = Counter()
    for caller, path, selector in EXPECTED.elements():
        owner = "Quarry" if path == "Quarry.m" else ""
        if owner and (declarations["Counter.m", owner, selector] != 1
                      or definitions[path, owner, selector] != 1):
            raise ValueError("missing declaration or implementation")
        expected[caller, owner, selector] += 1
    if calls != expected:
        raise ValueError(f"unexpected compiler calls: {calls}")


if __name__ == "__main__":
    version = sp.check_output(["clang", "--version"], text=True).splitlines()[0]
    compare(arguments(__doc__), fixtures, verify, "Counter.m", EXPECTED, {"clang": version})
