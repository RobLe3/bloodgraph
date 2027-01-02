"""Check workspace remapping against frozen source, compiler positives and rebuilds."""

from argparse import ArgumentParser
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

from call_inventory import inventory
from candidate_cost import identity
from cold_scope import POLICY
from dense import snapshot
from m1 import ROOT, check_inputs


def metadata(repo, manifest):
    paths = ["pnpm-workspace.yaml", "tsconfig.json", "packages/tsconfig.base.json"]
    for package in sorted({p.split("/")[1] for p in manifest["files"]}):
        paths.extend(
            f"packages/{package}/{n}" for n in ("package.json", "tsconfig.json")
        )
    return {
        p: sp.check_output(["git", "-C", repo, "show", manifest["pin"] + ":" + p])
        for p in paths
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--repo", type=Path, default=ROOT / ".build/inputs/excalidraw")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    for option in ("baseline", "oracle", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    manifest = check_inputs(args.source)["excalidraw"]
    binary = args.bin_dir.resolve()
    pair = identity(binary)
    baseline = (args.baseline / "bloodgraph.jsonl").read_bytes()
    digest = sha256(baseline).hexdigest()
    if (
        digest
        != json.loads((args.baseline / "hashes.json").read_text())["bloodgraph.jsonl"]
    ):
        raise ValueError("baseline changed")
    old = Counter(
        (tuple(a), tuple(b), line, kind)
        for a, b, line, kind, *_ in map(json.loads, baseline.splitlines())
    )
    oracle = args.oracle.read_bytes()
    raw, mapped = map(json.loads, oracle.splitlines())
    sites = set(map(tuple, mapped["sites"]))
    if (
        raw["enriched"]
        or not mapped["enriched"]
        or raw["sites"]
        or not sites
        or not raw["pin"] == mapped["pin"] == manifest["pin"]
        or raw["selected"] != mapped["selected"]
    ):
        raise ValueError("compiler control mismatch")
    extra = metadata(args.repo, manifest)
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    inputs = dict(
        pair=pair,
        baseline=digest,
        oracle=sha256(oracle).hexdigest(),
        pin=manifest["pin"],
        metadata={k: sha256(v).hexdigest() for k, v in extra.items()},
    )
    (out / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")
    with TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        work = home / "copy"
        shutil.copytree(args.source / "excalidraw", work)
        (work / ".gitignore").write_text(POLICY)

        def run(label, action, enriched):
            result = sp.check_output(
                [binary / "bloodgraph", action],
                cwd=work,
                env={"HOME": str(home), "PATH": ""},
                timeout=120,
            )
            (out / (label + ".stdout")).write_bytes(result)
            state = snapshot(work)
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                _, rows = inventory(db, True, manifest["files"])
            with (out / (label + ".jsonl")).open("w") as stream:
                for row in sorted(rows, key=repr):
                    print(json.dumps(row), file=stream)
            current = Counter((a, b, line, kind) for a, b, line, kind, *_ in rows)
            calls = {(a[0], line, b[0], b[1], b[2]) for a, b, line, *_ in rows}
            found = sites & calls
            fanout = Counter(s[:2] for s in calls)
            report = dict(
                phase=label,
                tables=state,
                added=(current - old).total(),
                lost=(old - current).total(),
                positives=len(found),
                competing_lines=len({s[:2] for s in found if fanout[s[:2]] > 1}),
            )
            print(json.dumps(report), flush=True)
            if (
                json.loads(result)["incomplete"]
                or old - current
                or (enriched and found != sites)
                or (not enriched and old != current)
            ):
                raise ValueError(
                    "changed calls, missing control or incomplete graph: " + label
                )
            return state

        before = run("source", "index", False)
        for file, data in extra.items():
            with (work / file).open("xb") as f:
                f.write(data)
        after = run("add", "sync", True)
        if after != run("rebuild", "index", True):
            raise ValueError("remap diverged from rebuild")
        (work / "pnpm-workspace.yaml").unlink()
        if before != run("remove", "sync", False):
            raise ValueError("removal did not restore original graph")
    if identity(binary) != pair:
        raise ValueError("changed build")
    (out / "hashes.json").write_text(
        json.dumps(
            {p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())},
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
