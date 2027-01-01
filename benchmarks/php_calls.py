"""Verify PHP imports with OPcache and compare matched graphs without running project code."""
import argparse
import ast
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory
from textwrap import dedent
import zipfile

from competitive import PINS
from edit_guards import ARCHIVE, ROOT, digest
from language_cells import indexed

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
    readers = {"baseline": args.baseline_dir, "bloodgraph": args.bin_dir}
    commands = {k: [p.resolve() / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(archive=ARCHIVE, pins=PINS, workers={
        k: digest(p / "bloodgraph-worker") for k, p in readers.items()},
        php=sp.check_output(["php", "-n", "-r", "echo PHP_VERSION;"], text=True))))
    args.evidence.mkdir()
    for variant, files in fixtures(args.archive):
        with TemporaryDirectory() as td:
            tmp = Path(td)
            tree = tmp / "src"
            tree.mkdir()
            for rel, text in files.items():
                (tree / rel).write_text(text)
            verify(tree, args.evidence / variant)
            for label, cmd in commands.items():
                engine = "bloodgraph" if label in readers else label
                with indexed(engine, cmd, tree, tmp / label) as (db, bg):
                    if {p for p, in db.execute("SELECT path FROM files")} != set(files):
                        raise ValueError("file coverage mismatch")
                    nodes = {i: (p, n) for i, p, n in db.execute(
                        "SELECT id,path,name FROM symbols" if bg else
                        "SELECT id,file_path,name FROM nodes")}
                    edges = db.execute("SELECT src,dst FROM edges WHERE kind='calls'" if bg else
                                       "SELECT source,target FROM edges WHERE kind='calls'")
                    actual = Counter((*nodes[x], *nodes[y]) for x, y in edges)
                    expected = Counter(("entry.php", *row) for row in EXPECTED.elements())
                    print(json.dumps(dict(engine=label, variant=variant,
                                          matched=sum((expected & actual).values()),
                                          missing=sorted((expected-actual).elements()),
                                          extra=sorted((actual-expected).elements()))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "baseline-dir", "bin-dir", "builds", "evidence"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
