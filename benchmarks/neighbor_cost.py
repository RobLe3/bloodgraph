"""Alternate two local builds on the original development neighbor queries."""

from argparse import ArgumentParser
from collections import defaultdict
from contextlib import ExitStack
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from candidate_cost import identity
from freeze import QUOTAS
from m1 import ROOT, MANIFEST, check_inputs, ms, session
from score import paired, percentile
from semantic import request_for


def check_text(before, after, identical=False):
    """Distinguish a feature addition from identical-work measurements."""
    annotated = after.startswith(("Self-call:", "Self-call [callback]:"))
    if before == after:
        return annotated
    if not annotated or identical:
        raise ValueError("answer changed")
    lines = after.splitlines()
    while lines and lines[0].startswith(("Self-call:", "Self-call [callback]:")):
        lines.pop(0)
    if before != ("\n".join(lines) or "No matches."):
        raise ValueError("external answer changed")
    return True


def compare(project, group, builds, source, identical):
    with TemporaryDirectory() as tmp, ExitStack() as stack:
        connections = []
        for i, folder in enumerate(builds):
            base = Path(tmp).resolve() / str(i)
            root, home = base / "work", base / "home"
            home.mkdir(parents=True)
            shutil.copytree(source / project, root)
            env = dict(
                os.environ,
                HOME=str(home),
                PATH="",
                CODEGRAPH_MCP_TOOLS="search,callers,callees",
            )
            cmd = [folder / "bloodgraph"]
            sp.run(
                cmd + ["index"],
                cwd=root,
                env=env,
                check=True,
                capture_output=True,
                timeout=180,
            )
            rpc = stack.enter_context(
                session(cmd, root, env, True, raw=True, compat=True)
            )
            connections.append((root, rpc))
        cases = [c for c in group["cases"] if c["task"] in ("callers", "callees")]
        metrics = defaultdict(list)
        for j, case in enumerate(cases):
            requests = [
                request_for(case, root, True, "compat") for root, _ in connections
            ]
            samples = [[], []]
            baseline = [None, None]
            for step in range(31):
                for i in (0, 1) if (step + j) % 2 == 0 else (1, 0):
                    name, arguments = requests[i]
                    started = perf_counter_ns()
                    reply = connections[i][1](
                        "tools/call", {"name": name, "arguments": arguments}
                    )
                    elapsed = ms(started)
                    if reply.get("isError"):
                        raise ValueError("tool error")
                    text = reply["content"][0]["text"]
                    if not step:
                        baseline[i] = text
                    else:
                        if text != baseline[i]:
                            raise ValueError("response changed during replay")
                        samples[i].append(elapsed)
            annotated = check_text(*baseline, identical=identical)
            key = (
                case["task"],
                Path(case["file"]).suffix,
                case["file"].startswith("vendor/"),
                annotated,
            )
            for p in (50, 95, 99):
                metrics[key + (f"p{p}_ms",)].append(
                    tuple(percentile(v, p) for v in samples)
                )
            metrics[key + ("bytes",)].append(tuple(len(t.encode()) for t in baseline))
        for (task, ext, vendor, annotation, metric), pairs in sorted(metrics.items()):
            old, new = zip(*pairs)
            low, high = paired(old, new) or (None, None)
            yield (
                project,
                task,
                ext,
                vendor,
                annotation,
                metric,
                len(pairs),
                median(old),
                median(new),
                median(new) / median(old),
                low,
                high,
            )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", default=ROOT / "dist", type=Path)
    parser.add_argument(
        "--identical", action="store_true", help="reject even added recursion notes"
    )
    args = parser.parse_args()
    builds = [args.previous.resolve(), args.candidate.resolve()]
    fingerprints = [identity(f) for f in builds]
    if fingerprints[0] == fingerprints[1]:
        raise ValueError("identical binaries")
    source = ROOT / ".build/m1-src"
    check_inputs(source)
    folder = ROOT / ".build/semantic"
    raw = (folder / "development.json").read_bytes()
    data = json.loads(raw)
    if (
        data["manifest"] != MANIFEST
        or sha256(raw).hexdigest()
        != json.loads((folder / "commitments.json").read_text())["development"]
        or set(data["projects"]) != set(QUOTAS)
        or any(
            sum(c["task"] == task for c in data["projects"][k]["cases"]) != n
            for k, (n, _) in QUOTAS.items()
            for task in ("callers", "callees")
        )
    ):
        raise ValueError("expected original development experiment")
    rows = [
        r
        for project, group in data["projects"].items()
        for r in compare(project, group, builds, source, args.identical)
    ]
    if [identity(f) for f in builds] != fingerprints:
        raise ValueError("binary drift")
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(
        "project,task,extension,vendor,annotated,metric,questions,previous,candidate,ratio,low,high".split(
            ","
        )
    )
    out.writerows(rows)


if __name__ == "__main__":
    main()
