"""Audit README routes and directed graph differences; not a correctness oracle."""

import argparse
from collections import defaultdict
from contextlib import closing
import csv
from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess as sp
import sys
import tarfile
from tempfile import TemporaryDirectory

from m1 import references
from pilot import ROOT, PIN, invoke

# Missing exact-case routes and the shared .h path need independent inputs.
# Keep these separate from the upstream tree: file names influence resolution.
SUPPLEMENTS = {
    "plain.h": "int extra_c(void) { return 1; }",
    "extension.cc": "int extra_cpp() { return 2; }",
    "device.cuh": "__device__ int extra_device() { return 3; }",
    "extra.mjs": "export function extraModule() { return 4; }",
    "Example.dpk": "package Example;\ncontains ExampleUnit;\nend.",
    "Example.lpr": "program Example;\nprocedure RunExample; begin end;\nbegin RunExample; end.",
    "extension.r": "extra_r <- function() 5",
    "extension.tofu": 'variable "extra_tofu" { default = 6 }',
    "example.app": "{application, example, [{mod, {example_app, []}}]}.",
}
HEADERS = {
    "plain.h": "C",
    "cpp-macro-methods.h": "C++",
    "torture-objc.h": "Objective-C",
}


def routes(doc):
    section = (
        doc.split("## Supported Languages\n", 1)[1]
        .split("\n## ", 1)[0]
        .split("\n### ", 1)[0]
    )
    table = {}
    for row in section.splitlines():
        if not row.startswith("|"):
            continue
        _, language, extensions, *_ = row.split("|")
        if language.strip() == "Language" or not language.strip("- "):
            continue
        suffixes = re.findall(r"`(\.[a-zA-Z.]+)`", extensions)
        if not suffixes or language.strip() in table:
            raise ValueError(f"unhandled README row: {row}")
        table[language.strip()] = suffixes
    if not table:
        raise ValueError("no language rows")
    return table


def group(file, table):
    if file.endswith(".h"):
        return HEADERS[Path(file).name], ".h"
    hits = [
        (name, ext)
        for name, exts in table.items()
        for ext in exts
        if file.endswith(ext)
    ]
    if not hits:
        return None
    if len(hits) != 1:
        raise ValueError(f"ambiguous route: {file}")
    return hits[0]


def corpus(repo, tree):
    raw = sp.check_output(
        [
            "git",
            "-C",
            repo,
            "archive",
            PIN,
            "README.md",
            "__tests__/fixtures/kernel-parity",
        ]
    )
    with tarfile.open(fileobj=BytesIO(raw)) as archive:
        table = routes(archive.extractfile("README.md").read().decode())
        for item in archive:
            if (
                not item.isfile()
                or item.name == "README.md"
                or not group(item.name, table)
            ):
                continue
            dst = tree / item.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(archive.extractfile(item).read())
    for name, body in SUPPLEMENTS.items():
        (tree / "supplement").mkdir(exist_ok=True)
        (tree / "supplement" / name).write_text(body + "\n")
    files = {
        p.relative_to(tree).as_posix(): group(p.name, table)
        for p in tree.rglob("*")
        if p.is_file()
    }
    missing = {(name, ext) for name, exts in table.items() for ext in exts} - set(
        files.values()
    )
    if missing:
        raise ValueError(f"README routes without a fixture: {sorted(missing)}")
    return files


def snapshot(db, native, files):
    buckets = defaultdict(set)
    paths = {r[0] for r in db.execute("SELECT path FROM files")}
    if paths - set(files):
        raise ValueError("unexpected indexed files")
    for path in paths:
        buckets[files[path], "files"].add(path)
    for path, error in db.execute(
        "SELECT path,error FROM files" if native else "SELECT path,errors FROM files"
    ):
        if error and error != "[]":
            buckets[files[path], "diagnostics"].add(path)
    nodes = {}
    for node in db.execute(
        "SELECT id,kind,name,q,path,start,end,col FROM symbols"
        if native
        else "SELECT id,kind,name,qualified_name,file_path,start_line,end_line,start_column FROM nodes"
    ):
        nodes[node[0]] = node[4]
        buckets[files[node[4]], "declarations"].add(node)
    for src, dst, kind in db.execute(
        "SELECT src,dst,kind FROM edges"
        if native
        else "SELECT source,target,kind FROM edges"
    ):
        if src not in nodes or dst not in nodes:
            raise ValueError("dangling edge")
        if kind == "callback_calls":
            kind = "calls"
        metric = (
            "calls"
            if kind == "calls"
            else "contains"
            if kind == "contains"
            else "other"
        )
        buckets[files[nodes[src]], metric].add((src, dst, kind))
    return buckets


def compare(files, graphs):
    for language, suffix in sorted(set(files.values())):
        route = (language, suffix)
        count = sum(g == route for g in files.values())
        for ref in ("release", "development"):
            row = dict(language=language, extension=suffix, reference=ref, inputs=count)
            row["bg_diagnostics"] = len(graphs["bloodgraph"][route, "diagnostics"])
            row["ref_diagnostics"] = len(graphs[ref][route, "diagnostics"])
            for metric in ("files", "declarations", "contains", "calls", "other"):
                a = graphs["bloodgraph"][route, metric]
                b = graphs[ref][route, metric]
                row[metric + "_shared"] = len(a & b)
                row[metric + "_bg_only"] = len(a - b)
                row[metric + "_ref_only"] = len(b - a)
            yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    args = parser.parse_args()
    repo = Path(os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")).resolve()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "inputs"
        files = corpus(repo, tree)
        graphs = {}
        for label, cmd in references(args).items():
            work = base / label
            home = base / (label + "-home")
            home.mkdir()
            shutil.copytree(tree, work)
            bg = label == "bloodgraph"
            invoke(
                cmd + (["index"] if bg else ["init", "--local-only", "-y", "."]),
                work,
                home,
            )
            path = work / (
                ".bloodgraph/index.sqlite" if bg else ".codegraph/codegraph.db"
            )
            # Closed disposable DBs only. Never ignore an outstanding WAL.
            wal = Path(str(path) + "-wal")
            if wal.exists() and wal.stat().st_size:
                raise RuntimeError("uncheckpointed index")
            with closing(
                sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)
            ) as db:
                graphs[label] = snapshot(db, bg, files)
                if bg:
                    print(
                        "Candidate files with diagnostics:",
                        db.execute(
                            "SELECT count(*) FROM files WHERE error IS NOT NULL AND error!=''"
                        ).fetchone()[0],
                        file=sys.stderr,
                    )
        rows = list(compare(files, graphs))
        writer = csv.DictWriter(
            sys.stdout, fieldnames=list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
