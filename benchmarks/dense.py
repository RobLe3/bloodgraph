"""Strict edit diagnostic on the most imported eligible file of a frozen copy."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from edits import question
from m1 import ROOT, MANIFEST, check_inputs, emit, ms, session


def busiest(graph):
    paths = graph["labels"]
    counts = Counter(paths[b] for a, b in set(map(tuple, graph["links"])) if a != b)
    options = [
        f
        for f in counts
        if not f.startswith("vendor/")
        and f.endswith((".ts", ".tsx"))
        and not f.endswith(".d.ts")
    ]
    name = min(options, key=lambda x: (-counts[x], x))
    return name, counts[name]


def snapshot(root):
    url = (root / ".bloodgraph/index.sqlite").as_uri() + "?mode=rw"
    out = {}
    with closing(sqlite3.connect(url, uri=True)) as db:
        # These are disposable test indexes. WAL may need a new shared-memory file.
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        tables = (
            "files",
            "symbols",
            "edges",
            "refs",
            "bindings",
            "static_members",
            "next_roots",
        )
        if db.execute("PRAGMA user_version").fetchone()[0] >= 58:
            tables += ("workspace_entries",)
        for table in tables:
            # Compare multisets, not SQLite row IDs or insertion order.
            digest = sha256()
            count = 0
            for row in sorted(db.execute(f"SELECT * FROM {table}")):
                digest.update(json.dumps(row, separators=(",", ":")).encode() + b"\n")
                count += 1
            out[table] = (count, digest.hexdigest())
    return out


def measurements(args, sample_cpu=None, boundary=None):
    check_inputs(args.source)
    src = args.source / args.project
    bg = args.bin_dir.resolve() / "bloodgraph"
    worker = bg.with_name("bloodgraph-worker")
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        base = Path(tmp).resolve()
        work = base / "sample"
        home = base / "home"
        home.mkdir()
        shutil.copytree(src, work)
        env = dict(os.environ, HOME=str(home), PATH="")

        def command(*argv, root=work):
            return json.loads(sp.check_output(argv, cwd=root, env=env, timeout=120))

        if command(bg, "index")["incomplete"]:
            raise ValueError("incomplete input")
        path, fan = busiest(command(worker, "file_graph"))
        target = work / path
        original = target.read_bytes()
        line = original.count(b"\n") + 2
        client = work / "bloodgraph_probe.ts"
        marker = "bgDenseEditProbe"
        caller = "bgDenseProbeReader"
        alternate = "bgMovedEditProbe"
        # Include the extension to pin the import to this file.
        client_src = f"import {{ {marker} }} from './{path}';\nexport function {caller}(){{ {marker}() }}\n"
        with client.open("x") as f:
            f.write(client_src)
        if command(bg, "sync")["incomplete"]:
            raise ValueError("incomplete fixture")
        header = dict(
            event="start",
            project=args.project,
            path=path,
            importers=fan,
            manifest=MANIFEST,
            binaries=[sha256(bin.read_bytes()).hexdigest() for bin in (bg, worker)],
            clients=args.clients,
            cycles=args.cycles,
        )
        connections = [
            stack.enter_context(session([bg], work, env, True, fresh=True))
            for _ in range(args.clients)
        ]
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=args.clients))

        def ask(name, file, number):
            q = question(name, file)
            q["line"] = number
            return list(pool.map(lambda conn: conn(q), connections))

        def control():
            return all(r["correct"] for r in ask(caller, client.name, 2))

        if not control() or not all(
            r["no_results"] and not r["error"]
            for name in (marker, alternate)
            for r in ask(name, path, line)
        ):
            raise ValueError("probe conflict or failed control")
        yield header
        for i in range(args.cycles):
            for action, name in [
                ("add", marker),
                ("rename", alternate),
                ("remove", None),
            ]:
                data = original
                if name:
                    data += f"\nexport function {name}(){{return {i}}}\n".encode()
                if boundary:
                    boundary("start")
                if sample_cpu:
                    before = sample_cpu()
                start = perf_counter_ns()
                target.write_bytes(data)
                written = perf_counter_ns()
                hits = ask(name or alternate, path, line)
                answered = perf_counter_ns()
                rows = command(bg, "callees", caller, "--json")
                elapsed = ms(start)
                if boundary:
                    boundary("end")
                stats = {"cpu_ms": sample_cpu() - before} if sample_cpu else {}
                # The deadline still includes every phase. Retain the split
                # to distinguish a slow live client from the one-shot check.
                stats.update(
                    write_ms=(written - start) / 1e6,
                    live_ms=(answered - written) / 1e6,
                    dependency_ms=elapsed - (answered - start) / 1e6,
                    client_ms=[h["wall_ms"] for h in hits],
                )
                correct = all(
                    not h["error"]
                    and (h["items"] == [(path, line)] if name else h["no_results"])
                    for h in hits
                )
                correct &= [(r["path"], r["name"]) for r in rows] == (
                    [(path, marker)] if name == marker else []
                )
                alive = control()
                # Sample the disposable index outside the timed interval.
                # Allocated WAL length alone does not count uncheckpointed pages.
                for suffix, key in [("", "index_bytes"), ("-wal", "wal_bytes")]:
                    index = work / ".bloodgraph" / ("index.sqlite" + suffix)
                    try:
                        stats[key] = index.stat().st_size
                    except FileNotFoundError:
                        if not suffix:
                            raise
                        stats[key] = 0
                same = None
                if i == 0:
                    fresh = base / action
                    shutil.copytree(src, fresh)
                    (fresh / path).write_bytes(data)
                    (fresh / client.name).write_text(client_src)
                    if command(bg, "index", root=fresh)["incomplete"]:
                        raise ValueError("incomplete rebuild")
                    left, right = snapshot(work), snapshot(fresh)
                    same = left == right
                    if not same:
                        yield dict(
                            event="mismatch",
                            tables=[k for k in left if left[k] != right[k]],
                        )
                yield dict(
                    **stats,
                    event="edit",
                    cycle=i,
                    action=action,
                    correct=correct,
                    alive=alive,
                    rebuild=same,
                    wall_ms=elapsed,
                    passed=correct and alive and same is not False and elapsed < 2000,
                )
        yield dict(event="complete")


def run(args):
    for event in measurements(args):
        emit(**event)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--project", choices=["typescript", "codegraph", "excalidraw"], required=True
    )
    parser.add_argument("--clients", type=int, choices=[1, 8], default=8)
    parser.add_argument("--cycles", type=int, choices=[1, 10], default=10)
    run(parser.parse_args())
