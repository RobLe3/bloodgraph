"""Check Tcl commands against Tcl_ParseCommand without evaluating application code."""
import ast
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import zipfile

from edit_guards import ARCHIVE, ROOT
from review_calls import arguments, compare

EXPECTED = Counter([
    ("nearcase", "panel.tcl", "amber"),
    ("farcase", "paints.tcl", "cobalt"),
    ("twincase", "paints.tcl", "violet"),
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
             isinstance(n.args[0], ast.Constant) and n.args[0].value == "Tcl"]
    for variant in ("duplicate", "distinct"):
        files = {path: src.strip() + "\n" for path, src in zip(
            ast.literal_eval(call.args[1]), map(ast.literal_eval, call.args[2:5]), strict=True)}
        if variant == "distinct":
            files["archive.tcl"] = files["archive.tcl"].replace("violet", "violetx")
        row, = [r for r in rows if r["language"] == "Tcl" and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


def verify(tree, evidence, parser):
    evidence.mkdir()
    tokens = {}
    for path in sorted(tree.glob("*.tcl")):
        result = sp.run([parser], input=path.read_text(), text=True, capture_output=True,
                        timeout=5, check=True)
        (evidence / (path.name + ".tokens")).write_text(result.stdout)
        tokens[path.name] = result.stdout.splitlines()
    # Check the literal providers and callers separately. The paths in
    # EXPECTED are a source judgement, not a Tcl runtime trace.
    expected = ["0 command source", "0 name paints.tcl"]
    for proc, site in [("amber", None), ("nearcase", "2 command amber"),
                       ("farcase", "2 command ::paints::cobalt"),
                       ("twincase", "2 command ::paints::violet"),
                       ("quietcase", "1 variable $amber")]:
        expected.extend(["0 command proc", "0 name " + proc, "1 command return"])
        if site:
            expected.append(site)
    if tokens["panel.tcl"] != expected:
        raise ValueError("unexpected Tcl caller script")
    for ns, names in [("paints", ["cobalt", "violet"]),
                      ("archive", ["violet" if evidence.name == "duplicate" else "violetx"])]:
        expected = ["0 command namespace", "0 name " + ns]
        for name in names:
            expected.extend(["1 command proc", "1 name " + name, "2 command return"])
        if tokens[ns + ".tcl"] != expected:
            raise ValueError("unexpected namespace: " + ns)


if __name__ == "__main__":
    args = arguments(__doc__)
    with TemporaryDirectory() as work:
        parser = Path(work) / "parser"
        sp.run(["cc", "-Wno-deprecated-declarations", Path(__file__).with_name("tcl_tokens.c"),
                "-ltcl", "-o", parser], check=True)
        version = sp.check_output([parser, "--version"], text=True).strip()
        compare(args, fixtures, lambda t, e: verify(t, e, parser), "panel.tcl", EXPECTED,
                {"tcl": version}, undiscovered=("baseline", "release", "development"))
