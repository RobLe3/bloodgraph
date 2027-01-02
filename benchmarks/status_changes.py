"""Check unstaged edits and a directory-to-file change in synthetic Git trees."""

import argparse
import csv
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from m1 import ROOT, references


def sample(label, cmd):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        work = base / "source"
        home = base / "home"
        home.mkdir()
        work.mkdir()
        env = dict(PATH=os.environ["PATH"], HOME=str(home), TMPDIR=str(home),
                   GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                   CODEGRAPH_NO_DOWNLOAD="1", CODEGRAPH_NO_WATCH="1",
                   CODEGRAPH_NO_DAEMON="1", CODEGRAPH_NO_UPDATE_CHECK="1",
                   CODEGRAPH_TELEMETRY="0")

        def run(*args):
            return sp.check_output(args, cwd=work, env=env, text=True, timeout=60,
                                   stdin=sp.DEVNULL)

        run("git", "init", "--quiet")
        folder = work / "nested"
        folder.mkdir()
        for filename, name in (("a.ts", "original"), ("b.ts", "gone"), ("nested/c.ts", "child")):
            (work / filename).write_text(f"export function {name}() {{}}")
        run("git", "add", "a.ts", "b.ts", "nested/c.ts")
        index = run("git", "ls-files", "-s")
        native = label == "bloodgraph"
        run(*cmd, *(["index"] if native else ["init", "--local-only", "-y", "."]))
        status = [*cmd, "status", *(["--changes"] if native else []), "--json"]

        def observe(phase, expected):
            report = json.loads(run(*status))
            counts = report["pendingChanges"]
            if run("git", "ls-files", "-s") != index:
                raise ValueError(f"{label} changed the Git index")
            return dict(engine=label, phase=phase, **counts, exact=int(counts == expected))

        yield observe("initial", dict(added=0, modified=0, removed=0))
        (work / "a.ts").write_text("export function modified() {}")
        (work / "b.ts").unlink()
        (folder / "c.ts").unlink()
        folder.rmdir()
        folder.write_text("not a directory")
        (work / "added.ts").write_text("export function added() {}")
        yield observe("unstaged", dict(added=1, modified=1, removed=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    rows = [r for label, cmd in references(parser.parse_args()).items() for r in sample(label, cmd)]
    out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    if any(not row["exact"] for row in rows if row["engine"] == "bloodgraph"):
        sys.exit("incorrect Bloodgraph pending change count")
