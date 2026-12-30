"""Generate development and withheld semantic cases without running any engine."""

import argparse
import json
import secrets
import subprocess as sp
from hashlib import sha256
from pathlib import Path

from m1 import MANIFEST, ROOT, check_inputs

# Counts per task, per split. Each project contributes all four tasks.
QUOTAS = {"codegraph": (30, 10), "typescript": (30, 10), "excalidraw": (15, 5)}
TASKS = ("callers", "callees", "query", "node")


def digest(value):
    return sha256(value.encode()).hexdigest()


def select(rows, seed, quota):
    """Split by file, including the graph endpoints used for scoring."""

    def order(label):
        return digest(seed + ":" + label)

    paths = sorted({x["file"] for x in rows}, key=order)
    border = len(paths) * 2 // 3
    partitions = (set(paths[:border]), set(paths[border:]))
    output = []
    for files, n in zip(partitions, quota, strict=True):
        local = {x["name"]: x for x in rows if x["file"] in files}
        selected = []
        used = set()
        for task in TASKS:
            cases = []
            for name in sorted(local, key=lambda k: order(task + k)):
                if name in used:
                    continue
                x = local[name]
                case = {k: v for k, v in x.items() if k not in ("callers", "callees")}
                case["task"] = task
                if task in ("callers", "callees"):
                    # Evaluate only local, unambiguous declarations the checker
                    # could name; never use the other partition as a negative.
                    keys = [k for k in x[task] if k in local]
                    if not keys or len(keys) > 10:
                        continue
                    case["targets"] = sorted(keys)
                if task == "node" and x["bytes"] > 4096:
                    continue
                cases.append(case)
                used.add(name)
                if len(cases) == n:
                    break
            if len(cases) != n:
                raise ValueError(f"insufficient {task} cases")
            selected.extend(cases)
        output.append(
            dict(cases=selected, scope={k: v["file"] for k, v in local.items()})
        )
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--node", default="node")
    parser.add_argument("--dest", type=Path, default=ROOT / ".build/semantic")
    args = parser.parse_args()
    check_inputs(args.source)
    freeze(args, MANIFEST, QUOTAS)


def freeze(args, manifest, quotas):
    # Reserve the destination before generating anything. Never silently
    # reshuffle an existing holdout, even after a failed trial.
    args.dest.mkdir(mode=0o700, parents=True)
    seed = secrets.token_hex(32)
    parts = [{}, {}]
    for project, quota in quotas.items():
        rows = json.loads(
            sp.check_output(
                [
                    args.node,
                    ROOT / "benchmarks/semantic.cjs",
                    args.oracle.resolve() / "node_modules/typescript/lib/typescript.js",
                    args.source.resolve(),
                    project,
                ],
                timeout=180,
            )
        )
        pair = select(rows, seed + project, quota)
        for part, cases in zip(parts, pair, strict=True):
            part[project] = cases
    fingerprints = {}
    for filename, projects in zip(("development", "holdout"), parts, strict=True):
        data = json.dumps(dict(manifest=manifest, projects=projects), sort_keys=True)
        dest = args.dest / (filename + ".json")
        with dest.open("x") as f:
            f.write(data)
        dest.chmod(0o400)
        fingerprints[filename] = digest(data)
        print(filename, sum(len(p["cases"]) for p in projects.values()), digest(data))
    (args.dest / "commitments.json").write_text(
        json.dumps(fingerprints, sort_keys=True)
    )


if __name__ == "__main__":
    main()
