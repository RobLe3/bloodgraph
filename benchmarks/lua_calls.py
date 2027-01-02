"""Check complete Lua and Luau call multisets. Parse reviewer inputs without execution."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import subprocess as sp
import shutil
from textwrap import dedent
import zipfile

from edit_guards import ARCHIVE, ROOT
from review_calls import arguments, compare

EXPECTED = Counter([
    ("ask_local", "entry.lua", "base_rate"),
    ("ask_unique", "tariff.lua", "extra_rate"),
    ("ask_shared", "tariff.lua", "zone_rate"),
])


def fixtures(archive, luau=False):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("unrecognized archive")
        with zipfile.ZipFile(f) as z:
            web = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_web.py"))
            code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_dynamic.py"))
            rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    call, = [n for n in ast.walk(code) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == "add" and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == "Lua"]
    fields, = [k.value for n in ast.walk(web) if isinstance(n, ast.Call)
               and any(k.arg == "language" and isinstance(k.value, ast.Constant)
                       and k.value.value == "Luau" for k in n.keywords)
               for k in n.keywords if k.arg == "files"]
    language = "Luau" if luau else "Lua"
    for variant in ("duplicate", "distinct"):
        files = {path: dedent(src).strip() + "\n" for path, src in zip(
            ("entry.lua", "tariff.lua", "other.lua"), map(ast.literal_eval, call.args[2:5]), strict=True)}
        if luau:
            files = ast.literal_eval(fields)
            if variant == "distinct":
                files["spare.luau"] = files["spare.luau"].replace("readFee", "readFeex")
        elif variant == "distinct":
            files["other.lua"] = files["other.lua"].replace("zone_rate", "zone_ratex")
        row, = [r for r in rows if r["language"] == language and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


LUAU = Counter([
    ("showBase", "panel.luau", "readBase"),
    ("showRate", "rates.luau", "readRate"),
    ("showFee", "rates.luau", "readFee"),
])


def verify(tree, evidence):
    evidence.mkdir()
    for path in sorted(tree.iterdir()):
        tool = (["luac", "-p", "-l", "-l"] if path.suffix == ".lua"
                else ["luau-compile", "--text", "-O0"])
        compiler = shutil.which(tool[0])
        if not compiler:
            raise ValueError(f"{tool[0]} not on PATH")
        result = sp.run([compiler, *tool[1:], path.name], cwd=tree,
                        env={"PATH": "", "HOME": str(evidence)}, capture_output=True,
                        timeout=5, check=True)
        (evidence / (path.name + ".ir")).write_bytes(result.stdout)


if __name__ == "__main__":
    args = arguments(__doc__)
    args.evidence.mkdir()
    root = args.evidence
    for language, entry, expected, compiler in (
        ("lua", "entry.lua", EXPECTED, "luac"),
        ("luau", "panel.luau", LUAU, "luau-compile"),
    ):
        args.evidence = root / language
        exe = shutil.which(compiler)
        if not exe:
            raise ValueError(f"{compiler} not on PATH")
        with open(exe, "rb") as binary:
            sha = hashlib.file_digest(binary, "sha256").hexdigest()
        compare(args, lambda z: fixtures(z, language == "luau"), verify, entry, expected,
                {"language": language, "compiler": sha})
