"""Count unnecessary binding writes and WAL bytes on a disposable dense edit.

Run once per binary with and without --trace. The trace changes WAL size;
only the uninstrumented run is eligible for the byte comparison.
"""

from argparse import ArgumentParser
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

from candidate_cost import identity
from dense import busiest, snapshot
from m1 import ROOT, check_inputs


def probe(source, folder, trace):
    project = check_inputs(source)["typescript"]
    pair = identity(folder)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        work = base / "work"
        shutil.copytree(source / "typescript", work)

        def run(app, cmd):
            return json.loads(
                sp.check_output(
                    [folder / app, cmd],
                    env=dict(PATH="", HOME=str(base)),
                    cwd=work,
                    timeout=60,
                )
            )

        result = run("bloodgraph", "index")
        if result["incomplete"] or result["files"] != len(project["files"]):
            raise ValueError("unexpected source coverage")
        path, fan = busiest(run("bloodgraph-worker", "file_graph"))
        f = work / path
        f.write_bytes(
            f.read_bytes() + b"\nexport function bgSyncCostProbe0() {return 0}\n"
        )
        with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
            if trace:
                db.executescript("""CREATE TABLE changes(path TEXT,op TEXT);
                   CREATE TRIGGER ins AFTER INSERT ON bindings BEGIN INSERT INTO changes VALUES(new.path,'i'); END;
                   CREATE TRIGGER del AFTER DELETE ON bindings BEGIN INSERT INTO changes VALUES(old.path,'d'); END;""")
            if db.execute("PRAGMA wal_checkpoint(truncate)").fetchone() != (0, 0, 0):
                raise ValueError("WAL baseline unavailable")
            db.execute("BEGIN")
            rows = db.execute("SELECT count(*) FROM bindings").fetchone()[0]
            old = snapshot(work)
            report = run("bloodgraph", "sync")
            size = (work / ".bloodgraph/index.sqlite-wal").stat().st_size
            db.rollback()
            new = snapshot(work)
            log = (
                db.execute(
                    "SELECT op,count(*),count(DISTINCT path) FROM changes GROUP BY op"
                ).fetchall()
                if trace
                else None
            )
            markers = db.execute(
                "SELECT path FROM symbols WHERE name='bgSyncCostProbe0'"
            ).fetchall()
        if (
            not rows
            or report["changed"] != 1
            or report["incomplete"]
            or not size
            or markers != [(path,)]
            or old["bindings"] != new["bindings"]
            or identity(folder) != pair
        ):
            raise ValueError("ineligible binding probe")
        return dict(
            pair=pair,
            file=path,
            fan=fan,
            rows=rows,
            changes=log,
            wal=size,
            trace=trace,
            report=report,
            graph=new,
        )


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    print(json.dumps(probe(args.source, args.bin_dir.resolve(), args.trace)))
