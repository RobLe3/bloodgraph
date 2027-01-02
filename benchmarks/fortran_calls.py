"""Reconstruct free-form review sources from literal data, never run archive code."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import zipfile

from edit_guards import ARCHIVE, ROOT, digest
from review_calls import arguments, compare

EXPECTED = Counter([
    ("nearcase", "panel.f90", "amber"),
    ("farcase", "paints.f90", "cobalt"),
    ("twincase", "paints.f90", "violet"),
])


def module(call):
    name, entries = map(ast.literal_eval, call.args)
    lines = ["module " + name]
    if name == "panel":
        lines.append("use paints, only: cobalt, violet")
    lines.extend(["implicit none", "contains"])
    for proc, expr in entries:
        dummy = "amber" if proc == "quietcase" else ""
        lines.append(f"integer function {proc}({dummy})")
        if dummy:
            lines.append("integer, intent(in) :: amber")
        lines.extend([f"{proc} = {expr}", "end function " + proc])
    return "\n".join([*lines, "end module " + name, ""])


def fixtures(archive):
    if digest(archive) != ARCHIVE:
        raise ValueError("unrecognized archive")
    with zipfile.ZipFile(archive) as z:
        code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_extended.py"))
        rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    call, = [n for n in ast.walk(code) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == "add" and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == "Fortran"]
    for variant in ("duplicate", "distinct"):
        files = dict(zip(("panel.f90", "paints.f90", "archive.f90"),
                         map(module, call.args[2:5]), strict=True))
        if variant == "distinct":
            files["archive.f90"] = files["archive.f90"].replace("violet", "violetx")
        row, = [r for r in rows if r["language"] == "Fortran" and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "panel.f90", EXPECTED, {},
            undiscovered=("baseline", "release", "development"))
