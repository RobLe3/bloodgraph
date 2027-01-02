"""Reconstruct the archived Pascal files from literal data, not executable helpers."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import zipfile

from edit_guards import ARCHIVE, ROOT, digest
from review_calls import arguments, compare

EXPECTED = Counter([
    ("nearcase", "panel.pas", "amber"),
    ("farcase", "paints.pas", "cobalt"),
    ("twincase", "paints.pas", "violet"),
])


def unit(name, entries):
    interface = [f"unit {name};", "{$mode objfpc}", "interface"]
    if name == "panel":
        interface.append("uses paints;")
    body = ["implementation"]
    for fn, value in entries:
        args = "amber: Integer" if fn == "quietcase" else ""
        header = f"function {fn}({args}): Integer;"
        interface.append(header)
        body += [header, "begin", f"  Result := {value};", "end;"]
    return "\n".join(interface + body + ["end.", ""])


def fixtures(archive):
    if digest(archive) != ARCHIVE:
        raise ValueError("unrecognized archive")
    with zipfile.ZipFile(archive) as z:
        code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_extended.py"))
        rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    data = [unit(*map(ast.literal_eval, node.args)) for node in ast.walk(code)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "pas"]
    for variant in ("duplicate", "distinct"):
        files = dict(zip(("panel.pas", "paints.pas", "archive.pas"), data, strict=True))
        if variant == "distinct":
            files["archive.pas"] = files["archive.pas"].replace("violet", "violetx")
        row, = [r for r in rows if r["language"] == "Pascal" and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "panel.pas", EXPECTED, {})
