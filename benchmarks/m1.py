"""Reproducible exact-definition comparison over live MCP connections."""

import argparse
import json
import os
import platform
import re
import resource
import select
import shutil
import sqlite3
import subprocess as sp
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

from prepare import PROJECTS, ROOT, hashes

MANIFEST = "e719c6eeb6c66c7099b85ec39aecdff520f2576672c67ee46c510bea4bb52880"


def emit(**data):
    print(json.dumps(data), flush=True)


def ms(start):
    return (perf_counter_ns() - start) / 1e6


def cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return 1000 * (usage.ru_utime + usage.ru_stime)


def check_inputs(path):
    data = (path / "manifest.json").read_bytes()
    if sha256(data).hexdigest() != MANIFEST:
        raise ValueError("unexpected question or input manifest")
    manifest = json.loads(data)
    for project, (pin, _) in PROJECTS.items():
        spec = manifest[project]
        if spec["pin"] != pin or hashes(path / project) != spec["files"]:
            raise ValueError("modified source snapshot")
    return manifest


def probe(node, dist):
    js = """const k=require(process.argv[1]);
    const v=k.tryKernelExtract("example.ts","export function sample() {}","typescript");
    if(!v?.nodes.some(n => n.name === "sample")) process.exit(1);"""
    sp.run(
        [node, "-e", js, dist / "extraction/kernel/index.js"], check=True, timeout=30
    )


def definitions(text, bg):
    if bg:
        return [(p, int(n)) for p, n in re.findall(r"^(.+?):(\d+):\d+  ", text, re.M)]
    return [
        (p, int(n))
        for p, n in re.findall(r"^\*\*[^\n]+\*\* \([^\n]+\)\n(.+?):(\d+)$", text, re.M)
    ]


@contextmanager
def session(cmd, root, env, bg, *, raw=False, fresh=False, compat=False):
    argv = cmd + ["serve", "--mcp"]
    if compat:
        if not bg or not raw:
            raise ValueError("use raw Bloodgraph compatibility sessions")
        argv += ["--compat", "codegraph"]
    if fresh:
        if not bg:
            raise ValueError("fresh is a separate Bloodgraph-only condition")
        argv += ["--fresh"]
    if not bg:
        argv += ["--path", str(root), "--no-watch", "--no-telemetry"]
    with sp.Popen(
        argv,
        cwd=root,
        env=env,
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=sp.DEVNULL,
    ) as proc:
        seq = 0

        def rpc(method, params, notify=False):
            nonlocal seq
            seq += 1
            obj = {"method": method, "params": params, "jsonrpc": "2.0"}
            if not notify:
                obj["id"] = seq
            proc.stdin.write((json.dumps(obj) + "\n").encode())
            proc.stdin.flush()
            if notify:
                return None
            if not select.select([proc.stdout], [], [], 60)[0]:
                raise TimeoutError(method)
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("session ended during " + method)
            msg = json.loads(line)
            if msg.get("id") != seq or "result" not in msg:
                raise ValueError(msg.get("error", method))
            return msg["result"]

        tool = "bloodgraph_query" if bg and not compat else "codegraph_search"

        def ask(question):
            start = perf_counter_ns()
            reply = rpc(
                "tools/call",
                {
                    "name": tool,
                    "arguments": {"query": question["name"], "projectPath": str(root)},
                },
            )
            latency = ms(start)
            answer = reply["content"][0]["text"]
            found = definitions(answer, bg)[:10]
            expected = (question["file"], question["line"])
            return dict(
                name=question["name"],
                vendor=question["vendor"],
                suffix=Path(expected[0]).suffix,
                wall_ms=latency,
                bytes=len(answer.encode()),
                error=bool(reply.get("isError")),
                correct=not reply.get("isError")
                and bool(found)
                and found[0] == expected,
                top10=not reply.get("isError") and expected in found,
                first=found[0] if found else None,
                items=found,
                no_results=answer.strip()
                == (
                    "No matches."
                    if bg
                    else f'No results found for "{question["name"]}"'
                ),
            )

        try:
            rpc(
                "initialize",
                {
                    "protocolVersion": "2025-06-18"
                    if bg and not compat
                    else "2024-11-05",
                    "clientInfo": {"name": "benchmark", "version": "1"},
                    "capabilities": {},
                },
            )
            rpc("notifications/initialized", {}, True)
            if tool not in {t["name"] for t in rpc("tools/list", {})["tools"]}:
                raise RuntimeError("missing tool: " + tool)
            yield rpc if raw else ask
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=15)
            except sp.TimeoutExpired:
                proc.terminate()
                raise


def timed_index(argv, work, env, *, sample_ms=100):
    if not 1 <= sample_ms <= 100:
        raise ValueError("invalid RSS sampling interval")
    import psutil

    # Sample the process tree rather than measuring just the launcher.
    peak = [0]
    done = threading.Event()
    with sp.Popen(
        argv, cwd=work, env=env, text=True, stdout=sp.PIPE, stderr=sp.PIPE
    ) as process:

        def monitor():
            try:
                root = psutil.Process(process.pid)
                while not done.is_set():
                    rss = 0
                    for child in [root, *root.children(recursive=True)]:
                        try:
                            rss += child.memory_info().rss
                        except psutil.NoSuchProcess:
                            continue
                    peak[0] = max(peak[0], rss)
                    done.wait(sample_ms / 1000)
            except psutil.NoSuchProcess:
                pass

        sampler = threading.Thread(target=monitor)
        sampler.start()
        try:
            stdout, stderr = process.communicate(timeout=600)
        except sp.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        finally:
            done.set()
            sampler.join()
    return sp.CompletedProcess(argv, process.returncode, stdout, stderr), peak[
        0
    ] or None


def audit(work, bg, questions):
    db = work / (".bloodgraph/index.sqlite" if bg else ".codegraph/codegraph.db")
    query = (
        "SELECT path, start, name FROM symbols"
        if bg
        else "SELECT file_path, start_line, name FROM nodes"
    )
    wal = db.with_name(db.name + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise ValueError("uncheckpointed index")
    with closing(
        sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as conn:
        paths = {p for (p,) in conn.execute("SELECT path FROM files")}
        definitions = set(conn.execute(query))
        edge_count = conn.execute(
            "SELECT count(*) FROM edges WHERE kind IN ('calls','callback_calls')"
            if bg
            else "SELECT count(*) FROM edges WHERE kind='calls'"
        ).fetchone()[0]
    return dict(
        files=len(paths),
        vendor_files=sum(p.startswith("vendor/") for p in paths),
        missing_files=[q["name"] for q in questions if q["file"] not in paths],
        missing_defs=[
            q["name"]
            for q in questions
            if (q["file"], q["line"], q["name"]) not in definitions
        ],
        call_rows=edge_count,
    )


def measure(cmd, label, src, questions, trial, args):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        work = base / "project"
        home = base / "home"
        home.mkdir()
        shutil.copytree(src, work)
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_MCP_TOOLS="search",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        bg = label == "bloodgraph"
        tags = dict(project=src.name, engine=label, trial=trial)
        argv = cmd + (["index"] if bg else ["init", "--local-only", "-y", "."])
        prev = cpu()
        start = perf_counter_ns()
        run, peak = timed_index(argv, work, env)
        duration = ms(start)
        size = sum(
            p.stat().st_size
            for p in (work / (".bloodgraph" if bg else ".codegraph")).rglob("*")
            if p.is_file()
        )
        emit(
            **tags,
            event="index",
            wall_ms=duration,
            cpu_ms=cpu() - prev,
            index_bytes=size,
            sampled_rss=peak,
            code=run.returncode,
            audit=audit(work, bg, questions) if not run.returncode else None,
            report=json.loads(run.stdout) if bg and not run.returncode else None,
        )
        if run.returncode:
            raise RuntimeError(run.stderr[-600:])
        if trial:
            return
        for clients in args.clients:
            tags["clients"] = clients
            # The references support only one direct writer per root. Eight
            # clients must use their shared daemon in this disposable project.
            shared = clients > 1 and not bg
            if shared:
                env.update(
                    CODEGRAPH_NO_DAEMON="0", CODEGRAPH_DAEMON_IDLE_TIMEOUT_MS="1000"
                )
            prev = cpu()
            with ExitStack() as stack:
                sessions = [
                    stack.enter_context(session(cmd, work, env, bg))
                    for _ in range(clients)
                ]
                # Warm every connection; separate results from cold indexing.
                for i, ask in enumerate(sessions):
                    ask(questions[i])
                with ThreadPoolExecutor(max_workers=clients) as pool:
                    for repeat in range(args.rounds):
                        ordered = questions[repeat % 40 :] + questions[: repeat % 40]
                        for i in range(0, 40, clients):
                            batch = [
                                pool.submit(ask, q)
                                for ask, q in zip(sessions, ordered[i : i + clients])
                            ]
                            for f in batch:
                                emit(
                                    **tags, event="answer", repeat=repeat, **f.result()
                                )
            emit(**tags, event="session", cpu_ms=None if shared else cpu() - prev)
            if shared:
                for _ in range(150):
                    if not (work / ".codegraph/daemon.pid").exists():
                        break
                    sleep(0.1)
                else:
                    raise RuntimeError("temporary reference daemon did not exit")


def references(args):
    release = Path(shutil.which("codegraph")).resolve()
    release_dist = args.release_dist or next(
        release.parent.glob("node_modules/@colbymchenry/codegraph-*/lib/dist")
    )
    dev = args.oracle.resolve() / "dist"
    cmds = {
        "bloodgraph": [args.bin_dir.resolve() / "bloodgraph"],
        "release": [release],
        "development": [args.node, dev / "bin/codegraph.js"],
    }
    for dist in [release_dist, dev]:
        probe(args.node, dist)
    for name in ("release", "development"):
        if sp.check_output(cmds[name] + ["--version"], text=True).strip() != "1.6.7":
            raise ValueError(name + " is not the expected version")
    return cmds


def main():
    import psutil

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--node", default="node")
    parser.add_argument(
        "--clients", choices=[1, 8], type=int, nargs="+", default=[1, 8]
    )
    parser.add_argument("--rounds", type=int, default=30)
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--candidate-root", type=Path, default=ROOT,
                        help="Git checkout of the measured pair when using the portable kit")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    if min(args.rounds, args.trials) < 1:
        parser.error("positive trials and rounds required")
    if len(set(args.clients)) != len(args.clients):
        parser.error("duplicate client condition")
    inputs = check_inputs(args.source)
    cmds = references(args)
    emit(
        event="start",
        manifest=MANIFEST,
        host=platform.machine(),
        os=platform.system(),
        kernel=platform.release(),
        logical_cores=psutil.cpu_count(),
        ram=psutil.virtual_memory().total,
        release_sha=sha256(cmds["release"][0].read_bytes()).hexdigest(),
        development_sha=sha256(cmds["development"][1].read_bytes()).hexdigest(),
        node=sp.check_output([args.node, "-v"], text=True).strip(),
        binaries={
            name: sha256((args.bin_dir / name).read_bytes()).hexdigest()
            for name in ("bloodgraph", "bloodgraph-worker")
        },
        clients=args.clients,
        rounds=args.rounds,
        trials=args.trials,
        commit=sp.check_output(
            ["git", "-C", args.candidate_root, "rev-parse", "HEAD"], text=True
        ).strip(),
    )
    for trial in range(args.trials):
        for i, project in enumerate(PROJECTS):
            order = list(cmds)
            # Rotate the first engine across projects, reverse it across trial pairs.
            k = (i + trial // 2) % 3
            order = order[k:] + order[:k]
            if trial % 2:
                order.reverse()
            for name in order:
                measure(
                    cmds[name],
                    name,
                    args.source / project,
                    inputs[project]["questions"],
                    trial,
                    args,
                )
    emit(event="complete")


if __name__ == "__main__":
    main()
