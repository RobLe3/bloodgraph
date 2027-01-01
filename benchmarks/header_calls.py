"""Reproduce the 12 dependency-free C and C++ review controls, without running kit code."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory
import zipfile

from competitive import PINS
from edit_guards import ARCHIVE, ROOT, digest
from language_cells import indexed


def verify(tree, suffix, case):
    # Compile and link, but never execute, even the synthetic programs.
    cpp = suffix == "cpp"
    cc, standard = ("clang++", "-std=c++17") if cpp else ("clang", "-std=c17")
    entry = "counter." + suffix
    ir = sp.check_output([cc, standard, "-O0", "-S", "-emit-llvm", entry, "-o", "-"],
                         cwd=tree, text=True, timeout=20)
    prefix = "_ZN6quarry" if case["namespace"] else ""
    for caller, _, target in case["truth"]:
        name = f"_Z{len(caller)}{caller}v" if cpp else caller
        callee = (f"{prefix}{len(target)}{target}Ev" if prefix else
                  f"_Z{len(target)}{target}v" if cpp else target)
        body, = re.findall(r"^define [^\n]*@" + name + r"\(\).*?^}", ir, re.S | re.M)
        if re.findall(r"\bcall\b[^\n]*?@(\w+)\(", body) != [callee]:
            raise ValueError(f"unverified {caller}")
    main = tree.parent / ("main." + suffix)
    main.write_text("int mintFresh(void); int mintNamed(void);"
                    "int main(void){return mintFresh()!=23 || mintNamed()!=37;}")
    sp.run([cc, standard, *sorted(tree.glob("*." + suffix)), main,
            "-o", tree.parent / "check"], check=True, timeout=30)
    return ir


def run(args):
    if digest(args.archive) != ARCHIVE:
        raise ValueError("unrecognized archive")
    with zipfile.ZipFile(args.archive) as z:
        cases = json.loads(z.read(ROOT + "headers.json"))
    readers = {"baseline": args.baseline_dir, "bloodgraph": args.bin_dir}
    commands = {k: [p.resolve() / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(archive=ARCHIVE, pins=PINS, workers={
        k: digest(p / "bloodgraph-worker") for k, p in readers.items()})))
    args.evidence.mkdir()
    for i, case in enumerate(cases):
        with TemporaryDirectory() as td:
            tmp = Path(td)
            tree = tmp / "src"
            tree.mkdir()
            for rel, text in case["files"].items():
                (tree / rel).write_text(text)
            suffix = "c" if case["language"] == "C" else "cpp"
            (args.evidence / f"{i}.ll").write_text(verify(tree, suffix, case))
            expected = Counter(map(tuple, case["truth"]))
            for label, cmd in commands.items():
                engine = "bloodgraph" if label in readers else label
                with indexed(engine, cmd, tree, tmp / label) as (db, bg):
                    nodes = {k: (p, n) for k, p, n in db.execute(
                        "SELECT id,path,name FROM symbols" if bg else
                        "SELECT id,file_path,name FROM nodes")}
                    edges = db.execute("SELECT src,dst FROM edges WHERE kind='calls'" if bg else
                                       "SELECT source,target FROM edges WHERE kind='calls'")
                    actual = Counter((nodes[x][1], *nodes[y]) for x, y in edges
                                     if nodes[x][0] == "counter." + suffix)
                    print(json.dumps(dict(language=case["language"], namespace=case["namespace"],
                                          style=case["style"], engine=label,
                                          matched=sum((expected & actual).values()),
                                          missing=sorted((expected-actual).elements()),
                                          extra=sorted((actual-expected).elements()))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "baseline-dir", "bin-dir", "builds", "evidence"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
