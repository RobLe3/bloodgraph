"""Time explicit refresh plus the first live MCP read in synthetic roots."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
import shutil
import subprocess as sp
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from m1 import MANIFEST, ROOT, check_inputs, emit, ms, references, session


def question(name, file):
    return dict(name=name, file=file, line=1, vendor=False)


def run(label, cmd, fresh=False, clients=1, snapshot=None, linked=False):
    for event in measurements(label, cmd, fresh, clients, snapshot, linked):
        emit(**event)


def measurements(
    label, cmd, fresh=False, clients=1, snapshot=None, linked=False, sample=None
):
    bg = label == "bloodgraph"
    with TemporaryDirectory() as temp:
        base = Path(temp).resolve()
        work = base / "project"
        home = base / "home"
        for folder in (home, work):
            folder.mkdir()
        if snapshot:
            shutil.copytree(snapshot, work, dirs_exist_ok=True)
            for name in ("before.ts", "after.ts", "control.ts"):
                if (work / name).exists():
                    raise ValueError("fixture name conflict")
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
                timeout=600,
                capture_output=True,
            )

        control = question("persistentMarker", "control.ts")
        (work / control["file"]).write_text("export function persistentMarker() {}\n")
        if linked:
            (work / "caller.ts").write_text(
                "import { dependency } from './before'; export function impactProbe(){ dependency() }\n"
            )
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
                    if sample:
                        begin = sample()
                    start = perf_counter_ns()
                    if action == "add":
                        body = f"export function {name}() {{return {i}}}\n"
                        if linked:
                            body += "export function dependency() {}\n"
                        src.write_text(body)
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
                    if linked:
                        rows = json.loads(
                            sp.check_output(
                                cmd + ["callees", "impactProbe", "--json"],
                                cwd=work,
                                env=env,
                                timeout=30,
                            )
                        )
                        correct = correct and [
                            (x["path"], x["name"]) for x in rows
                        ] == ([("before.ts", "dependency")] if action == "add" else [])
                        wall = ms(start)
                    cost = {"cpu_ms": sample() - begin} if sample else {}
                    alive = all(r["correct"] for r in ask_all(control))
                    yield dict(
                        **cost,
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
    parser.add_argument("--project", choices=("typescript", "codegraph", "excalidraw"))
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument(
        "--linked",
        action="store_true",
        help="also verify an incoming import on each edit",
    )
    args = parser.parse_args()
    if args.linked and not (args.fresh and args.project):
        parser.error("--linked requires --project and --fresh")
    if args.project and not args.fresh:
        parser.error("--project requires --fresh")
    if args.project:
        check_inputs(args.source)
        emit(
            event="start",
            project=args.project,
            linked=args.linked,
            manifest=MANIFEST,
            clients=args.clients,
            binaries={
                k: sha256((args.bin_dir / k).read_bytes()).hexdigest()
                for k in ("bloodgraph", "bloodgraph-worker")
            },
        )
    if args.clients != 1 and not args.fresh:
        parser.error("--clients 8 requires --fresh")
    if args.fresh:
        run(
            "bloodgraph",
            [args.bin_dir.resolve() / "bloodgraph"],
            fresh=True,
            clients=args.clients,
            snapshot=args.source / args.project if args.project else None,
            linked=args.linked,
        )
        emit(event="complete")
        return
    cmds = references(args)
    for name in cmds:
        run(name, cmds[name])
    emit(event="complete")


if __name__ == "__main__":
    main()
