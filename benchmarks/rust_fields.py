"""Compare Rust field and return calls to rustc MIR, not to name overlap."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS

BASE = """struct Panel { controls: Controls }
struct Controls;
struct Cursor;
struct Editor;
trait Focus { fn activate(&self) {} }
impl Controls { fn cursor(&self) -> Cursor { Cursor } }
impl Cursor { fn activate(&mut self) {} }
impl Editor { fn activate(&self) {} }
fn select(panel: &Panel) {
    panel.controls.cursor().activate();
    panel.controls.cursor().activate();
}
"""
CASES = {
    "owned": BASE,
    "retarget": BASE.replace("-> Cursor { Cursor }", "-> Editor { Editor }"),
    "default": BASE + "impl Focus for Cursor {}\n",
}


def oracle(work):
    out = work / "test.mir"
    sp.run(["rustc", "--edition=2021", "-Awarnings", "--crate-type=lib",
            "--emit=mir", "lib.rs", "-o", out], cwd=work, check=True, timeout=30)
    body = out.read_text().split("fn select(", 1)[1].split("\n}", 1)[0]
    calls = re.findall(r" = (.+?)\(.*?\) -> \[return:", body)
    if len(calls) != 4 or calls[::2] != ["Controls::cursor"] * 2:
        raise ValueError(f"unrecognized MIR: {calls}")
    # No override exists in this fixture. The default body is on Focus.
    targets = {"Cursor::activate", "Editor::activate", "<Cursor as Focus>::activate"}
    if calls[1] not in targets or calls[1] != calls[3]:
        raise ValueError(f"unrecognized dispatch: {calls}")
    return Counter(t.replace("<Cursor as Focus>", "Focus") for t in calls)


def observe(work, source, cmd, bg):
    root, home = work / "source", work / "home"
    root.mkdir(parents=True)
    home.mkdir()
    (root / "lib.rs").write_text(source)
    args = ["index"] if bg else ["init", "--local-only", "-y", "."]
    sp.run(cmd + args, cwd=root, capture_output=True, check=True, timeout=30,
           env=dict(os.environ, HOME=str(home), CODEGRAPH_NO_DOWNLOAD="1",
                    CODEGRAPH_NO_DAEMON="1", CODEGRAPH_NO_UPDATE_CHECK="1",
                    CODEGRAPH_NO_WATCH="1", CODEGRAPH_TELEMETRY="0"))
    path = root / (".bloodgraph/index.sqlite" if bg else ".codegraph/codegraph.db")
    wal = Path(str(path) + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ValueError("uncheckpointed index")
    with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
        table, q, src, dst = (("symbols", "q", "src", "dst") if bg else
                              ("nodes", "qualified_name", "source", "target"))
        if db.execute(f"SELECT count(*) FROM {table} WHERE {q}='select'").fetchone() != (1,):
            raise ValueError("missing or ambiguous caller")
        rows = db.execute(f"""SELECT b.{q} FROM edges e
            JOIN {table} a ON a.id=e.{src} JOIN {table} b ON b.id=e.{dst}
            WHERE a.{q}='select' AND e.kind='calls'""")
        return Counter(v for v, in rows)


def main(args):
    binary = args.bin_dir.resolve() / "bloodgraph"
    commands = {"bloodgraph": [binary]}
    for peer, pin in PINS.items():
        repo = (args.builds / peer).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != pin:
            raise ValueError(f"wrong {peer} pin")
        commands[peer] = [args.node, repo / "dist/bin/codegraph.js"]
    print(json.dumps({"pins": PINS, "rustc": sp.check_output(["rustc", "-V"], text=True).strip(),
                      "worker": sha256((binary.parent / "bloodgraph-worker").read_bytes()).hexdigest()}))
    failed = False
    for case, source in CASES.items():
        with TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            (work / "lib.rs").write_text(source)
            expected = oracle(work)
            for name, cmd in commands.items():
                actual = observe(work / name, source, cmd, name == "bloodgraph")
                print(json.dumps(dict(case=case, engine=name, sha256=sha256(source.encode()).hexdigest(),
                                      expected=expected, observed=actual,
                                      missing=expected-actual, extra=actual-expected)))
                failed |= name == "bloodgraph" and actual != expected
    if failed:
        raise SystemExit("Rust field dispatch differs from rustc")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument("--builds", required=True, type=Path)
    parser.add_argument("--node", required=True)
    main(parser.parse_args())
