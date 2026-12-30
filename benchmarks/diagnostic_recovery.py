"""Perturb parser diagnostics in disposable copies of the pinned language matrix."""

import argparse
from contextlib import closing
import csv
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from graph_equivalence import TABLES, compare_table
from language_depth import corpus, extract_graph
from m1 import ROOT, references
from pilot import invoke


# Repair the delimiters, not missing libraries or unresolved names. Keep the
# non-ASCII input intact. A package-to-program substitution is a route control,
# NOT a repair of a Delphi package.
FIXES = {
    "broken-app.app.src": [("sup, ]", "sup]"), ("stdlib, ,", "stdlib,")],
    "broken-template.cfm": [
        ("format( a ;", "format( a );"),
        ("save( ;", "save( );"),
        ("#trim( role ;", "#trim( role )#"),
        ("SELECT ( FROM WHERE = #", "SELECT 1"),
        ("AND (>", "AND true>"),
        ("broken( >", "broken( )>"),
    ],
    "Example.dpk": [
        ("package Example;\ncontains ExampleUnit;", "program Example;\nbegin")
    ],
}
for ext, old, new in [
    ("R", '" ]', '")'),
    ("cpp", "g(é;", "g(é);"),
    ("cs", 'Grüße("ü😀";', 'Grüße("ü😀");'),
    ("dart", '😀" }', '😀"); }'),
    ("kt", '😀"\n', '😀")\n'),
    ("lua", '😀"\n', '😀"))\n'),
    ("luau", '😀"\n', '😀"))\n'),
    ("php", ". $name;", ". $name);"),
    ("rb", ", name\n", ", name)\n"),
    ("rs", '😀"\n', '😀")\n'),
    ("scala", '😀"\n', '😀")\n'),
    ("swift", '😀"\n', '😀")\n'),
    ("tf", '😀" ]', '😀"'),
    ("vb", '😀"\n', '😀")\n'),
]:
    FIXES["broken-wide." + ext] = [(old, new)]


def change(name, text):
    for old, new in FIXES[name]:
        if text.count(old) != 1:
            raise ValueError(f"{name}: expected exactly one {old!r}")
        text = text.replace(old, new)
    return text


def collect(graph, files, kind):
    items = set().union(*(rows for (_, k), rows in graph.items() if k == kind))
    if kind == "files" and items != set(files):
        raise ValueError("coverage changed")
    return items


def compare_sync(base, fresh):
    def open_index(work):
        path = work / ".bloodgraph/index.sqlite"
        wal = Path(str(path) + "-wal")
        if wal.exists() and wal.stat().st_size:
            raise ValueError("uncheckpointed index")
        return closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True))

    with open_index(base) as left, open_index(fresh) as right:
        for name in TABLES:
            compare_table(left, right, name)


def audit(repo, base, commands):
    tree = base / "inputs"
    files = corpus(repo, tree)
    paths = sorted(p for p in files if Path(p).name in FIXES)
    if len(files) != 211 or sorted(Path(p).name for p in paths) != sorted(FIXES):
        raise ValueError("diagnostic input inventory changed")
    original = {p: (tree / p).read_bytes() for p in paths}
    modified = {
        p: change(Path(p).name, raw.decode()).encode() for p, raw in original.items()
    }
    stages = {}
    for stage, edits in (("original", {}), ("changed", modified)):
        dest = base / stage
        dest.mkdir()
        for p, data in edits.items():
            (tree / p).write_bytes(data)
        stages[stage] = {}
        for label, command in commands.items():
            graph = extract_graph(label, command, tree, dest, files)
            collect(graph, files, "files")
            stages[stage][label] = (
                collect(graph, files, "diagnostics"),
                collect(graph, files, "declarations"),
            )

    # Start from a separate changed graph. Restore damage, then edit again.
    label = "bloodgraph"
    cmd = commands[label]
    extract_graph(label, cmd, base / "inputs", base, files)
    work = base / label
    for stage, changes in (("original", original), ("changed", modified)):
        for path, data in changes.items():
            (work / path).write_bytes(data)
        invoke(cmd + ["sync"], work, base / "bloodgraph-home")
        compare_sync(work, base / stage / label)

    for label in commands:
        before, nodes = stages["original"][label]
        after, updated = stages["changed"][label]
        if (before | after) - set(paths):
            raise ValueError(f"{label}: review new diagnostic files")
        for p in paths:
            yield dict(
                engine=label,
                path=p,
                change="program control" if p.endswith(".dpk") else "syntax edit",
                warned_before=int(p in before),
                warned_after=int(p in after),
                declarations_before=sum(n[4] == p and n[1] != "file" for n in nodes),
                declarations_after=sum(n[4] == p and n[1] != "file" for n in updated),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    args = parser.parse_args()
    repo = Path(os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")).resolve()
    with TemporaryDirectory() as tmp:
        rows = list(audit(repo, Path(tmp).resolve(), references(args)))
        out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


if __name__ == "__main__":
    main()
