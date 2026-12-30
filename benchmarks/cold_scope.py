"""Fresh indexes on the M1 source manifest with identical explicit vendor policy."""

from argparse import ArgumentParser
from contextlib import closing
import csv
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import platform
import re
import shutil
import sqlite3
from statistics import median
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from m1 import (
    ROOT,
    PROJECTS,
    MANIFEST,
    audit,
    check_inputs,
    cpu,
    emit,
    ms,
    references,
    timed_index,
)
from score import ENGINES, paired, read

POLICY = "!vendor/\n"
THRESHOLDS = {"wall_ms": 0.5, "cpu_ms": 0.5, "sampled_rss": 0.7, "index_bytes": 0.7}


def orders():
    for trial in range(10):
        shift = (trial // 2) % 3
        order = ENGINES[shift:] + ENGINES[:shift]
        for engine in order[::-1] if trial % 2 else order:
            yield trial, engine


def measure(cmd, engine, src, spec):
    native = engine == "bloodgraph"
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        home = base / "home"
        home.mkdir()
        work = base / "work"
        shutil.copytree(src, work)
        with (work / ".gitignore").open("x") as policy:
            policy.write(POLICY)
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        argv = cmd + (["index"] if native else ["init", "--local-only", "-y", "."])
        start_cpu = cpu()
        started = perf_counter_ns()
        result, rss = timed_index(argv, work, env)
        wall = ms(started)
        elapsed_cpu = cpu() - start_cpu
        if result.returncode:
            raise RuntimeError(f"{engine} indexing failed ({result.returncode})")
        directory = work / (".bloodgraph" if native else ".codegraph")
        storage = sum(p.stat().st_size for p in directory.rglob("*") if p.is_file())
        stats = audit(work, native, spec["questions"])
        db = directory / ("index.sqlite" if native else "codegraph.db")
        with closing(
            sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as conn:
            indexed = {p for (p,) in conn.execute("SELECT path FROM files")}
        contents = spec["files"]
        if any(
            sha256((work / k).read_bytes()).hexdigest() != v
            for k, v in contents.items()
        ):
            raise ValueError("input edited during comparison")
        return dict(
            wall_ms=wall,
            cpu_ms=elapsed_cpu,
            index_bytes=storage,
            sampled_rss=rss,
            missing=len(contents.keys() - indexed),
            unexpected=len(indexed - contents.keys()),
            definition_misses=len(stats["missing_defs"]),
            calls=stats["call_rows"],
            incomplete=json.loads(result.stdout)["incomplete"] if native else None,
        )


def analyze(rows):
    if not rows:
        raise ValueError("empty run")
    header = rows[0]
    if (
        header["event"] != "start"
        or header["manifest"] != MANIFEST
        or header["policy"] != POLICY
        or header["project"] not in PROJECTS
        or not re.fullmatch(r"[a-f0-9]{40}", header["revision"])
        or not re.fullmatch(r"v24[.]\d+[.]\d+", header["node"])
        or set(header["binaries"]) != {*ENGINES, "worker"}
        or any(
            not re.fullmatch(r"[0-9a-f]{64}", x) for x in header["binaries"].values()
        )
        or len(header["host"]) != 3
        or not all(header["host"])
    ):
        raise ValueError("unmatched input")
    if [(r["trial"], r["engine"]) for r in rows[1:]] != list(orders()):
        raise ValueError("need ten complete, ordered trials")
    samples = {label: [] for label in ENGINES}
    for r in rows[1:]:
        if r["event"] != "index" or any(
            not (type(r[k]) in (float, int) and r[k] > 0 and isfinite(r[k]))
            for k in THRESHOLDS
        ):
            raise ValueError("invalid cost")
        if (
            any(
                type(r[k]) is not int or r[k] != 0
                for k in ("missing", "unexpected", "definition_misses")
            )
            or type(r["calls"]) is not int
            or r["calls"] < 1
            or (
                (type(r["incomplete"]) is not int or r["incomplete"] != 0)
                if r["engine"] == "bloodgraph"
                else r["incomplete"] is not None
            )
        ):
            raise ValueError("coverage mismatch or incomplete extraction")
        samples[r["engine"]].append(r)
    for label, group in samples.items():
        if len({r["calls"] for r in group}) != 1:
            raise ValueError(f"variable call coverage: {label}")
    for metric, threshold in THRESHOLDS.items():
        values = {k: [r[metric] for r in group] for k, group in samples.items()}
        for engine in ENGINES[1:]:
            candidate = values["bloodgraph"]
            baseline = values[engine]
            low, high = paired(baseline, candidate)
            yield dict(
                project=header["project"],
                revision=header["revision"][:12],
                metric=metric,
                reference=engine,
                trials=len(baseline),
                candidate_median=median(candidate),
                reference_median=median(baseline),
                ratio=median(candidate) / median(baseline),
                low=low,
                high=high,
                target=threshold,
                candidate_calls=samples["bloodgraph"][0]["calls"],
                reference_calls=samples[engine][0]["calls"],
            )


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--project", choices=tuple(PROJECTS))
    mode.add_argument("--score", type=Path)
    parser.add_argument("--node")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    args = parser.parse_args()
    if args.score:
        cells = list(analyze(read(args.score)))
        writer = csv.DictWriter(
            sys.stdout, fieldnames=list(cells[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(cells)
        return
    if not args.node:
        parser.error("need Node 24 for the development build")

    def git(*args):
        return sp.check_output(["git", *args], cwd=ROOT, text=True).strip()

    if git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("need committed candidate")
    import psutil

    manifest = check_inputs(args.source)[args.project]
    commands = references(args)
    revision = git("rev-parse", "HEAD")

    def fingerprints():
        files = {key: Path(cmd[-1]) for key, cmd in commands.items()}
        files["worker"] = args.bin_dir / "bloodgraph-worker"
        return {key: sha256(p.read_bytes()).hexdigest() for key, p in files.items()}

    digests = fingerprints()
    emit(
        event="start",
        revision=revision,
        project=args.project,
        manifest=MANIFEST,
        policy=POLICY,
        binaries=digests,
        threads=psutil.cpu_count(),
        ram=psutil.virtual_memory().total,
        host=[platform.system(), platform.machine(), platform.release()],
        node=sp.check_output([args.node, "-v"], text=True).strip(),
    )
    for trial, engine in orders():
        emit(
            event="index",
            trial=trial,
            engine=engine,
            **measure(commands[engine], engine, args.source / args.project, manifest),
        )
    if (
        fingerprints() != digests
        or check_inputs(args.source)[args.project] != manifest
        or git("rev-parse", "HEAD") != revision
    ):
        raise ValueError("binary or source drift")
    emit(event="complete")


if __name__ == "__main__":
    main()
