"""Audit the single planned change to edge provenance across format 58 -> 59."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path

from candidate_cost import identity
from graph_equivalence import TABLES, compare_table, indexed_pair
from m1 import ROOT, PROJECTS, check_inputs


def provenance(before, after):
    """Only lexical calls can move from general resolution (1) to pass 4."""
    if [db.execute("PRAGMA user_version").fetchone()[0] for db in (before, after)] != [
        58,
        59,
    ]:
        raise ValueError("expected formats 58 and 59")
    if after.execute(
        "SELECT COUNT(*) FROM project_identity WHERE slot=1 AND length(owner)=64"
    ).fetchone() != (1,):
        raise ValueError("missing workspace identity")
    old = Counter(before.execute("SELECT * FROM edges"))
    new = Counter(after.execute("SELECT * FROM edges"))
    moved = new - old
    if any(row[-1] != 4 or row[3] not in ("calls", "callback_calls") for row in moved):
        raise ValueError("unexplained new edges")
    if old - new != Counter({(*r[:-1], 1): n for r, n in moved.items()}):
        raise ValueError("missing or changed endpoints, multiplicities or priorities")
    return moved.total()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    args = parser.parse_args()
    builds = [args.previous.resolve(), args.candidate.resolve()]
    pins = list(map(identity, builds))
    manifest = check_inputs(args.source)
    for project in (*PROJECTS, "matrix"):
        with indexed_pair(project, builds, args.source, args.repo, manifest) as (
            graphs,
            warnings,
        ):
            counts = {t: compare_table(*graphs, t) for t in TABLES if t != "edges"}
            print(
                json.dumps(
                    dict(
                        project=project,
                        lexical=provenance(*graphs),
                        builds=pins,
                        diagnostics=warnings,
                        counts=counts,
                    )
                ),
                flush=True,
            )
    if pins != list(map(identity, builds)):
        raise ValueError("binaries changed")


if __name__ == "__main__":
    main()
