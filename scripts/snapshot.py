"""Cooperative export from a supplied SQLite connection. Never open a live project."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


def export(connection, root, revision, destination):
    """Call from the owning application on an idle connection it authorizes."""
    root = Path(root).resolve(strict=True)
    dest = Path(destination)
    if not root.is_dir() or dest.resolve().is_relative_to(root):
        raise ValueError("use a separate export location outside the project")
    if connection.in_transaction:
        raise ValueError("finish the producer transaction first")
    source = next(
        r[2] for r in connection.execute("PRAGMA database_list") if r[1] == "main"
    )
    db = root / ".codegraph" / "codegraph.db"
    if Path(source).resolve() != db or db.is_symlink() or db.parent.is_symlink():
        raise ValueError("connection does not belong to this workspace")
    if (
        dest.exists()
        or dest.is_symlink()
        or any(
            Path(str(dest) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")
        )
    ):
        raise FileExistsError(dest)
    # Publish only a closed standalone file, never a partial main DB. The
    # private staging directory owns any temporary SQLite files.
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / "snapshot.sqlite"
        with closing(sqlite3.connect(stage)) as output:
            connection.backup(output)
            # Check the copied schema, not a separate observation of a live DB.
            tables = {
                name
                for (name,) in output.execute(
                    "SELECT name FROM sqlite_schema WHERE type='table'"
                )
            }
            if (
                not {"schema_versions", "project_metadata", "nodes", "files", "edges"}
                <= tables
            ):
                raise ValueError(
                    "incomplete CodeGraph schema; no export created. "
                    "Leave the index in place and consult the owning session."
                )
            if output.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
                raise ValueError("could not checkpoint the export")
            output.execute(
                "CREATE TABLE bloodgraph_export(format INTEGER, root TEXT, revision TEXT)"
            )
            output.execute(
                "INSERT INTO bloodgraph_export VALUES(1,?,?)", (str(root), revision)
            )
            output.commit()
        for suffix in ("-wal", "-journal"):
            sidecar = Path(str(stage) + suffix)
            if sidecar.exists() and sidecar.stat().st_size:
                raise ValueError("uncheckpointed export")
        stage.chmod(0o600)
        os.link(stage, dest)
