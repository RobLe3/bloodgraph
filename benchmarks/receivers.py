"""Compare complete call sets with the compiler on the receiver controls."""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from language_cells import indexed
from m1 import ROOT, references

TREE = ROOT / "tests/fixtures/receivers"


def read_edges(db, native):
    return set(
        db.execute(
            """SELECT a.path,a.start,a.name,b.path,b.start,b.name FROM edges e
        JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst WHERE e.kind IN ('calls','callback_calls')"""
            if native
            else """SELECT a.file_path,a.start_line,a.name,b.file_path,b.start_line,b.name FROM edges e
        JOIN nodes a ON a.id=e.source JOIN nodes b ON b.id=e.target WHERE e.kind='calls'"""
        )
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    args = parser.parse_args()
    args.oracle = args.oracle.resolve()
    data = sp.check_output(
        [
            args.node,
            ROOT / "tests/receiver_oracle.cjs",
            args.oracle / "node_modules/typescript/lib/typescript.js",
            TREE,
        ],
        timeout=30,
    )
    expected = set(map(tuple, json.loads(data)))
    if len(expected) != 11:
        raise ValueError("fixture changed")
    with TemporaryDirectory() as tmp:
        for label, cmd in references(args).items():
            with indexed(label, cmd, TREE, Path(tmp).resolve() / label) as (db, native):
                actual = read_edges(db, native)
                print(
                    label,
                    f"{len(actual & expected)}/{len(expected)}",
                    "extra",
                    len(actual - expected),
                )
                for kind, misses in [
                    ("missing", expected - actual),
                    ("unexpected", actual - expected),
                ]:
                    for case in sorted(misses):
                        print(kind, *case)
                if native:
                    passed = expected == actual
    if not passed:
        raise SystemExit("receiver fixture differs from TypeScript")


if __name__ == "__main__":
    main()
