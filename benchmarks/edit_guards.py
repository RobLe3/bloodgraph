"""Recheck the reviewed format-108 synthetic edits, without running kit code."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import zipfile

from competitive import PINS
from language_cells import indexed

ARCHIVE = "5caa37e579a6c8cc9abc1690f03610f1d51b5edc0eb0136405bca9f15b0a3d42"
ROOT = "Bloodgraph-108-Evidence/b108/quick/"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def cases(archive):
    # Only the reviewed, dependency-free inputs. Never extract or import scripts.
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != ARCHIVE:
            raise ValueError("unrecognized archive")
        with zipfile.ZipFile(f) as z:
            local = json.loads(z.read(ROOT + "isolate.json"))
            mixed = json.loads(z.read(ROOT + "packages.json"))
    for row in local:
        yield row["language"], "edited" if row["guard"] else "original", row["files"]
    for lang, row in mixed.items():
        yield lang, "mixed", row["sources"]


def targets(lang, variant):
    if lang == "Rust":
        return "lib.rs", [("mintFresh", "quarry.rs", "freshStone"),
                          ("mintNamed", "quarry.rs", "commonStone")]
    java = lang == "Java"
    entry, same = ("host/Counter.java", "host/Same.java") if java else ("counter.go", "same.go")
    pairs = [("local", same, "first"), ("clash", same, "second")]
    if variant == "mixed":
        remote = "rates/Remote.java" if java else "rates/remote.go"
        pairs += [("foreign", remote, "third" if java else "Third"),
                  ("direct", remote, "fourth" if java else "Fourth")]
    return entry, pairs


def compile_case(tree, tmp, lang, entry, pairs):
    env = dict(os.environ, HOME=str(tmp), GOTOOLCHAIN="local", GOENV="off", GOWORK="off")
    for key in ("JAVA_TOOL_OPTIONS", "JDK_JAVAC_OPTIONS", "_JAVA_OPTIONS", "GOFLAGS"):
        env.pop(key, None)

    def invoke(cmd):
        return sp.run(cmd, cwd=tree, env=env, timeout=30, capture_output=True, text=True)

    def build():
        if lang == "Rust":
            return invoke(["rustc", "--edition=2021", "--crate-type=lib", "--emit=mir",
                           "-o", tmp / "check.mir", entry])
        if lang == "Java":
            return invoke(["javac", "-proc:none", "-d", tmp, *sorted(tree.glob("*/*.java"))])
        package = "example.com/tally"
        compile_go = ["go", "tool", "compile"]
        other = invoke(compile_go + ["-p", package + "/rates", "-pack", "-o",
                                     tmp / "rates.a", "rates/remote.go"])
        other.check_returncode()
        config = tmp / "importcfg"
        config.write_text(f"packagefile {package}/rates={tmp}/rates.a\n")
        return invoke(compile_go + ["-p", package, "-importcfg", config, "-o",
                                    tmp / "tally.o", entry, "same.go"])

    # Every name has one call in the entry. Renaming just that declaration
    # must break that call, even when a decoy with the same spelling remains.
    for pair in [None, *pairs]:
        if pair:
            _, dest, name = pair
            path = tree / dest
            source = path.read_text()
            if source.count(name + "(") != 1:
                raise ValueError("ambiguous mutation")
            path.write_text(source.replace(name + "(", "missing("))
        try:
            result = build()
        finally:
            if pair:
                path.write_text(source)
        log = result.stdout + result.stderr
        print(json.dumps([lang, pair, result.returncode, log]), file=sys.stderr)
        if not pair:
            result.check_returncode()
        elif result.returncode <= 0 or name not in log or Path(entry).name not in log:
            raise ValueError(f"{lang}: compiler did not reject {pair}")


def run(args):
    readers = {"baseline": args.baseline_dir, "bloodgraph": args.bin_dir}
    commands = {k: [p.resolve() / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(archive=ARCHIVE, pins=PINS, workers={
        k: digest(p / "bloodgraph-worker") for k, p in readers.items()})))
    for lang, variant, files in cases(args.archive):
        entry, pairs = targets(lang, variant)
        with TemporaryDirectory() as td:
            tmp = Path(td)
            tree = tmp / "src"
            for rel, text in files.items():
                p = tree / rel
                p.parent.mkdir(exist_ok=True, parents=True)
                p.write_text(text)
            compile_case(tree, tmp, lang, entry, pairs)
            for label, cmd in commands.items():
                engine = "bloodgraph" if label in readers else label
                with indexed(engine, cmd, tree, tmp / label) as (db, bg):
                    nodes = {k: (p, n) for k, p, n in db.execute(
                        "SELECT id,path,name FROM symbols" if bg else
                        "SELECT id,file_path,name FROM nodes")}
                    edges = db.execute("SELECT src,dst FROM edges WHERE kind='calls'" if bg else
                                       "SELECT source,target FROM edges WHERE kind='calls'")
                    observed = Counter((nodes[x][1], *nodes[y]) for x, y in edges
                                       if nodes[x][0] == entry and nodes[x][1] in {q[0] for q in pairs})
                    expected = Counter(pairs)
                    print(json.dumps(dict(language=lang, variant=variant, engine=label,
                                          matched=sum((expected & observed).values()),
                                          missing=sorted((expected-observed).elements()),
                                          extra=sorted((observed-expected).elements()))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "baseline-dir", "bin-dir", "builds"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
