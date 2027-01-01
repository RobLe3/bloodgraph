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

from call_scope import facts, oracle, owned_scores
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


def preservation(project, control, expected, before, after):
    """Compare exact site identities, not just totals that can hide swaps."""

    def exact(graph):
        # Share the main scorer's validation and reject competing endpoints.
        scores = list(owned_scores(project, control, expected, graph))
        scope = {x[:2] for x in expected}
        extras = {x for x in graph - expected if x[:2] in scope}
        conflicts = {x[:2] for x in extras}
        hits = {x for x in expected & graph if x[:2] not in conflicts}
        if len(hits) != sum(r["exact"] for r in scores):
            raise ValueError("inconsistent exact-site count")
        return hits, extras

    old, old_extra = exact(before)
    new, new_extra = exact(after)
    for ext in sorted({Path(x[0]).suffix for x in expected}):

        def count(sites):
            return sum(Path(x[0]).suffix == ext for x in sites)

        yield dict(
            project=project,
            control=control,
            caller_extension=ext,
            sites=count(expected),
            previous=count(old),
            candidate=count(new),
            gained=count(new - old),
            lost=count(old - new),
            added_extras=count(new_extra - old_extra),
            removed_extras=count(old_extra - new_extra),
        )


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
    if args.preservation:
        for control in ("owned", "members"):
            options = argparse.Namespace(**vars(args), control=control)
            yield from preservation(
                project, control, oracle(options, project), before, after
            )
        return
    selected = defaultdict(set)
    for file, line, *_ in before ^ after:
        selected[file].add(line)
    mode = "call-implementations" if args.implementations else "call-targets"
    rows = json.loads(
        sp.check_output(
            [
                args.node,
                ROOT / "benchmarks/import_sites.cjs",
                args.oracle.resolve() / "node_modules/typescript/lib/typescript.js",
                args.source.resolve(),
                project,
                "call-spans" if args.spans else mode,
            ],
            input=json.dumps([(p, sorted(lines)) for p, lines in selected.items()]),
            text=True,
            timeout=180,
        )
    )
    changes = (("added", after - before), ("removed", before - after))
    if args.spans:
        # Keep every candidate, including unknown and repeated targets.
        # A unique compatible expression is not an edge-to-span join.
        expressions = defaultdict(list)
        for file, line, target, start, end in rows:
            expressions[file, line].append(dict(start=start, end=end, target=target))
        for label, sites in changes:
            for site in sorted(sites):
                yield dict(project=project, change=label, site=site,
                           expressions=expressions[site[:2]])
        return
    for label, sites in changes:
        yield dict(
            project=project,
            change=label,
            sites=len(sites),
            **({"diagnostic": "implementation"} if args.implementations else {}),
            **classify(sites, rows),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "dist")
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    reports = parser.add_mutually_exclusive_group()
    reports.add_argument(
        "--implementations",
        action="store_true",
        help="separate diagnostic: use the unique overload body where available; not an exact signature score",
    )
    reports.add_argument(
        "--preservation",
        action="store_true",
        help="rescore compiler development controls and fail on lost answers or new extras",
    )
    reports.add_argument(
        "--spans",
        action="store_true",
        help="JSONL review of changed lines with compiler UTF-16 expression spans; not a score",
    )
    args = parser.parse_args()
    manifest = check_inputs(args.source)
    rows = [r for p in PROJECTS for r in compare(args, p, manifest[p]["files"])]
    if args.spans:
        for row in rows:
            print(json.dumps(row))
        return
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if args.preservation and any(r["lost"] or r["added_extras"] for r in rows):
        sys.exit("lost exact site or new competing target; inspect the full delta")


if __name__ == "__main__":
    main()
