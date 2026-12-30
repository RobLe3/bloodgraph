"""Perturb foreign names in disposable copies of the language-depth corpus."""

import argparse
import csv
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from language_depth import corpus, differences, extract_graph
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


EXTENDED = [
    (
        "torture.tsx",
        204,
        "reset: () => set",
        "otherReset: () => set",
        ("function", "reset", "otherReset"),
        1,
        [("torture-ts.ets", 52)],
    ),
    (
        "torture-ts.ets",
        10,
        "export function render(",
        "export function otherRender(",
        ("function", "render", "otherRender"),
        1,
        [("torture.astro", 1), ("broken-template.js", 5), ("torture-tsx.vue", 8)],
    ),
    (
        "torture-js.svelte",
        24,
        "export function load(",
        "export function otherLoad(",
        ("function", "load", "otherLoad"),
        1,
        [("torture.astro", 1), ("broken-shapes.ts", 15), ("torture-setup.vue", 1)],
    ),
    (
        "broken-shapes.m",
        33,
        "void helper(int a)",
        "void otherHelper(int a)",
        ("function", "helper", "otherHelper"),
        1,
        [("broken-shapes.cpp", 21)],
    ),
    (
        "torture.tsx",
        200,
        "fetchUser: async",
        "otherFetchUser: async",
        ("function", "fetchUser", "otherFetchUser"),
        1,
        [("torture.js", 61)],
    ),
    (
        "torture.vue",
        74,
        "function format(v)",
        "function otherFormat(v)",
        ("function", "format", "otherFormat"),
        1,
        [
            ("broken-shapes.jsx", 9),
            ("torture.svelte", 1),
            ("broken-wide.ts", 2),
            ("broken-shapes.tsx", 9),
        ],
    ),
    (
        "torture.kt",
        152,
        "fun register(w: WidgetK)",
        "fun otherRegister(w: WidgetK)",
        ("method", "register", "otherRegister"),
        1,
        [("torture.scala", 50), ("torture.scala", 164)],
    ),
    (
        "torture-ts.ets",
        52,
        "select(item) {",
        "otherSelect(item) {",
        ("method", "select", "otherSelect"),
        1,
        [("torture.svelte", 1)],
    ),
    (
        "commonjs-flow.js",
        16,
        "function render(props: Props)",
        "function otherRender(props: Props)",
        ("function", "render", "otherRender"),
        1,
        [("broken-shapes.tsx", 1)],
    ),
    (
        "Torture.cs",
        64,
        "public int Sum() => Compute",
        "public int OtherSum() => Compute",
        ("method", "Sum", "OtherSum"),
        1,
        [("broken-shapes.vb", 28)],
    ),
    (
        "torture.tsx",
        197,
        "export const useStore =",
        "export const otherUseStore =",
        ("constant", "useStore", "otherUseStore"),
        1,
        [("torture-setup.vue", 1)],
    ),
    (
        "preparse-flow.js",
        20,
        "export function check(input:",
        "export function otherCheck(input:",
        ("function", "check", "otherCheck"),
        1,
        [("torture.vue", 61)],
    ),
]


def foreign_sources(files, graphs):
    """Require one probe for every peer-only cross-language call and no others."""
    expected = [
        (PREFIX + src, line, PREFIX + dst, start, kind, name)
        for dst, start, _, _, (kind, name, _), _, callers in PROBES + EXTENDED
        for src, line in callers
    ]
    sources = {}
    actual = {"release": [], "development": []}
    by_id = {
        label: {
            r[0]: r
            for (_, metric), bucket in graph.items()
            if metric == "declarations"
            for r in bucket
        }
        for label, graph in graphs.items()
    }
    for r in differences(files, graphs):
        if r["relation"] != "calls" or r["scope"] != "cross-language":
            continue
        label = r["only"]
        if label not in actual or r["absent_ids"] != "neither":
            raise ValueError("unexpected cross-language calls or absent declaration")
        src = by_id[label][r["source_id"]]
        dst = by_id[label][r["target_id"]]
        if sources.setdefault((src[4], src[5]), src[0]) != src[0]:
            raise ValueError("ambiguous caller anchor")
        actual[label].append((src[4], src[5], dst[4], dst[5], dst[1], dst[2]))
    if len(set(expected)) != len(expected) or any(
        sorted(found) != sorted(expected) for found in actual.values()
    ):
        raise ValueError("foreign calls changed; review the difference inventory")
    return sources


def inspect_graph(files, graph, sources=None):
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
        key = (PREFIX + src, line)
        if sources and key in sources:
            caller = sources[key]
            if not any(r[0] == caller and r[4:6] == key for r in nodes):
                raise ValueError("caller changed")
        else:
            caller = one(src, line)
        return int((caller, one(dst, start, kind, name)) in calls)

    if not hit("broken-template.cfm", 1, "broken-template.cfm", 6):
        raise ValueError("lost same-file positive control")
    return hit


def destinations(graph, caller):
    ids = {
        dst
        for (_, metric), bucket in graph.items()
        if metric == "calls"
        for src, dst, _ in bucket
        if src == caller
    }
    return {
        (r[4].removeprefix(PREFIX), r[5], r[1], r[2])
        for (_, metric), bucket in graph.items()
        if metric == "declarations"
        for r in bucket
        if r[0] in ids
    }


def redirects(before, after, caller, expected):
    a, b = destinations(before, caller), destinations(after, caller)

    def format_targets(rows):
        return ";".join(
            f"{p}:{line}:{kind}:{name}" for p, line, kind, name in sorted(rows)
        )

    return dict(
        other_removed=format_targets(a - b - {expected}),
        new_targets=format_targets(b - a),
    )


def measure(label, cmd, tree, files, graph, sources):
    before = inspect_graph(files, graph, sources)
    probes = PROBES + EXTENDED if sources else PROBES
    for target, start, original, replacement, (kind, old, new), n, callers in probes:
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            copy = folder / "inputs"
            shutil.copytree(tree, copy)
            path = copy / PREFIX / target
            raw = path.read_bytes()
            if raw.count(original.encode()) != n or replacement.encode() in raw:
                raise ValueError("changed fixture")
            path.write_bytes(raw.replace(original.encode(), replacement.encode()))
            changed = extract_graph(label, cmd, copy, folder, files)
            after = inspect_graph(files, changed, sources)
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
                    **(
                        redirects(
                            graph,
                            changed,
                            sources[PREFIX + src, line],
                            (target, start, kind, old),
                        )
                        if sources
                        else {}
                    ),
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--repo", type=Path, default=ROOT.parent / "codegraph")
    parser.add_argument(
        "--all",
        action="store_true",
        help="require and perturb the full peer-only cross-language call inventory",
    )
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "inputs"
        files = corpus(args.repo, tree)
        commands = references(args)
        graphs = {
            label: extract_graph(label, cmd, tree, base, files)
            for label, cmd in commands.items()
        }
        sources = foreign_sources(files, graphs) if args.all else None
        rows = [
            r
            for label, cmd in commands.items()
            for r in measure(label, cmd, tree, files, graphs[label], sources)
        ]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
