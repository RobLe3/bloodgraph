"""Check complete Bash call multisets. Parse reviewer inputs without execution."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import subprocess as sp
from textwrap import dedent
import zipfile

from edit_guards import ARCHIVE, ROOT
from review_calls import arguments, compare

EXPECTED = Counter([
    ("ask_local", "entry.sh", "base_rate"),
    ("ask_unique", "tariff.sh", "extra_rate"),
    ("ask_shared", "tariff.sh", "zone_rate"),
])


def fixtures(archive):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("unrecognized archive")
        with zipfile.ZipFile(f) as z:
            code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_dynamic.py"))
            rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    call, = [n for n in ast.walk(code) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == "add" and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == "Bash"]
    for variant in ("duplicate", "distinct"):
        files = {path: dedent(src).strip() + "\n" for path, src in zip(
            ("entry.sh", "tariff.sh", "other.sh"), map(ast.literal_eval, call.args[2:5]), strict=True)}
        if variant == "distinct":
            files["other.sh"] = files["other.sh"].replace("zone_rate", "zone_ratex")
        row, = [r for r in rows if r["language"] == "Bash" and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


def verify(tree, evidence):
    evidence.mkdir()
    for path in sorted(tree.glob("*.sh")):
        result = sp.run(["/bin/bash", "--noprofile", "--norc", "-n"], input=path.read_bytes(),
                        env={"PATH": "", "HOME": str(evidence)}, cwd=evidence, capture_output=True,
                        timeout=5, check=True)
        (evidence / (path.name + ".syntax")).write_bytes(result.stderr)


if __name__ == "__main__":
    version = sp.check_output(["/bin/bash", "--version"], env={}, text=True).splitlines()[0]
    compare(arguments(__doc__), fixtures, verify, "entry.sh", EXPECTED, {"bash": version},
            undiscovered=("baseline", "release", "development"))
