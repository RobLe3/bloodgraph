"""Drive the optional Node adapter and each pinned library in separate workspaces."""

from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True, type=Path)
    parser.add_argument("--peers", action="store_true")
    args = parser.parse_args()
    node = args.node.resolve()
    engines = {"bloodgraph": []}
    if args.peers:
        engines["release"] = [Path(shutil.which("codegraph")).resolve().parent]
        engines["development"] = [ROOT / ".build/oracle/dist/index.js"]
    reports = {}
    for engine, entry in engines.items():
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            work = base / "sdk fixture"
            home = base / "empty home"
            home.mkdir()
            work.mkdir()
            env = dict(
                os.environ,
                HOME=str(home),
                CODEGRAPH_TELEMETRY="0",
                CODEGRAPH_NO_DAEMON="1",
                CODEGRAPH_NO_WATCH="1",
                CODEGRAPH_NO_UPDATE_CHECK="1",
            )
            if engine == "bloodgraph":
                env["PATH"] = ""
            result = sp.run(
                [node, ROOT / "tests/sdk.mjs", engine, *entry],
                cwd=work,
                env=env,
                text=True,
                stdout=sp.PIPE,
                timeout=60,
                check=True,
            )
            reports[engine] = json.loads(result.stdout.splitlines()[-1])
            if reports[engine] != reports["bloodgraph"]:
                raise AssertionError((engine, reports))
            print(engine, "lookup, traversal, source, context, cycle and reopen passed")


if __name__ == "__main__":
    main()
