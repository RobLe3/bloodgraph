"""Verify PHP imports with OPcache and compare matched graphs without running project code."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import re
import subprocess as sp
from textwrap import dedent
import zipfile

from edit_guards import ARCHIVE, ROOT
from review_calls import arguments, compare

EXPECTED = Counter([
    ("ask_local", "entry.php", "base_rate"),
    ("ask_unique", "tariff.php", "extra_rate"),
    ("ask_shared", "tariff.php", "zone_rate"),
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
             isinstance(n.args[0], ast.Constant) and n.args[0].value == "PHP"]
    for variant in ("duplicate", "distinct"):
        files = {f"{stem}.php": dedent(ast.literal_eval(node)).strip() + "\n"
                 for stem, node in zip(("entry", "tariff", "other"), call.args[2:5], strict=True)}
        if variant == "distinct":
            files["other.php"] = files["other.php"].replace("zone_rate", "zone_ratex")
        row, = [r for r in rows if r["language"] == "PHP" and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


def verify(tree, evidence):
    # Compile each file independently, with no php.ini or project bootstrap.
    evidence.mkdir()
    ir = {}
    for path in sorted(tree.glob("*.php")):
        result = sp.run(["php", "-n", "-d", "opcache.enable_cli=1",
                         "-d", "opcache.file_update_protection=0",
                         "-d", "opcache.opt_debug_level=0x10000", "-r",
                         "exit(opcache_compile_file($argv[1]) ? 0 : 1);", str(path.resolve())],
                        cwd=tree, capture_output=True, text=True, timeout=15, check=True)
        ir[path.name] = result.stderr + result.stdout
        (evidence / (path.name + ".ir")).write_text(ir[path.name])
    entry = ir["entry.php"]
    if f'INCLUDE_OR_EVAL (require_once) string("{tree.resolve()}/tariff.php")' not in entry:
        raise ValueError("unverified provider path")
    for caller, path, target in [*EXPECTED, ("keep_value", None, None)]:
        body = entry.split("\n" + caller + ":\n")[1].split("\n\n")[0]
        names = re.findall(r'INIT_FCALL(?:_BY_NAME)? .*?string\("([^"]+)"\)', body)
        # String operands escape namespace separators; declaration labels do not.
        names = [json.loads('"' + operand + '"') for operand in names]
        name = "Tariff\\" + target if path == "tariff.php" else target
        if names != ([name] if name else []) or body.count("INIT_") != len(names):
            raise ValueError(f"unverified call in {caller}")
        if name and f"\n{name}:\n" not in ir[path]:
            raise ValueError(f"missing declaration for {name}")


def run(args):
    version = sp.check_output(["php", "-n", "-r", "echo PHP_VERSION;"], text=True)
    compare(args, fixtures, verify, "entry.php", EXPECTED, {"php": version})


if __name__ == "__main__":
    run(arguments(__doc__))
