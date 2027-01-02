"""Measure both object and instance destinations on the compiled JVM controls."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from edit_guards import digest
from language_cells import indexed

ROOT = Path(__file__).resolve().parents[1] / "tests/fixtures/jvm"
LANGUAGES = {"Kotlin": "kt", "Scala": "scala"}


def expected(ext):
    # javap in jvm_objects.scope verifies Prices.rate(), Prices.rate(int)
    # and Tariff.rate(). Keep the two zero-argument methods distinct.
    return Counter((src+"."+ext, caller, "Prices."+ext, "rate", line)
                   for src, caller, line in (
                       ("Use", "live", 3), ("Use", "counted", 4), ("Alias", "quote", 3),
                       ("Use", "shadow", 7), ("Use", "masked", 7), ("Use", "bill", 7)))


def run(args):
    readers = {"baseline": args.baseline_dir, "bloodgraph": args.bin_dir}
    commands = {k: [p.resolve() / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    sources = {f.name: f for f in sorted(ROOT.glob("*/*"))}
    if set(sources) != {stem+"."+s for s in LANGUAGES.values() for stem in ("Use", "Alias", "Prices")}:
        raise ValueError("unexpected project contents")
    print(json.dumps(dict(pins=PINS, sources={n: digest(f) for n, f in sources.items()},
                          workers={k: digest(p / "bloodgraph-worker") for k, p in readers.items()})))
    for layout in ("Kotlin", "Scala", "mixed"):
        with TemporaryDirectory() as td:
            tmp = Path(td)
            tree = tmp / "src"
            tree.mkdir()
            files = [n for n, f in sources.items() if layout in ("mixed", f.parent.name)]
            for name in files:
                shutil.copyfile(sources[name], tree / name)
            for label, cmd in commands.items():
                with indexed("bloodgraph" if label in readers else label, cmd, tree, tmp/label) as (db, bg):
                    if {p for p, in db.execute("SELECT path FROM files")} != set(files):
                        raise ValueError("coverage mismatch")
                    nodes = {i: (p, n, line) for i, p, n, line in db.execute(
                        "SELECT id,path,name,start FROM symbols" if bg else
                        "SELECT id,file_path,name,start_line FROM nodes")}
                    edges = db.execute(
                        "SELECT src,dst FROM edges WHERE kind IN ('calls','callback_calls')" if bg else
                        "SELECT source,target FROM edges WHERE kind='calls'")
                    actual = Counter((*nodes[x][:2], *nodes[y]) for x, y in edges)
                    for lang, suffix in LANGUAGES.items():
                        if layout not in (lang, "mixed"):
                            continue
                        have = Counter({k: n for k, n in actual.items() if k[0].endswith("."+suffix)})
                        want = expected(suffix)
                        print(json.dumps(dict(engine=label, layout=layout, language=lang,
                                              matched=sum((want & have).values()),
                                              missing=sorted((want-have).elements()),
                                              extra=sorted((have-want).elements()))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline-dir", "bin-dir", "builds"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    run(parser.parse_args())
