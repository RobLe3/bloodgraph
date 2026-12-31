"""Reconcile raw calls, common line granularity and directed pairs, not truth."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

from cold_scope import POLICY
from competitive import ENGINES, PINS
from m1 import ROOT, MANIFEST, check_inputs
from prepare import PROJECTS


def checked_scope(db, files, extra):
    actual = {r[0] for r in db.execute("SELECT path FROM files")}
    source = set(files)
    if not source <= actual or not actual - source <= set(extra):
        raise ValueError(
            f"source mismatch: missing {sorted(source - actual)[:5]}, unexpected {sorted(actual - source - set(extra))[:5]}"
        )
    return sorted(actual - source)


def inventory(db, native, files):
    if {r[0] for r in db.execute("SELECT path FROM files")} != set(files):
        raise ValueError("file scope mismatch")
    nodes = {
        row[0]: row[1:]
        for row in db.execute(
            "SELECT id,path,name,start,col,kind FROM symbols"
            if native
            else "SELECT id,file_path,name,start_line,start_column,kind FROM nodes"
        )
    }
    # Never silently collapse two declarations sharing coordinates.
    counts = Counter(nodes.values())
    sites = Counter()
    details = []
    for src, dst, line, kind, column in db.execute(
        "SELECT src,dst,line,kind,NULL FROM edges WHERE kind IN ('calls','callback_calls')"
        if native
        else "SELECT source,target,line,kind,col FROM edges WHERE kind='calls'"
    ):

        def endpoint(key):
            row = nodes[key]
            return (*row, key if counts[row] > 1 else None)

        left, right = endpoint(src), endpoint(dst)
        sites[left, right, line] += 1
        details.append((left, right, line, kind, column, src, dst))
    return sites, details


def compare(project, peer, left, right, ledger):
    groups = defaultdict(list)
    for site in left.keys() | right.keys():
        src, dst, line = site
        scope = "vendor" if src[0].startswith("vendor/") else "application"
        target = "vendor" if dst[0].startswith("vendor/") else "application"
        groups[scope, target, Path(src[0]).suffix].append(site)
    for (scope, target, ext), sites in sorted(groups.items()):
        key = dict(
            project=project, peer=peer, caller=scope, target=target, extension=ext
        )
        for unit in ("rows", "line_sites", "pairs"):

            def measure(counter):
                if unit == "pairs":
                    return Counter({s[:2]: 1 for s in sites if counter[s]})
                return Counter(
                    {
                        s: counter[s] if unit == "rows" else 1
                        for s in sites
                        if counter[s]
                    }
                )

            a, b = measure(left), measure(right)
            yield dict(
                **key,
                unit=unit,
                candidate=a.total(),
                reference=b.total(),
                shared=(a & b).total(),
                only_candidate=(a - b).total(),
                only_reference=(b - a).total(),
            )
        for s in sorted(sites, key=repr):
            if left[s] != right[s]:
                print(
                    json.dumps(
                        dict(
                            **key,
                            source=s[0],
                            destination=s[1],
                            line=s[2],
                            candidate=left[s],
                            reference=right[s],
                            decision="unresolved evidence",
                        )
                    ),
                    file=ledger,
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kit", required=True, type=Path, help="trusted local3 harness directory"
    )
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--project", choices=PROJECTS, required=True)
    for name in ("bg", "node", *PINS):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument(
        "--workspace-repo",
        type=Path,
        help="separate Excalidraw control: project pinned package metadata into every engine copy",
    )
    args = parser.parse_args()
    if args.workspace_repo and args.project != "excalidraw":
        parser.error("--workspace-repo requires --project excalidraw")
    import sys

    sys.path.insert(0, str(args.kit.resolve(strict=True)))
    import host

    if host.PINS != PINS:
        raise ValueError("unexpected CodeGraph pins")
    args.candidate = host.git_head(args.bg.resolve())
    tools, meta = host.prepare(args, ENGINES)
    spec = check_inputs(args.source)[args.project]
    extra = {}
    if args.workspace_repo:
        from workspace_replay import metadata

        extra = metadata(args.workspace_repo, spec)
        meta["workspace_metadata"] = {
            name: sha256(data).hexdigest() for name, data in extra.items()
        }
    args.out.mkdir(parents=True)
    meta.update(manifest=MANIFEST, source=spec["pin"], project=args.project)
    (args.out / "builds.json").write_text(json.dumps(meta, sort_keys=True))
    observed = {}
    for engine, tool in tools.items():
        native = engine == "bloodgraph"
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            work = root / "work"
            shutil.copytree(args.source / args.project, work)
            with (work / ".gitignore").open("x") as f:
                f.write(POLICY)
            for name, data in extra.items():
                with (work / name).open("xb") as f:
                    f.write(data)
            env = host.environment(root / "home", tool["node"])
            env.update(tool["extra"])
            cmd = tool["cmd"] + (
                ["index"] if native else ["init", "--local-only", "-y", "."]
            )
            with (args.out / (engine + ".log")).open("xb") as log:
                sp.run(
                    cmd,
                    cwd=work,
                    env=env,
                    stdin=sp.DEVNULL,
                    stdout=log,
                    stderr=sp.STDOUT,
                    check=True,
                    timeout=180,
                )
            if any((work / name).read_bytes() != data for name, data in extra.items()):
                raise ValueError("workspace metadata changed")
            host.db_info(work, engine, tool["version"])
            file = work / (
                ".bloodgraph/index.sqlite" if native else ".codegraph/codegraph.db"
            )
            import sqlview

            with closing(sqlite3.connect(sqlview.uri(file), uri=True)) as db:
                error = "error" if native else "errors"
                if db.execute(
                    f"SELECT count(*) FROM files WHERE {error} NOT IN ('','[]','null')"
                ).fetchone()[0]:
                    raise ValueError("parser diagnostics need review")
                additional = checked_scope(db, spec["files"], extra)
                observed[engine], details = inventory(
                    db, native, set(spec["files"]) | set(additional)
                )
                if extra:
                    outside = sum(
                        a[0] in additional or b[0] in additional for a, b, *_ in details
                    )
                    scope = dict(
                        source=len(spec["files"]),
                        metadata=additional,
                        metadata_calls=outside,
                    )
                    (args.out / (engine + ".scope.json")).write_text(json.dumps(scope))
                    if outside:
                        raise ValueError(
                            "metadata has call endpoints; review scope before scoring"
                        )
            with (args.out / (engine + ".jsonl")).open("x") as raw:
                for detail in sorted(details, key=repr):
                    print(json.dumps(detail), file=raw)
    if host.prepare(args, ENGINES)[1] != {
        k: meta[k] for k in ("machine", "kit", "node_sha", "node", "builds")
    }:
        raise ValueError("changed build")
    with (args.out / "review.jsonl").open("x") as ledger:
        rows = [
            r
            for peer in PINS
            for r in compare(
                args.project, peer, observed["bloodgraph"], observed[peer], ledger
            )
        ]
    with (args.out / "summary.csv").open("x", newline="") as out:
        writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    hashes = {
        p.name: sha256(p.read_bytes()).hexdigest()
        for p in args.out.iterdir()
        if p.is_file()
    }
    (args.out / "hashes.json").write_text(json.dumps(hashes, sort_keys=True))


if __name__ == "__main__":
    main()
