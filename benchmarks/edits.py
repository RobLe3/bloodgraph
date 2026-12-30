"""Time explicit refresh plus the first live MCP read in synthetic roots."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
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


def run(label, cmd, fresh=False, clients=1):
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
        with ExitStack() as stack:
            sessions = [
                stack.enter_context(session(cmd, work, env, bg, fresh=fresh))
                for _ in range(clients)
            ]
            pool = stack.enter_context(ThreadPoolExecutor(max_workers=clients))

            def ask_all(q):
                if clients == 1:
                    return [sessions[0](q)]
                return list(pool.map(lambda ask: ask(q), sessions))

            if not all(r["correct"] for r in ask_all(control)):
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
                    elapsed = None
                    if not fresh:
                        command(["sync"])
                        elapsed = ms(start)
                    expected = "before.ts" if action == "add" else "after.ts"
                    answers = ask_all(question(name, expected))
                    wall = ms(start)
                    correct = all(
                        not answer["error"]
                        and (
                            answer["no_results"]
                            if action == "delete"
                            else answer["items"] == [(expected, 1)]
                        )
                        for answer in answers
                    )
                    alive = all(r["correct"] for r in ask_all(control))
                    emit(
                        event="fresh_read" if fresh else "edit",
                        engine=label,
                        cycle=i,
                        action=action,
                        wall_ms=wall,
                        refresh_ms=elapsed,
                        correct=correct,
                        alive=alive,
                        passed=correct and alive and wall <= 2000,
                        items=answers[0]["items"]
                        if clients == 1
                        else [a["items"] for a in answers],
                        **({"clients": clients} if fresh else {}),
                    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--node", default="node")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument(
        "--fresh", action="store_true", help="candidate only; no explicit sync"
    )
    parser.add_argument("--clients", type=int, choices=[1, 8], default=1)
    args = parser.parse_args()
    if args.clients != 1 and not args.fresh:
        parser.error("--clients 8 requires --fresh")
    if args.fresh:
        run(
            "bloodgraph",
            [args.bin_dir.resolve() / "bloodgraph"],
            fresh=True,
            clients=args.clients,
        )
        emit(event="complete")
        return
    cmds = references(args)
    for name in cmds:
        run(name, cmds[name])
    emit(event="complete")


if __name__ == "__main__":
    main()
