"""Score only the development split. No holdout option is exposed here."""

import argparse
import json
import os
import re
import shutil
import subprocess as sp
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from freeze import QUOTAS, TASKS
from m1 import MANIFEST, ROOT, check_inputs, definitions, emit, ms, references, session


def relations(text, bg, scope):
    if bg:
        entries = [
            (name.split("::")[-1], file)
            for file, name in re.findall(r"^(.+?):\d+:\d+  \S+ (.+)$", text, re.M)
        ]
    else:
        entries = re.findall(
            r"^-(?!.* — via ) (\w+) \([^)]+\) - (.+?):\d+.*$", text, re.M
        )
    return {name for name, file in entries if scope.get(name) == file}


def source(case, root):
    data = (root / case["file"]).read_bytes().decode("utf8").encode("utf-16-le")
    left = 2 * case["offset"]
    raw = data[left : left + 2 * case["length"]].decode("utf-16-le")
    if sha256(raw.encode()).hexdigest() != case["hash"]:
        raise ValueError("answer key drift")
    return raw


def assess(case, reply, root, bg, scope):
    error = bool(reply.get("isError"))
    text = "\n".join(x["text"] for x in reply["content"] if x["type"] == "text")
    task = case["task"]
    extra = {}
    if task == "node":
        needle = source(case, root)
        actual = {True} if needle in text else set()
        expected = {True}
        extra["normalized"] = not error and needle.replace(
            "\r\n", "\n"
        ) in text.replace("\r\n", "\n")
    elif task == "query":
        actual = set(definitions(text, bg)[:1])
        expected = {(case["file"], case["line"])}
    else:
        actual = relations(text, bg, scope)
        expected = set(case["targets"])
    if error:
        actual = set()
    return dict(
        task=task,
        name=case["name"],
        suffix=Path(case["file"]).suffix,
        vendor=case["file"].startswith("vendor/"),
        error=error,
        bytes=len(text.encode()),
        exact=not error and actual == expected,
        hits=len(actual & expected),
        missed=sorted(expected - actual),
        extra=sorted(actual - expected),
        **extra,
    )


def run(label, cmd, project, snapshot, group):
    bg = label == "bloodgraph"
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        work = base / "work"
        home = base / "home"
        home.mkdir()
        shutil.copytree(snapshot / project, work)
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_MCP_TOOLS="search,node,callers,callees",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        sp.run(
            cmd + (["index"] if bg else ["init", "--local-only", "-y", "."]),
            cwd=work,
            env=env,
            capture_output=True,
            check=True,
            timeout=600,
        )
        with session(cmd, work, env, bg, raw=True) as rpc:
            names = {t["name"] for t in rpc("tools/list", {})["tools"]}
            for case in group["cases"]:
                op = case["task"]
                tool = (
                    "bloodgraph_" + op
                    if bg
                    else "codegraph_" + ("search" if op == "query" else op)
                )
                if tool not in names:
                    raise RuntimeError("unavailable tool: " + tool)
                args = {
                    "projectPath": str(work),
                    "query" if op == "query" else "symbol": case["name"],
                }
                if not bg and op == "node":
                    args["includeCode"] = True
                start = perf_counter_ns()
                result = rpc("tools/call", {"name": tool, "arguments": args})
                duration = ms(start)
                record = assess(case, result, work, bg, group["scope"])
                emit(
                    event="answer",
                    project=project,
                    engine=label,
                    wall_ms=duration,
                    **record,
                )
                yield record


def summarize(rows):
    buckets = defaultdict(list)
    for r in rows:
        buckets[r["task"], r["vendor"], r["suffix"]].append(r)
    for (task, vendor, suffix), group in buckets.items():
        tp = sum(r["hits"] for r in group)
        fp = sum(len(r["extra"]) for r in group)
        fn = sum(len(r["missed"]) for r in group)
        yield dict(
            task=task,
            suffix=suffix,
            vendor=vendor,
            n=len(group),
            correct=sum(r["exact"] for r in group),
            errors=sum(r["error"] for r in group),
            hits=tp,
            extra=fp,
            missed=fn,
            precision=tp / (tp + fp) if tp + fp else None,
            recall=tp / (tp + fn),
            f1=2 * tp / (2 * tp + fp + fn),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--node", default="node")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--paired", action="store_true")
    args = parser.parse_args()
    check_inputs(args.source)
    split = ROOT / ".build/semantic"
    raw = (split / "development.json").read_bytes()
    fingerprint = sha256(raw).hexdigest()
    if (
        fingerprint
        != json.loads((split / "commitments.json").read_text())["development"]
    ):
        raise ValueError("modified development corpus")
    data = json.loads(raw)
    if data["manifest"] != MANIFEST:
        raise ValueError("unexpected source manifest")
    cmds = (
        references(args)
        if args.paired
        else {"bloodgraph": [args.bin_dir.resolve() / "bloodgraph"]}
    )
    emit(
        event="start",
        development=fingerprint,
        binaries={
            k: sha256((args.bin_dir / k).read_bytes()).hexdigest()
            for k in ("bloodgraph", "bloodgraph-worker")
        },
    )
    for i, (project, (n, _)) in enumerate(QUOTAS.items()):
        group = data["projects"][project]
        if len(set(q["name"] for q in group["cases"])) != 4 * n or any(
            sum(q["task"] == task for q in group["cases"]) != n for task in TASKS
        ):
            raise ValueError("wrong development sample")
        labels = list(cmds)
        for label in labels[i:] + labels[:i]:
            records = list(run(label, cmds[label], project, args.source, group))
            for stats in summarize(records):
                emit(event="score", engine=label, project=project, **stats)
    emit(event="complete")


if __name__ == "__main__":
    main()
