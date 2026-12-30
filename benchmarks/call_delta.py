"""Audit changes outside the selected controls. Not an accuracy estimate."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from call_scope import facts
from cold_scope import POLICY
from language_cells import indexed
from m1 import PROJECTS, ROOT, check_inputs


def classify(sites, rows):
    calls = defaultdict(list)
    for file, line, target in rows:
        calls[file, line].append(tuple(target) if target else None)
    stats = Counter()
    for file, line, _, _, *dest in sites:
        options = calls[file, line]
        if tuple(dest) in options:
            stats["single" if len(options) == 1 else "among_multiple"] += 1
        elif not options or None in options:
            stats["unknown"] += 1
        else:
            stats["different"] += 1
    return {k: stats[k] for k in ("single", "among_multiple", "different", "unknown")}


def compare(args, project, files):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        source = base / "source"
        shutil.copytree(args.source / project, source)
        with (source / ".gitignore").open("x") as f:
            f.write(POLICY)

        def observe(folder, label):
            cmd = [str(folder.resolve() / "bloodgraph")]
            with indexed("bloodgraph", cmd, source, base / label, timeout=600) as (
                db,
                native,
            ):
                return facts(db, native, files, owners=True)[2]

        before = observe(args.previous, "before")
        after = observe(args.candidate, "after")
    selected = defaultdict(set)
    for file, line, *_ in before ^ after:
        selected[file].add(line)
    rows = json.loads(
        sp.check_output(
            [
                args.node,
                ROOT / "benchmarks/import_sites.cjs",
                args.oracle.resolve() / "node_modules/typescript/lib/typescript.js",
                args.source.resolve(),
                project,
                "call-targets",
            ],
            input=json.dumps([(p, sorted(lines)) for p, lines in selected.items()]),
            text=True,
            timeout=180,
        )
    )
    for label, sites in (("added", after - before), ("removed", before - after)):
        yield dict(
            project=project, change=label, sites=len(sites), **classify(sites, rows)
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "dist")
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    args = parser.parse_args()
    manifest = check_inputs(args.source)
    rows = [r for p in PROJECTS for r in compare(args, p, manifest[p]["files"])]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
