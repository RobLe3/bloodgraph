"""Exercise both real producers, only in disposable roots owned by this test."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from coexist import BG, client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from focus import Focus, resume, Unavailable  # noqa: E402
from snapshot import export  # noqa: E402
from parity import BASE, RELEASE  # noqa: E402


def check(cmd, revision, extraction):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "project"
        home = base / "home"
        home.mkdir()
        root.mkdir()
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        (root / "app.ts").write_text(
            "export function freshMarker() { return 7 }\nexport function app() { return freshMarker() }\n"
        )
        sp.run(
            cmd + ["init", "--local-only", "-y", "."],
            cwd=root,
            env=env,
            check=True,
            capture_output=True,
            timeout=60,
        )
        db = root / ".codegraph/codegraph.db"
        snap = base / "export.sqlite"
        other = base / "other"
        other.mkdir()
        shutil.copyfile(root / "app.ts", other / "app.ts")

        def run(*args, work=root, fail=False):
            response = sp.run(
                [ROOT / "dist/bloodgraph", *args, "--json"],
                cwd=work,
                env=dict(env, PATH=""),
                capture_output=True,
                text=True,
                timeout=15,
            )
            if fail:
                assert response.returncode != 0, response.stdout
                return response.stderr
            assert not response.returncode, response.stderr
            return json.loads(response.stdout)

        def fingerprint():
            return {
                p.name: sha256(p.read_bytes()).hexdigest()
                for p in (db, db.with_name("codegraph.db-wal"), snap)
            }

        with closing(sqlite3.connect(db)) as writer:
            assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
            writer.execute("PRAGMA wal_autocheckpoint=0")
            assert writer.execute(
                "SELECT value FROM project_metadata WHERE key='indexed_with_extraction_version'"
            ).fetchone()[0] == str(extraction)
            writer.execute("CREATE TABLE verification(x INTEGER)")
            writer.execute("INSERT INTO verification VALUES(42)")
            writer.commit()
            assert db.with_name("codegraph.db-wal").stat().st_size > 0
            export(writer, root, revision, snap)
            with closing(
                sqlite3.connect(snap.as_uri() + "?immutable=1", uri=True)
            ) as copy:
                assert copy.execute("SELECT x FROM verification").fetchone() == (42,)
            before = fingerprint()
            denied = run("import-codegraph", snap, work=other, fail=True)
            assert "workspace" in denied, denied
            assert not (other / ".bloodgraph").exists()
            assert "detached" in run("import-codegraph", db, fail=True)
            for i, statement in enumerate(
                [
                    "UPDATE bloodgraph_export SET revision='unsupported'",
                    "UPDATE project_metadata SET value='building' WHERE key='index_state'",
                    "INSERT OR REPLACE INTO project_metadata VALUES('synthesis_pending','1',0)",
                    "UPDATE nodes SET file_path='../app.ts'",
                    "UPDATE files SET content_hash='not-current'",
                    "DELETE FROM nodes WHERE kind='function'",
                ]
            ):
                broken = base / f"bad-{i}.sqlite"
                shutil.copyfile(snap, broken)
                with closing(sqlite3.connect(broken)) as changed:
                    changed.execute(statement)
                    changed.commit()
                reason = run("import-codegraph", broken, fail=True)
                expected = [
                    "unknown producer",
                    "incomplete",
                    "incomplete",
                    "invalid snapshot graph",
                    "stale",
                    "invalid snapshot graph",
                ]
                assert expected[i] in reason, (i, reason)
                assert not (root / ".bloodgraph").exists()
            sidecar = base / "export.sqlite-wal"
            sidecar.touch()
            assert "sidecars" in run("import-codegraph", snap, fail=True)
            sidecar.unlink()
            (root / "added.ts").write_text("function other() {}")
            assert "file set" in run("import-codegraph", snap, fail=True)
            (root / "added.ts").unlink()
            report = run("import-codegraph", snap)
            assert report["files"] == 1 and report["extraction"] == extraction, report
            assert run("callees", "app")[0]["name"] == "freshMarker"
            assert "return 7" in run("node", "freshMarker")[0]["body"]
            run("import-codegraph", snap, fail=True)
            assert run("status")["next_sync"] == "full rebuild"
            with client(
                [BG, "serve", "--mcp", "--compat", "codegraph", "--fresh"],
                root,
                dict(env, PATH="", CODEGRAPH_MCP_TOOLS="explore,node"),
            ) as send:
                req = {
                    "name": "codegraph_explore",
                    "arguments": {"query": "freshMarker"},
                }
                assert "return 7" in send("tools/call", req, 3)["content"][0]["text"]
                focus = Focus(root, "app.ts", 1, "freshMarker")

                def refresh(start):
                    ids = iter((start, start + 1))

                    def call(tool, params):
                        return send(
                            "tools/call", dict(name=tool, arguments=params), next(ids)
                        )

                    return resume(
                        focus,
                        root=root,
                        approve=lambda target: target == focus,
                        call=call,
                    )

                assert "return 7" in refresh(10)
                source = root / "app.ts"
                original = source.read_bytes()
                source.write_bytes(original.replace(b"return 7", b"return 8"))
                assert send("tools/call", req, 4)["isError"]
                try:
                    refresh(12)
                except Unavailable:
                    pass
                else:
                    raise AssertionError("imported source reused after edit")
                assert run("status")["origin"] == "codegraph"
                source.write_bytes(original)
                assert "return 7" in refresh(14)
                assert "return 7" in send("tools/call", req, 5)["content"][0]["text"]
            target = root / ".bloodgraph/index.sqlite"
            with closing(sqlite3.connect(target)) as imported:
                imported.execute(
                    "CREATE TRIGGER reject_test BEFORE INSERT ON symbols BEGIN SELECT RAISE(ABORT,'test rollback'); END"
                )
                imported.commit()
            assert "test rollback" in run("sync", fail=True)
            assert run("status")["origin"] == "codegraph"
            assert run("callees", "app")[0]["name"] == "freshMarker"
            with closing(sqlite3.connect(target)) as imported:
                imported.execute("DROP TRIGGER reject_test")
                imported.commit()
            assert run("sync")["changed"] == 1
            assert "origin" not in run("status")
            assert run("sync")["changed"] == 0
            assert run("callees", "app")[0]["name"] == "freshMarker"
            assert before == fingerprint()
            assert writer.execute("SELECT x FROM verification").fetchone() == (42,)
            print(
                "Passed WAL snapshot, scope, rejection and rebuild:",
                extraction,
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default="node")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    args = parser.parse_args()
    check(["codegraph"], RELEASE, 30)
    check([args.node, args.oracle.resolve() / "dist/bin/codegraph.js"], BASE, 31)
