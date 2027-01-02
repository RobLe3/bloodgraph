"""Audit genuine JS/TS imports, same-name decoys and unbound calls with TypeScript."""
import argparse
from collections import Counter
import re
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

from m1 import references
from pilot import ROOT, invoke


def fixture(state):
    sources = {}
    for i, (caller, provider) in enumerate(
        (("ts", "js"), ("tsx", "jsx"), ("js", "ts"), ("jsx", "tsx"))
    ):
        sources[f"real{i}.{provider}"] = f"export function run{i}() {{ return 1; }}\n"
        sources[f"other{i}.{provider}"] = (
            f"export function run{i}() {{ return 2; }}\n"
            f"export function stray{i}() {{ return 3; }}\n"
        )
        imported = f"import {{ run{i} as chosen{i} }} from './real{i}';"
        if state == "redirect":
            imported = imported.replace("./real", "./other")
        elif state == "bind":
            imported += f" import {{ stray{i} }} from './other{i}';"
        sources[f"client{i}.{caller}"] = (
            f"{imported}\n"
            f"export function ok{i}() {{ return chosen{i}(); }}\n"
            f"export function missing{i}() {{ return stray{i}(); }}\n"
        )
    return sources


def check_oracle(rows, state):
    expected = []
    for i, (caller, target) in enumerate(
        (("ts", "js"), ("tsx", "jsx"), ("js", "ts"), ("jsx", "tsx"))
    ):
        target_file = ("other" if state == "redirect" else "real") + f"{i}.{target}"
        extra = [f"other{i}.{target}", f"stray{i}"] if state == "bind" else [None, None]
        expected.extend([
            [f"client{i}.{caller}", f"ok{i}", 2, target_file, f"run{i}"],
            [f"client{i}.{caller}", f"missing{i}", 3, *extra],
        ])
    if sorted(rows) != sorted(expected):
        raise ValueError(f"compiler disagrees: {rows}")


def observed(db, native):
    table, path, src, dst = (("symbols", "path", "src", "dst") if native else
                             ("nodes", "file_path", "source", "target"))
    return [list(row) for row in db.execute(f"""
        SELECT s.{path},s.name,e.line,t.{path},t.name FROM edges e
        JOIN {table} s ON s.id=e.{src} JOIN {table} t ON t.id=e.{dst}
        WHERE e.kind IN ('calls','callback_calls') ORDER BY 1,2,3,4,5""")]


def read_index(work, native, sources):
    index = work / (".bloodgraph/index.sqlite" if native else ".codegraph/codegraph.db")
    wal = Path(str(index) + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise RuntimeError("uncheckpointed index")
    with closing(sqlite3.connect(index.as_uri() + "?immutable=1", uri=True)) as db:
        if set(x[0] for x in db.execute("SELECT path FROM files")) != set(sources):
            raise ValueError("coverage mismatch")
        table, path = ("symbols", "path") if native else ("nodes", "file_path")
        names = Counter(db.execute(f"SELECT {path},name FROM {table} WHERE kind='function'"))
        if names != Counter((file, name) for file, text in sources.items()
                            for name in re.findall(r"export function (\w+)\(", text)):
            raise ValueError(f"function inventory mismatch: {names}")
        graph = {}
        if native:
            for table in ("files", "symbols", "edges", "refs", "bindings", "project_identity",
                          "static_members", "next_roots", "workspace_entries"):
                graph[table] = Counter(db.execute("SELECT * FROM " + table))
        return observed(db, native), graph


def write(work, sources):
    for name, text in sources.items():
        path = work / name
        data = text.encode()
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        engines = references(args)
        compiler = args.oracle.resolve() / "node_modules/typescript"
        failures = []
        for state in ("initial", "redirect", "bind", "restore"):
            sources = fixture(state)
            hashes = {k: sha256(v.encode()).hexdigest() for k, v in sources.items()}
            write(base, sources)
            rows = json.loads(sp.check_output([
                args.node, Path(__file__).with_suffix(".cjs").resolve(),
                compiler, *[base / name for name in sources],
            ]))
            check_oracle(rows, state)
            print(json.dumps(dict(engine="ts5.9.3", state=state, files=hashes, sites=rows)))
            for engine, cmd in engines.items():
                native = engine == "bloodgraph"
                if not native and state != "initial":
                    continue
                work, home = base / engine, base / (engine + "-home")
                work.mkdir(exist_ok=True)
                home.mkdir(exist_ok=True)
                write(work, sources)
                if state != "initial":
                    invoke(cmd + ["sync"], work, home)
                    synced = read_index(work, True, sources)
                invoke(cmd + (["index"] if native else ["init", "--local-only", "-y", "."]), work, home)
                actual, graph = read_index(work, native, sources)
                same = None if state == "initial" else synced == (actual, graph)
                print(json.dumps(dict(engine=engine, state=state, equivalent=same, sites=actual)))
                if native and (actual != sorted(r for r in rows if r[3] is not None) or same is False):
                    failures.append(state)
        if failures:
            raise SystemExit(f"Bloodgraph mixed-call or sync mismatch: {failures}")


if __name__ == "__main__":
    main()
