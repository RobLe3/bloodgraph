"""Plan or run the single-use paired M2 evaluation. No case names on stdout."""

import argparse
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess as sp
import sys

from freeze import QUOTAS
from m1 import ROOT, MANIFEST, check_inputs, references
from matched import check_pair, report
from score import ENGINES, read
from semantic import run
import refresh
import round2

CORPUS = ROOT / ".build/semantic"
REGISTER = "benchmarks/M2-candidate.json"
# Original commitments in PROGRESS.md, not hashes supplied by a caller.
EXPECTED = {
    "development": "371d340c921d305b125b77bf74015b93a5b95969fe5fbec50c1aa01b8579ce3d",
    "holdout": "c7157ecb3283b71e622a7a6cdb740dd18ba5fa877bb11b030fede5bf6404a14d",
}


@dataclass(frozen=True)
class Experiment:
    corpus: Path
    register: str
    expected: dict
    manifest: str
    projects: dict


ORIGINAL = Experiment(CORPUS, REGISTER, EXPECTED, MANIFEST, QUOTAS)
SECOND = Experiment(
    refresh.SPLIT,
    "benchmarks/M2-second-candidate.json",
    round2.EXPECTED,
    refresh.MANIFEST,
    refresh.COUNTS,
)


def git(*args):
    return sp.check_output(["git", *args], cwd=ROOT, text=True).strip()


def fingerprint(file):
    return sha256(file.read_bytes()).hexdigest()


def inputs(args, experiment=ORIGINAL):
    if git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("commit or isolate tracked changes before qualifying")
    if experiment is SECOND:
        refresh.verify(args.source)
    else:
        check_inputs(args.source)
    if (
        json.loads((experiment.corpus / "commitments.json").read_text())
        != experiment.expected
    ):
        raise ValueError("unexpected split commitments")
    cmds = references(args)
    return cmds, dict(
        event="start",
        manifest=experiment.manifest,
        clients=[1, 8],
        rounds=30,
        engines=list(ENGINES),
        profile="compat",
        binaries={
            k: fingerprint(args.bin_dir / k)
            for k in ("bloodgraph", "bloodgraph-worker")
        },
        reference_files={k: fingerprint(Path(cmds[k][-1])) for k in ENGINES[1:]},
    )


def preflight(cells):
    def group(c):
        return tuple(c[k] for k in ("project", "clients", "suffix", "vendor", "task"))

    native = {group(c): c for c in cells if c["engine"] == "bloodgraph"}
    for cell in cells:
        if cell["errors"] or cell["lost"] or cell["varying"]:
            raise ValueError("development error, loss or unstable answer")
        if cell["engine"] == "bloodgraph":
            continue
        if cell["task"] in ("callers", "callees"):
            ours = native[group(cell)]
            for key in ("precision", "recall"):
                if cell[key] is not None and (
                    ours[key] is None or ours[key] < cell[key]
                ):
                    raise ValueError("graph precision or recall regression")
        timed = cell["project"] == "typescript" or (
            cell["project"] in refresh.COUNTS
            and not cell["vendor"]
            and cell["suffix"] == ".ts"
        )
        if timed and any(
            cell[key] is None or cell[key] > 0.8 for key in ("p50_high", "p95_high")
        ):
            raise ValueError("TypeScript development latency not verified")


def plan(args, setup, revision, experiment=ORIGINAL):
    raw = (experiment.corpus / "development.json").read_bytes()
    if sha256(raw).hexdigest() != experiment.expected["development"]:
        raise ValueError("development data changed")
    pair = [read(path) for path in (args.forward, args.reverse)]
    check_pair(*pair)
    if pair[0][0] != dict(
        setup,
        reverse=False,
        development=experiment.expected["development"],
        revision=revision,
    ):
        raise ValueError("rerun development on this exact revision and binaries")
    for rows in pair:
        preflight(list(report(rows, raw)))
    return dict(
        candidate=revision,
        setup=setup,
        commitments=experiment.expected,
        host=[platform.system(), platform.machine(), platform.release()],
        development_runs=[fingerprint(args.forward), fingerprint(args.reverse)],
        orders=["forward", "reverse"],
    )


def registered(args, setup, experiment=ORIGINAL):
    # The registration must be the only change after the measured revision,
    # except for the human progress note. Do not silently score a new build.
    entry = json.loads(git("show", "HEAD:" + experiment.register))
    parent = git("rev-parse", "HEAD^")
    files = set(git("diff", "--name-only", parent, "HEAD").splitlines())
    if experiment.register not in files or files - {experiment.register, "PROGRESS.md"}:
        raise ValueError("need a dedicated registration commit")
    if entry != plan(args, setup, parent, experiment):
        raise ValueError("registration differs from this candidate or its evidence")
    return parent


def reserve(base, expected):
    # Consume the attempt even on an interrupted or failed evaluation.
    output = base / "evaluation"
    output.mkdir(mode=0o700)
    raw = (base / "holdout.json").read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("unexpected sample")
    return output, raw


def evaluate(cmds, setup, revision, source, output, raw, experiment=ORIGINAL):
    split = json.loads(raw)
    if (
        split["manifest"] != experiment.manifest
        or setup["manifest"] != experiment.manifest
        or sha256(raw).hexdigest() != experiment.expected["holdout"]
    ):
        raise ValueError("source drift")
    pair = []
    for reverse in (False, True):
        path = output / ("reverse.jsonl" if reverse else "forward.jsonl")
        with path.open("x") as stream:

            def save(**fields):
                print(json.dumps(fields, allow_nan=False), file=stream, flush=True)

            save(
                **setup,
                revision=revision,
                reverse=reverse,
                holdout=experiment.expected["holdout"],
            )
            for i, project in enumerate(experiment.projects):
                order = ENGINES[i:] + ENGINES[:i]
                for label in reversed(order) if reverse else order:
                    for _ in run(
                        label,
                        cmds[label],
                        project,
                        source,
                        split["projects"][project],
                        [1, 8],
                        30,
                        "compat",
                        record_reply=save,
                    ):
                        pass
            save(event="complete")
        pair.append(read(path))
    check_pair(*pair)
    return [cell for rows in pair for cell in report(rows, raw, partition="holdout")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "evaluate-once"))
    parser.add_argument("forward", type=Path)
    parser.add_argument("reverse", type=Path)
    parser.add_argument(
        "--round2", action="store_true", help="use the independent second sample"
    )
    parser.add_argument("--source", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--node", required=True)
    args = parser.parse_args()
    if args.action == "evaluate-once" and not args.round2:
        parser.error("original holdout permanently retired")
    experiment = SECOND if args.round2 else ORIGINAL
    args.source = args.source or (
        refresh.SOURCE if args.round2 else ROOT / ".build/m1-src"
    )
    cmds, setup = inputs(args, experiment)
    if args.action == "plan":
        print(
            json.dumps(
                plan(args, setup, git("rev-parse", "HEAD"), experiment),
                sort_keys=True,
                indent=2,
            )
        )
        return
    revision = registered(args, setup, experiment)
    try:
        output, raw = reserve(experiment.corpus, experiment.expected["holdout"])
        records = evaluate(cmds, setup, revision, args.source, output, raw, experiment)
        if (
            inputs(args, experiment)[1] != setup
            or git("rev-parse", "HEAD^") != revision
        ):
            raise ValueError("candidate changed")
        with (output / "cells.csv").open("x", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    except Exception:
        sys.exit("Evaluation blocked or interrupted. Do not retry an exposed sample.")
    print("Both orders scored. Review private aggregate cells; no automatic pass.")


if __name__ == "__main__":
    main()
