"""Reject a performance-only change if a stored graph row differs."""

import argparse
from contextlib import closing, ExitStack, contextmanager
import csv
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory

from candidate_cost import identity
from cold_scope import POLICY
from language_depth import corpus
from m1 import ROOT, PROJECTS, check_inputs
from pilot import invoke

TABLES = (
    "files",
    "symbols",
    "edges",
    "refs",
    "bindings",
    "static_members",
    "next_roots",
    "workspace_entries",
)


def compare_table(left, right, name):
    if name not in TABLES:
        raise ValueError("unexpected graph table")
    if name == "workspace_entries":
        # Format 57 could not express workspace bindings. It is equivalent
        # only to an empty mapping; never skip a missing v58 table.
        versions = [
            db.execute("PRAGMA user_version").fetchone()[0] for db in (left, right)
        ]
        if 57 in versions:
            for db, version in zip((left, right), versions):
                fields = [
                    r[1] for r in db.execute("PRAGMA table_info(workspace_entries)")
                ]
                if version == 57 and not fields:
                    continue
                if version != 58 or fields != ["owner", "name", "target"]:
                    raise ValueError("unexpected workspace schema")
                if db.execute("SELECT 1 FROM workspace_entries LIMIT 1").fetchone():
                    raise ValueError("workspace mappings changed")
            return 0
    cursors = []
    schema = None
    for db in (left, right):
        cols = db.execute(f"PRAGMA table_info({name})").fetchall()
        if not cols or (schema is not None and cols != schema):
            raise ValueError(f"{name}: missing table or changed columns")
        schema = cols
        order = ",".join(str(i + 1) for i in range(len(cols)))
        cursors.append(db.execute(f"SELECT * FROM {name} ORDER BY {order}"))
    count = 0
    while True:
        before, after = (cur.fetchmany(2048) for cur in cursors)
        if before != after:
            raise ValueError(
                f"{name}: row or multiplicity changed in block starting at {count}"
            )
        if not before:
            return count
        count += len(before)


@contextmanager
def indexed_pair(project, folders, source, repo, manifest):
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        root = Path(tmp).resolve()
        src = root / "input"
        if project == "matrix":
            paths = set(corpus(repo, src))
        else:
            paths = set(manifest[project]["files"])
            shutil.copytree(source / project, src)
            with (src / ".gitignore").open("x") as f:
                f.write(POLICY)
        graphs = []
        for i, folder in enumerate(folders):
            work = root / str(i)
            home = root / f"home{i}"
            home.mkdir()
            shutil.copytree(src, work)
            invoke([folder / "bloodgraph", "index"], work, home)
            uri = (work / ".bloodgraph/index.sqlite").as_uri() + "?mode=rw"
            db = stack.enter_context(closing(sqlite3.connect(uri, uri=True)))
            db.execute("PRAGMA query_only=ON")
            if (
                not paths
                or {p for (p,) in db.execute("SELECT path FROM files")} != paths
            ):
                raise ValueError(f"{project}: file coverage changed")
            graphs.append(db)
        warnings = [
            db.execute("SELECT count(*) FROM files WHERE error!=''").fetchone()[0]
            for db in graphs
        ]
        if any(warnings) and project != "matrix":
            raise ValueError(f"{project}: incomplete source snapshot")
        yield graphs, warnings[0]


def replay(project, folders, source, repo, manifest):
    with indexed_pair(project, folders, source, repo, manifest) as (graphs, warnings):
        counts = {t: compare_table(*graphs, t) for t in TABLES}
        return dict(project=project, **counts, diagnostics=warnings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", type=Path, default=ROOT / "dist")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--repo", type=Path, default=ROOT.parent / "codegraph")
    args = parser.parse_args()
    folders = [args.previous.resolve(), args.candidate.resolve()]
    builds = list(map(identity, folders))
    if builds[0] == builds[1]:
        raise ValueError("identical binaries")
    manifest = check_inputs(args.source)
    rows = [
        replay(project, folders, args.source, args.repo, manifest)
        for project in (*PROJECTS, "matrix")
    ]
    if builds != list(map(identity, folders)):
        raise ValueError("binaries changed during replay")
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
