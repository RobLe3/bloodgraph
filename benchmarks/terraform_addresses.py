"""Compare directory-local Terraform references with HashiCorp HCL traversals."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from language_cells import indexed

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/terraform"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observe(db, native, files):
    table, path, q, src, dst = (("symbols", "path", "q", "src", "dst") if native else
                               ("nodes", "file_path", "qualified_name", "source", "target"))
    paths = {r[0] for r in db.execute(f"SELECT DISTINCT {path} FROM {table}")}
    if paths != set(files):
        raise ValueError(f"unequal files {paths}")
    return Counter(db.execute(f"""SELECT a.{path},a.{q},b.{path},b.{q},e.line
        FROM edges e JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
        WHERE e.kind='references'"""))


def competing(commands, source, base):
    # The same two complete declarations trade file order. A module
    # with these duplicates has no unique target for any of the sites.
    for variant, name in (("earlier", "a.tf"), ("later", "z.tf")):
        tree = base / variant
        shutil.copytree(source, tree)
        (tree / name).write_text("\n" + (tree / "vars.tf").read_text())
        for engine, cmd in commands.items():
            with indexed(engine, cmd, tree, base / (variant + engine)) as (db, native):
                table, path, q, src, dst = (
                    ("symbols", "path", "q", "src", "dst") if native else
                    ("nodes", "file_path", "qualified_name", "source", "target"))
                inventory = Counter(db.execute(f"""SELECT {path},{q} FROM {table}
                    WHERE kind IN ('variable','constant','class','module') AND {path}!='out.tf'"""))
                addresses = ("local.prefix", "local.rows", "module.worker", "var.region",
                             "example_item.main", "data.example_item.main")
                if inventory != Counter((p, a) for p in (name, "vars.tf") for a in addresses):
                    raise ValueError(f"{engine}: incomplete declaration inventory")
                choices = sorted(db.execute(f"""SELECT a.{q},e.line,b.{path},b.{q}
                    FROM edges e JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
                    WHERE e.kind='references'"""))
            print(json.dumps(dict(engine=engine, variant=variant, choices=choices)))
            if engine == "bloodgraph" and choices:
                raise ValueError("ambiguous address resolved")


def run(args):
    if args.providers and args.conflicts:
        raise ValueError("the conflict layout requires the module oracle")
    source = FIXTURE / ("providers" if args.providers else "module")
    files = ("use.tf", "defs.tf") if args.providers else ("out.tf", "vars.tf")
    control = "provider-expected.txt" if args.providers else "expected.txt"
    out = sp.check_output([args.oracle.resolve()], cwd=source, text=True, timeout=10)
    if out != (FIXTURE / control).read_text():
        raise ValueError("the HCL traversals changed")
    expected = Counter((files[0], src, files[1], dst, int(line))
                       for src, dst, line in (r.split() for r in out.splitlines()))
    commands = {"bloodgraph": [args.bin_dir.resolve() / "bloodgraph"]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps(dict(oracle=digest(args.oracle), inputs={p.name: digest(p) for p in sorted(source.iterdir())},
                          worker=digest(args.bin_dir / "bloodgraph-worker"), pins=PINS)))
    with TemporaryDirectory() as tmp:
        for engine, cmd in commands.items():
            with indexed(engine, cmd, source, Path(tmp) / engine) as (db, native):
                actual = observe(db, native, files)
            if engine == "bloodgraph":
                passed = actual == expected
            print(json.dumps(dict(engine=engine, matched=sum((expected & actual).values()),
                                  missing=sorted((expected-actual).elements()),
                                  extra=sorted((actual-expected).elements()))))
        if args.conflicts:
            competing(commands, source, Path(tmp))
    if not passed:
        raise SystemExit("Terraform reference mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bin-dir", "builds", "oracle"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--node", required=True)
    parser.add_argument("--conflicts", action="store_true")
    parser.add_argument("--providers", action="store_true")
    run(parser.parse_args())
