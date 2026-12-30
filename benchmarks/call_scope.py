"""Audit call rows, endpoint sets and independent compiler positives."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from cold_scope import POLICY
from language_cells import indexed
from m1 import ROOT, PROJECTS, check_inputs, references


def oracle(args, project):
    data = sp.check_output(
        [
            args.node,
            ROOT / "benchmarks/import_sites.cjs",
            args.oracle.resolve() / "node_modules/typescript/lib/typescript.js",
            args.source.resolve(),
            project,
            args.control,
        ],
        timeout=180,
    )
    expected = set(map(tuple, json.loads(data)))
    if not expected:
        raise ValueError("empty positive control")
    return expected


def facts(db, native, files, *, owners=False):
    if {r[0] for r in db.execute("SELECT path FROM files")} != set(files):
        raise ValueError("file scope mismatch")
    nodes = {
        row[0]: row[1:]
        for row in db.execute(
            "SELECT id,path,name,start,col,kind FROM symbols"
            if native
            else "SELECT id,file_path,name,start_line,start_column,kind FROM nodes"
        )
    }
    pairs = Counter()
    sites = set()
    for src, dst, line in db.execute(
        "SELECT src,dst,line FROM edges WHERE kind IN ('calls','callback_calls')"
        if native
        else "SELECT source,target,line FROM edges WHERE kind='calls'"
    ):
        if src not in nodes or dst not in nodes:
            raise ValueError("orphaned edge")
        pairs[src, dst] += 1
        caller = nodes[src][1:3] if owners else ()
        sites.add((nodes[src][0], line, *caller, *nodes[dst][:3]))
    return nodes, pairs, sites


def owned_scores(project, label, expected, actual):
    """Match complete directed endpoints within independently selected source lines."""
    if not expected or any(len(x) != 7 for x in expected):
        raise ValueError("missing or malformed compiler control")
    scope = {x[:2] for x in expected}
    if len(scope) != len(expected):
        raise ValueError("ambiguous caller line")
    if any(len(x) != 7 for x in actual):
        raise ValueError("malformed call record")
    selected = {x for x in actual if x[:2] in scope}
    for ext in sorted({Path(x[0]).suffix for x in expected}):
        key = {x for x in expected if Path(x[0]).suffix == ext}
        found = {x for x in selected if Path(x[0]).suffix == ext}
        matches = key & found
        extras = found - key
        unexpected = {x[:2] for x in extras}
        yield dict(
            project=project,
            engine=label,
            caller_extension=ext,
            sites=len(key),
            exact=sum(x[:2] not in unexpected for x in matches),
            true_positive=len(matches),
            false_positive=len(extras),
            false_negative=len(key - matches),
            no_edge=len({x[:2] for x in key} - {x[:2] for x in found}),
        )


def compare(project, label, native, peer, expected, control="imports"):
    a, left, observed = native
    b, right, reference = peer
    if not expected or any(a[k] != b[k] for k in a.keys() & b.keys()):
        raise ValueError("missing key or mismatched node identity")
    shared = left.keys() & right.keys()
    hits = expected & observed
    other = expected & reference
    return dict(
        project=project,
        reference=label,
        native_rows=sum(left.values()),
        reference_rows=sum(right.values()),
        native_pairs=len(left),
        reference_pairs=len(right),
        shared=len(shared),
        only_native=len(left) - len(shared),
        only_reference=len(right) - len(shared),
        **{
            ("namespace_sites" if control == "namespaces" else "import_sites"): len(
                expected
            )
        },
        native_hits=len(hits),
        reference_hits=len(other),
        only_native_hits=len(hits - other),
        only_reference_hits=len(other - hits),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--project", choices=tuple(PROJECTS))
    parser.add_argument(
        "--control",
        choices=("imports", "namespaces", "owned", "members"),
        default="imports",
    )
    args = parser.parse_args()
    if args.control == "namespaces" and not args.project:
        parser.error("select a single project containing TypeScript namespace calls")
    manifest = check_inputs(args.source)
    commands = references(args)
    results = []
    for project in [args.project] if args.project else PROJECTS:
        expected = oracle(args, project)
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            source = base / "source"
            shutil.copytree(args.source / project, source)
            with (source / ".gitignore").open("x") as f:
                f.write(POLICY)
            observations = {}
            for label, cmd in commands.items():
                with indexed(label, cmd, source, base / label, timeout=600) as (
                    db,
                    native,
                ):
                    observations[label] = facts(
                        db,
                        native,
                        manifest[project]["files"],
                        owners=args.control in ("owned", "members"),
                    )
            if args.control in ("owned", "members"):
                for label, (_, _, actual) in observations.items():
                    results.extend(owned_scores(project, label, expected, actual))
                continue
            native = observations.pop("bloodgraph")
            for label, peer in observations.items():
                results.append(
                    compare(project, label, native, peer, expected, args.control)
                )
    out = csv.DictWriter(sys.stdout, fieldnames=list(results[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(results)


if __name__ == "__main__":
    main()
