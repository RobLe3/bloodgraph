"""Audit README routes and directed graph differences; not a correctness oracle."""

import argparse
from collections import Counter, defaultdict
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


def differences(files, graphs):
    """Classify endpoint availability, never infer correctness from agreement."""
    nodes = {
        label: {
            row[0]: row
            for (_, metric), rows in graph.items()
            if metric == "declarations"
            for row in rows
        }
        for label, graph in graphs.items()
    }
    for route in sorted(set(files.values())):
        for ref in ("release", "development"):
            for left, right in (("bloodgraph", ref), (ref, "bloodgraph")):
                for metric in ("calls", "other", "contains"):
                    delta = graphs[left][route, metric] - graphs[right][route, metric]
                    for src, dst, kind in sorted(delta):
                        a, b = nodes[left][src], nodes[left][dst]
                        if a[4] == b[4]:
                            scope = "file"
                        elif files[a[4]][0] == files[b[4]][0]:
                            scope = "language"
                        else:
                            scope = "cross-language"
                        missing = [
                            key
                            for key, ident in (("source", src), ("target", dst))
                            if ident not in nodes[right]
                        ]
                        yield dict(
                            reference=ref,
                            only=left,
                            language=route[0],
                            extension=route[1],
                            relation=kind,
                            scope=scope,
                            absent_ids="+".join(missing) or "neither",
                            source_file=a[4],
                            source_line=a[5],
                            source_kind=a[1],
                            source_id=src,
                            target_file=b[4],
                            target_line=b[5],
                            target_kind=b[1],
                            target_id=dst,
                        )


def diagnostics(files, graphs):
    """Compare every warned file, including warnings present only on a peer."""

    def rows(graph, path):
        route = files[path]
        declarations = {
            node for node in graph[route, "declarations"] if node[4] == path
        }
        ids = {node[0] for node in declarations}
        outgoing = {
            edge
            for kind in ("calls", "contains", "other")
            for edge in graph[route, kind]
            if edge[0] in ids
        }
        return declarations, outgoing

    for path, route in sorted(files.items()):
        warned = {
            label for label, g in graphs.items() if path in g[route, "diagnostics"]
        }
        if not warned:
            continue
        a, b = rows(graphs["bloodgraph"], path)
        for label in ("release", "development"):
            c, d = rows(graphs[label], path)
            yield dict(
                path=path,
                reference=label,
                bg_warning=int("bloodgraph" in warned),
                ref_warning=int(label in warned),
                nodes_shared=len(a & c),
                nodes_bg_only=len(a - c),
                nodes_ref_only=len(c - a),
                outgoing_shared=len(b & d),
                outgoing_bg_only=len(b - d),
                outgoing_ref_only=len(d - b),
            )


def invocation_sites(db, native, swift, values=False):
    """Keep actual invocation lines and multiplicity, not just endpoint sets."""
    rows = db.execute(
        """SELECT s.path,e.src,e.dst,t.name,e.kind,e.line FROM edges e
           JOIN symbols s ON s.id=e.src JOIN symbols t ON t.id=e.dst
           WHERE s.path GLOB ? AND (? OR t.kind='class')
             AND (e.kind IN ('calls','instantiates') OR (? AND e.kind='references'))"""
        if native
        else """SELECT s.file_path,e.source,e.target,t.name,e.kind,e.line FROM edges e
           JOIN nodes s ON s.id=e.source JOIN nodes t ON t.id=e.target
           WHERE s.file_path GLOB ? AND (? OR t.kind='class')
             AND (e.kind IN ('calls','instantiates') OR (? AND e.kind='references'))""",
        ("*.swift" if swift else "*.dart", swift or values, values),
    )
    counts = Counter(rows)
    for (path, src, dst, name, kind, line), n in sorted(counts.items()):
        yield dict(
            path=path, source_id=src, target_id=dst, name=name,
            relation=kind, line=line, occurrences=n,
        )


def pascal_sites(db, native):
    """Include program entry points and unit imports as well as procedures."""
    table, path, src, dst = (("symbols", "path", "src", "dst") if native else
                             ("nodes", "file_path", "source", "target"))
    rows = db.execute(f"""SELECT s.{path},e.{src},e.{dst},t.name,e.kind,e.line FROM edges e
        JOIN {table} s ON s.id=e.{src} JOIN {table} t ON t.id=e.{dst}
        WHERE lower(substr(s.{path},-4)) IN ('.pas','.lpr','.dpr','.dpk')
        AND e.kind IN ('calls','imports','references','extends','implements')""")
    for (file, owner, target, name, kind, line), count in sorted(Counter(rows).items()):
        yield dict(path=file, source_id=owner, target_id=target, name=name,
                   relation=kind, line=line, occurrences=count)


def cross_sites(db, native, files):
    """Report all mixed-family edges, including shared edges and duplicate sites."""
    table, path, start, src, dst = (
        ("symbols", "path", "start", "src", "dst") if native else
        ("nodes", "file_path", "start_line", "source", "target"))
    rows = db.execute(f"""SELECT s.{path},s.{start},s.id,s.name,e.kind,e.line,
                                 t.{path},t.{start},t.id,t.name
        FROM edges e JOIN {table} s ON s.id=e.{src} JOIN {table} t ON t.id=e.{dst}
        WHERE s.{path} != t.{path}""")
    counts = Counter(r for r in rows if files[r[0]][0] != files[r[6]][0])
    for row, n in sorted(counts.items(), key=lambda item: tuple(map(str, item[0]))):
        file, owner, src_id, src_name, kind, site, target, decl, dst_id, dst_name = row
        yield dict(source_file=file, source_line=owner, source_id=src_id,
                   source_name=src_name, relation=kind, line=site,
                   target_file=target, target_line=decl, target_id=dst_id,
                   target_name=dst_name, occurrences=n)


def terraform_sites(db, native):
    """Keep competing declarations, including on files with diagnostics."""
    table, path, q, src, dst, start = (
        ("symbols", "path", "q", "src", "dst", "start") if native else
        ("nodes", "file_path", "qualified_name", "source", "target", "start_line"))
    rows = db.execute(f"""SELECT s.{path},s.id,e.line,t.{path},t.id,t.{start},t.kind,t.{q}
        FROM {table} t LEFT JOIN edges e ON t.id=e.{dst} AND e.kind='references'
        LEFT JOIN {table} s ON s.id=e.{src}
        WHERE (t.{path} GLOB '*.tf' OR t.{path} GLOB '*.tfvars' OR t.{path} GLOB '*.tofu')
          AND t.kind IN ('class','variable','constant','module','namespace')""")
    for row, count in sorted(Counter(rows).items(), key=lambda item: tuple(map(str, item[0]))):
        file, owner, line, target_path, target, declaration, kind, address = row
        yield dict(path=file, source_id=owner, line=line, target_path=target_path, target_id=target,
                   declaration=declaration, kind=kind, address=address, occurrences=count if owner else 0)


def extract_graph(label, cmd, tree, base, files, *, sites=None, swift=False, values=False, pascal=False, terraform=False, cross=False):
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
    path = work / (".bloodgraph/index.sqlite" if bg else ".codegraph/codegraph.db")
    # Closed disposable DBs only. Never ignore an outstanding WAL.
    wal = Path(str(path) + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise RuntimeError("uncheckpointed index")
    with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
        if sites is not None:
            if cross:
                selected = cross_sites(db, bg, files)
            elif terraform:
                selected = terraform_sites(db, bg)
            elif pascal:
                selected = pascal_sites(db, bg)
            else:
                selected = invocation_sites(db, bg, swift, values)
            sites.extend(dict(engine=label, **row) for row in selected)
        return snapshot(db, bg, files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    reports = parser.add_mutually_exclusive_group()
    reports.add_argument(
        "--diagnostics",
        action="store_true",
        help="compare declarations and outgoing edges on every warned file",
    )
    reports.add_argument(
        "--cross-sites",
        action="store_true",
        help="retain mixed-language relationships by direction, owner, target and site",
    )
    reports.add_argument(
        "--differences",
        action="store_true",
        help="emit one record per unshared directed relationship",
    )
    reports.add_argument(
        "--terraform-uses",
        action="store_true",
        help="retain Terraform declarations and references, including competing targets",
    )
    reports.add_argument(
        "--pascal-uses",
        action="store_true",
        help="retain Pascal calls, unit imports, references and inheritance by site",
    )
    reports.add_argument(
        "--dart-sites",
        action="store_true",
        help="retain Dart class calls and constructions by owner, target and line",
    )
    reports.add_argument(
        "--dart-uses",
        action="store_true",
        help="retain Dart calls, constructions and references for every target kind",
    )
    reports.add_argument(
        "--swift-sites",
        action="store_true",
        help="retain Swift calls and constructions by owner, target and line",
    )
    reports.add_argument(
        "--swift-uses",
        action="store_true",
        help="include Swift value and type references alongside calls and constructions",
    )
    args = parser.parse_args()
    repo = Path(os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")).resolve()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "inputs"
        files = corpus(repo, tree)
        graphs = {}
        swift = args.swift_sites or args.swift_uses
        sites = [] if args.dart_sites or args.dart_uses or swift or args.pascal_uses or args.terraform_uses or args.cross_sites else None
        for label, cmd in references(args).items():
            graph = extract_graph(
                label, cmd, tree, base, files, sites=sites, swift=swift,
                values=args.swift_uses or args.dart_uses, pascal=args.pascal_uses,
                terraform=args.terraform_uses, cross=args.cross_sites,
            )
            graphs[label] = graph
            if label == "bloodgraph":
                print(
                    "Candidate files with diagnostics:",
                    sum(
                        len(rows)
                        for (_, kind), rows in graph.items()
                        if kind == "diagnostics"
                    ),
                    file=sys.stderr,
                )
        report = (
            diagnostics
            if args.diagnostics
            else differences
            if args.differences
            else compare
        )
        rows = sites if sites is not None else list(report(files, graphs))
        if not rows:
            return
        writer = csv.DictWriter(
            sys.stdout, fieldnames=list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
