"""CLI checks against real import graphs in disposable workspaces."""

from pathlib import Path
import tempfile
import argparse
import json
import os
import subprocess as sp
from coexist import BG

VERSION = json.loads((BG.parents[1] / "sdk/node/package.json").read_text())["version"]


def check(cmd, label):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        home = base / "home"
        work = base / "work"
        home.mkdir()
        work.mkdir()
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        if label == "bloodgraph":
            env["PATH"] = ""

        def run(*args, code=0, stdin=None):
            r = sp.run(
                cmd + list(args),
                cwd=work,
                input=stdin,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
            )
            assert r.returncode == code, (
                label,
                args,
                r.returncode,
                r.stdout[:300],
                r.stderr[:300],
            )
            return r.stdout

        for flag in ["version", "-v", "-V", "--version", "-version"]:
            assert run(flag).strip() == (VERSION if label == "bloodgraph" else "1.6.7")
        (work / "a.ts").write_text(
            "import {b} from './b'; export function a(){return b()}"
        )
        (work / "b.ts").write_text(
            "import {a} from './a'; export function b(){return a()}"
        )
        (work / "c.ts").write_text(
            "import {a} from './a'; export function c(){return a()}"
        )
        (work / "a.test.ts").write_text("import {c} from './c'; c()")
        (work / "other.test.ts").write_text("function other() {}")
        if label == "bloodgraph":
            run("index")
        else:
            run("init", "--local-only", "-y", ".")
        cycle = json.loads(run("cycles", "--json", code=1))
        assert cycle == {"count": 1, "cycles": [["a.ts", "b.ts"]]}, cycle
        result = json.loads(run("affected", "a.ts", "--json"))
        assert result == {
            "changedFiles": ["a.ts"],
            "affectedTests": ["a.test.ts"],
            "totalDependentsTraversed": 3,
        }, result
        assert run("affected", "a.ts", "--quiet").strip() == "a.test.ts"
        assert (
            run("affected", "--stdin", "--quiet", stdin="a.ts\nc.ts\n").strip()
            == "a.test.ts"
        )
        assert not run("affected", "a.ts", "--depth", "1", "--quiet").strip()
        (work / "b.ts").write_text("export function b(){return 1}")
        run("sync")
        assert json.loads(run("cycles", "--json")) == {"count": 0, "cycles": []}
        print(
            label, "import cycle, affected tests, depth and removal passed", flush=True
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", help="also run both pinned references")
    args = parser.parse_args()
    if args.node:
        check(["codegraph"], "release")
        check(
            [args.node, BG.parents[1] / ".build/oracle/dist/bin/codegraph.js"],
            "development",
        )
    check([BG], "bloodgraph")
