"""Time explicit refresh plus the first live MCP read in synthetic roots."""

import os
import subprocess as sp
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from m1 import ROOT, emit, ms, references, session


def question(name, file):
    return dict(name=name, file=file, line=1, vendor=False)


def run(label, cmd):
    bg = label == "bloodgraph"
    with TemporaryDirectory() as temp:
        base = Path(temp).resolve()
        work = base / "project"
        home = base / "home"
        for folder in (home, work):
            folder.mkdir()
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_MCP_TOOLS="search",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )

        def command(args):
            sp.run(
                cmd + args,
                cwd=work,
                env=env,
                check=True,
                timeout=60,
                capture_output=True,
            )

        control = question("persistentMarker", "control.ts")
        (work / control["file"]).write_text("export function persistentMarker() {}\n")
        command(["index"] if bg else ["init", "--local-only", "-y", "."])
        with session(cmd, work, env, bg) as ask:
            if not ask(control)["correct"]:
                raise RuntimeError("live control missing")
            for i in range(10):
                name = "z" + sha256(f"edit:{i}".encode()).hexdigest()[:20]
                src = work / "before.ts"
                dst = work / "after.ts"
                for action in ("add", "rename", "delete"):
                    start = perf_counter_ns()
                    if action == "add":
                        src.write_text(f"export function {name}() {{return {i}}}\n")
                    elif action == "rename":
                        src.rename(dst)
                    else:
                        dst.unlink()
                    command(["sync"])
                    elapsed = ms(start)
                    expected = "before.ts" if action == "add" else "after.ts"
                    answer = ask(question(name, expected))
                    wall = ms(start)
                    correct = not answer["error"] and (
                        answer["no_results"]
                        if action == "delete"
                        else answer["items"] == [(expected, 1)]
                    )
                    alive = ask(control)["correct"]
                    emit(
                        event="edit",
                        engine=label,
                        cycle=i,
                        action=action,
                        wall_ms=wall,
                        refresh_ms=elapsed,
                        correct=correct,
                        alive=alive,
                        passed=correct and alive and wall <= 2000,
                        items=answer["items"],
                    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--node", default="node")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--release-dist", type=Path)
    args = parser.parse_args()
    cmds = references(args)
    for name in cmds:
        run(name, cmds[name])
    emit(event="complete")


if __name__ == "__main__":
    main()
