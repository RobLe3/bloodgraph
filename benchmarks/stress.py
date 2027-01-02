"""Replay the eight-reader Microsoft dense cell alongside real builds and indexing."""

import argparse
from contextlib import ExitStack, closing
import csv
import json
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic, sleep

from candidate_cost import identity
from cold_scope import POLICY
from dense import measurements
from edit_score import audit
from m1 import ROOT, references


def coverage(before, after, required=1):
    """Require the same children of each kind to span the whole timed edit."""
    return all(len(before[k] & after[k]) >= required for k in ("cargo", "index"))


def record(stream, event, interval=None):
    """Write outside the edit timer. Preserve all readers even on a failed gate."""
    entry = dict(event)
    if interval is not None:
        before, after = interval
        entry["loads"] = [
            {kind: sorted(ids) for kind, ids in edge.items()}
            for edge in (before, after)
        ]
    print(json.dumps(entry, allow_nan=False), file=stream, flush=True)


def replay(args):
    required = 2 if args.maximum_load else 1
    release = references(args)["release"]
    before = identity(args.bin_dir)
    launcher = sha256(Path(release[0]).read_bytes()).hexdigest()
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        folder = ROOT / ".build"
        folder.mkdir(exist_ok=True)
        raw = stack.enter_context(
            NamedTemporaryFile(
                mode="w", dir=folder, prefix="stress-", suffix=".jsonl", delete=False
            )
        )
        print("Raw stress records:", raw.name, file=sys.stderr, flush=True)
        base = Path(tmp).resolve()
        loads = {"cargo": [], "index": []}
        last = {}
        intervals = []

        def start(kind):
            dest = base / f"{kind}-{len(loads[kind])}"
            if kind == "cargo":
                argv = ["cargo", "build", "--release", "--offline", "--locked", "-j6"]
                env = dict(
                    os.environ, CARGO_TARGET_DIR=str(dest), CFLAGS="-fsigned-char"
                )
                cwd = ROOT / "native"
            else:
                cwd = dest / "work"
                home = dest / "home"
                home.mkdir(parents=True)
                shutil.copytree(args.source / args.project, cwd)
                with (cwd / ".gitignore").open("x") as f:
                    f.write(POLICY)
                argv = release + ["init", "--local-only", "-y", "."]
                env = dict(
                    os.environ,
                    HOME=str(home),
                    CODEGRAPH_TELEMETRY="0",
                    CODEGRAPH_NO_DAEMON="1",
                    CODEGRAPH_NO_UPDATE_CHECK="1",
                )
            child = stack.enter_context(
                sp.Popen(argv, cwd=cwd, env=env, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
            )
            loads[kind].append(child)
            last[kind] = monotonic()

        def live():
            return {
                k: {i for i, p in enumerate(jobs) if p.poll() is None}
                for k, jobs in loads.items()
            }

        def boundary(phase):
            if phase == "start":
                # Stagger clean builds so a link finishing mid-edit need
                # not invalidate a run. Never start work inside the timer.
                for kind, seconds in (("cargo", 20), ("index", 55)):
                    n = len(live()[kind])
                    if args.maximum_load:
                        for _ in range(required - n):
                            start(kind)
                    elif not n or (n == 1 and monotonic() - last[kind] >= seconds):
                        start(kind)
                intervals.append([live()])
            else:
                intervals[-1].append(live())

        stream = stack.enter_context(closing(measurements(args, boundary=boundary)))
        rows = [next(stream)]
        record(raw, dict(rows[0], launcher=launcher, required_per_kind=required))
        for _ in range(required):
            start("index")
            start("cargo")
        sleep(2)
        for event in stream:
            rows.append(event)
            if event["event"] == "edit":
                record(raw, event, intervals[-1])
                print(
                    event["cycle"],
                    event["action"],
                    round(event["wall_ms"]),
                    coverage(*intervals[-1], required=required),
                    file=sys.stderr,
                    flush=True,
                )
        for kind, jobs in loads.items():
            for child in jobs:
                if child.wait() != 0:
                    raise RuntimeError(f"{kind} load failed")
        if (
            identity(args.bin_dir) != before
            or sha256(Path(release[0]).read_bytes()).hexdigest() != launcher
        ):
            raise ValueError("binary changed during stress replay")
        hashes = dict(zip(("bloodgraph", "bloodgraph-worker"), before, strict=True))
        score = audit(rows, hashes, percentiles=True)
        print(score, hashes, "release launcher", launcher, file=sys.stderr)
        results = []
        for edit, (first, last_seen) in zip(rows[1:-1], intervals, strict=True):
            result = {
                k: edit[k]
                for k in (
                    "cycle",
                    "action",
                    "correct",
                    "alive",
                    "rebuild",
                    "passed",
                    "wall_ms",
                    "write_ms",
                    "live_ms",
                    "dependency_ms",
                    "index_bytes",
                    "wal_bytes",
                )
            }
            result.update(
                reader_min_ms=min(edit["client_ms"]),
                reader_max_ms=max(edit["client_ms"]),
                builds=len(first["cargo"] & last_seen["cargo"]),
                indexes=len(first["index"] & last_seen["index"]),
                overlap=coverage(first, last_seen, required),
            )
            results.append(result)
        writer = csv.DictWriter(
            sys.stdout, fieldnames=list(results[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(results)
        covered = all(r["overlap"] for r in results)
        record(
            raw,
            dict(
                event="audited",
                score=score,
                overlap=covered,
                accepted=covered and score["passed"] == 30,
            ),
        )
        if not covered:
            sys.exit("insufficient load overlap")
        if score["passed"] != 30:
            sys.exit("stress gate failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--node", default="node")
    parser.add_argument(
        "--maximum-load", action="store_true",
        help="require two builds and two indexes spanning every timed edit",
    )
    parser.set_defaults(project="typescript", clients=8, cycles=10)
    from timing_guard import exclusive

    with exclusive(ROOT):
        replay(parser.parse_args())
