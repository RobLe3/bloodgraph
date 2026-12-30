"""Attribute main database bytes in paired fresh indexes, not WAL or peak disk use."""

import argparse
import csv
from pathlib import Path
import sys

from candidate_cost import identity
from graph_equivalence import indexed_pair
from m1 import ROOT, PROJECTS, check_inputs


def usage(db):
    page = db.execute("PRAGMA page_size").fetchone()[0]
    size = page * db.execute("PRAGMA page_count").fetchone()[0]
    free = page * db.execute("PRAGMA freelist_count").fetchone()[0]
    objects = {
        name: (allocated, payload, unused)
        for name, allocated, payload, unused in db.execute(
            "SELECT name,sum(pgsize),sum(payload),sum(unused) FROM dbstat GROUP BY name"
        )
    }
    objects["<free>"] = (free, 0, free)
    if sum(v[0] for v in objects.values()) != size:
        raise ValueError("unaccounted database pages")
    return objects


def changes(project, previous, candidate):
    for name in sorted(previous.keys() | candidate.keys()):
        old, new = (side.get(name, (0, 0, 0)) for side in (previous, candidate))
        yield dict(
            project=project,
            object=name,
            previous=old[0],
            candidate=new[0],
            delta=new[0] - old[0],
            payload_delta=new[1] - old[1],
            unused_delta=new[2] - old[2],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "dist")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    args = parser.parse_args()
    folders = [args.previous.resolve(), args.candidate.resolve()]
    builds = list(map(identity, folders))
    if builds[0] == builds[1]:
        raise ValueError("identical binaries")
    manifest = check_inputs(args.source)
    rows = []
    for project in PROJECTS:
        with indexed_pair(project, folders, args.source, None, manifest) as (graphs, _):
            rows.extend(changes(project, *map(usage, graphs)))
    if builds != list(map(identity, folders)):
        raise ValueError("binaries changed during replay")
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
