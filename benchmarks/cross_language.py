"""Perturb foreign names in disposable copies of the language-depth corpus."""

import argparse
import csv
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from language_depth import corpus, extract_graph
from m1 import ROOT, references

PREFIX = "__tests__/fixtures/kernel-parity/"
# Each arm changes a single target name, never a caller. Lines are declaration
# anchors, not call positions. Pascal declares and implements the same name.
PROBES = [
    (
        "torture.tf",
        55,
        "cond    =",
        "otherCond    =",
        ("constant", "cond", "otherCond"),
        1,
        [("torture.cfc", 99), ("torture.sol", 110)],
    ),
    (
        "torture.liquid",
        12,
        "section 'header'",
        "section 'otherHeader'",
        ("component", "header", "otherHeader"),
        1,
        [("broken-template.cfm", 1)],
    ),
    (
        "torture.liquid",
        20,
        "capture trimmed-",
        "capture otherTrimmed-",
        ("variable", "trimmed", "otherTrimmed"),
        1,
        [("torture.swift", 161)],
    ),
    (
        "broken-wide.scala",
        15,
        "def helper(",
        "def otherHelper(",
        ("method", "helper", "otherHelper"),
        1,
        [("broken-wide.kt", 9)],
    ),
    (
        "preparse-pascal.pas",
        42,
        "function Get:",
        "function OtherGet:",
        ("function", "Get", "OtherGet"),
        2,
        [("torture.tsx", 24)],
    ),
]


def inspect_graph(files, graph):
    if {p for (_, k), bucket in graph.items() if k == "files" for p in bucket} != set(
        files
    ):
        raise ValueError("incomplete file coverage")
    nodes = [
        r for (_, k), bucket in graph.items() if k == "declarations" for r in bucket
    ]
    calls = {
        (a, b) for (_, k), bucket in graph.items() if k == "calls" for a, b, _ in bucket
    }

    def one(path, line, kind=None, name=None):
        hits = [
            r[0]
            for r in nodes
            if r[4] == PREFIX + path
            and r[5] == line
            and (kind is None or r[1:3] == (kind, name))
        ]
        if len(hits) != 1:
            raise ValueError(
                f"{path}:{line} {kind} {name}: {len(hits)} matching declarations"
            )
        return hits[0]

    def hit(src, line, dst, start, kind=None, name=None):
        return int((one(src, line), one(dst, start, kind, name)) in calls)

    if not hit("broken-template.cfm", 1, "broken-template.cfm", 6):
        raise ValueError("lost same-file positive control")
    return hit


def measure(label, cmd, tree, files, base):
    before = inspect_graph(files, extract_graph(label, cmd, tree, base, files))
    for target, start, original, replacement, (kind, old, new), n, callers in PROBES:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            copy = folder / "inputs"
            shutil.copytree(tree, copy)
            path = copy / PREFIX / target
            raw = path.read_bytes()
            if raw.count(original.encode()) != n or replacement.encode() in raw:
                raise ValueError("changed fixture")
            path.write_bytes(raw.replace(original.encode(), replacement.encode()))
            after = inspect_graph(files, extract_graph(label, cmd, copy, folder, files))
            for src, line in callers:
                yield dict(
                    engine=label,
                    caller=src,
                    source_start=line,
                    foreign_target=target,
                    target_start=start,
                    before=before(src, line, target, start, kind, old),
                    renamed=after(src, line, target, start, kind, new),
                    local_before=before("broken-wide.kt", 9, "broken-wide.kt", 12)
                    if src == "broken-wide.kt"
                    else "",
                    local_after=after("broken-wide.kt", 9, "broken-wide.kt", 12)
                    if src == "broken-wide.kt"
                    else "",
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--repo", type=Path, default=ROOT.parent / "codegraph")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "inputs"
        files = corpus(args.repo, tree)
        rows = [
            r
            for label, cmd in references(args).items()
            for r in measure(label, cmd, tree, files, base)
        ]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
