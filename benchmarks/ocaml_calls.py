"""Check OCaml compilation-unit applications against the compiler typed tree."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import re
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
import zipfile

from edit_guards import ARCHIVE, ROOT
from review_calls import arguments, compare

EXPECTED = Counter([
    ("nearcase", "panel.ml", "amber"),
    ("farcase", "paints.ml", "cobalt"),
    ("twincase", "paints.ml", "violet"),
])


def fixtures(archive):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("unrecognized archive")
        with zipfile.ZipFile(f) as z:
            code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_extended.py"))
            rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    call, = [n for n in ast.walk(code) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == "add" and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == "OCaml"]
    for variant in ("duplicate", "distinct"):
        files = {path: src.strip() + "\n" for path, src in zip(
            ast.literal_eval(call.args[1]), map(ast.literal_eval, call.args[2:5]), strict=True)}
        if variant == "distinct":
            files["archive.ml"] = files["archive.ml"].replace("violet", "violetx")
        row, = [r for r in rows if r["language"] == "OCaml" and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


def verify(tree, evidence):
    evidence.mkdir()
    with TemporaryDirectory() as work:
        for name in ("paints.ml", "archive.ml", "panel.ml"):
            shutil.copyfile(tree / name, work + "/" + name)
            result = sp.run(["ocamlc", "-nopervasives", "-nostdlib", "-stop-after", "typing",
                             "-dtypedtree", "-c", name], cwd=work, text=True, capture_output=True,
                            timeout=10, check=True)
            (evidence / (name + ".typed")).write_text(result.stderr)
    # Pin this tiny typed-tree shape, not the compiler's numeric identifier stamps.
    items = result.stderr.split("  structure_item ")[1:]
    table = {}
    for item in items:
        binding = re.search(r'Tpat_var "([^"]+)"', item)[1]
        table[binding.split("/")[0]] = (binding, item)
    if len(table) != 5 or result.stderr.count("Texp_apply") != 3:
        raise ValueError("unexpected application count")
    for caller, path, name in EXPECTED:
        item = table[caller][1]
        target = table[name][0] if path == "panel.ml" else "Paints!." + name
        if item.count("Texp_apply") != 1 or re.findall(r'Texp_ident "([^"]+)"', item) != [target]:
            raise ValueError("wrong compiler target: " + caller)
    quiet = table["quietcase"][1]
    param, = re.findall(r'Tpat_var "(amber/\d+)"', quiet)
    if param == table["amber"][0] or re.findall(r'Texp_ident "([^"]+)"', quiet) != [param]:
        raise ValueError("parameter is not a distinct binding")


if __name__ == "__main__":
    version = sp.check_output(["ocamlc", "-version"], text=True).strip()
    compare(arguments(__doc__), fixtures, verify, "panel.ml", EXPECTED, {"ocamlc": version},
            undiscovered=("baseline", "release", "development"))
