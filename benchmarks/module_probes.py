"""Audit the January handoff's 18 isolated module fixtures. No timing."""

import argparse
import ast
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

from call_inventory import inventory
from competitive import PINS

MANIFEST = "c828ef011ba69a0416d04fba3832eb97973d8d2574e789e5c8e63d00c6c3665e"


def digest(data):
    return sha256(data).hexdigest()


def literal_fixtures(raw):
    """Read only the fixed fixture literals. Never import or run reviewer code."""
    if digest(raw) != "ac8d620ec0c83d1f89519cfef464a1d550ea875885ff9c110c8f63f48337228f":
        raise ValueError("unexpected reviewer script")
    fn = next(n for n in ast.parse(raw).body
              if isinstance(n, ast.FunctionDef) and n.name == "fixtures")
    for stmt in fn.body:
        if not isinstance(stmt, ast.For):
            yield ast.literal_eval(stmt.value.value)
            continue
        # The JS/TS and C/C++ literals share a template in the packet.
        mapping = stmt.body[-1].value.value.elts[1]
        for language, ext, *extra in ast.literal_eval(stmt.iter):
            fmt = {"t": extra[0] if extra else "", "suffix": ".js" if ext == "js" else ""}
            files = {}
            for key, value in zip(mapping.keys, mapping.values, strict=True):
                name = ast.literal_eval(key.left) + ext
                if isinstance(value, ast.JoinedStr):
                    files[name] = "".join(fmt[x.value.id] if isinstance(x, ast.FormattedValue)
                                          else x.value for x in value.values)
                else:
                    files[name] = ast.literal_eval(value)
            yield language, files


def layouts(source):
    def rename(s):
        return s.replace("alternative", "variant").replace("Alternative", "Variant")

    for language, files in literal_fixtures(source):
        for name, body in files.items():
            yield f"original/{language}/{name}", body.encode()
            yield f"renamed/{language}/{rename(name)}", rename(body).encode()


def read_inputs(root):
    data = dict(layouts(root.read_bytes()))
    hashes = {name: digest(raw) for name, raw in data.items()}
    if digest(json.dumps(hashes, sort_keys=True).encode()) != MANIFEST:
        raise ValueError("expected both verified reviewer layouts")
    groups = {}
    for path, raw in data.items():
        layout, language, name = path.split("/")
        groups.setdefault((layout, language), {})[name] = raw
    return groups


def replay(cmd, native, files):
    with TemporaryDirectory() as home:
        work = Path(home) / "copy"
        work.mkdir()
        for name, body in files.items():
            (work / name).write_bytes(body)
        args = ["index"] if native else ["init", "--local-only", "-y", "."]
        sp.run(cmd + args, cwd=work, timeout=30, check=True, capture_output=True,
               env={"HOME": home, "PATH": "/usr/bin:/bin", "CODEGRAPH_TELEMETRY": "0",
                    "CODEGRAPH_NO_DAEMON": "1", "CODEGRAPH_NO_UPDATE_CHECK": "1"})
        db = work / (".bloodgraph/index.sqlite" if native else ".codegraph/codegraph.db")
        wal = Path(str(db) + "-wal")
        if not db.is_file() or (wal.exists() and wal.stat().st_size):
            raise ValueError("missing or uncheckpointed graph")
        with closing(sqlite3.connect(db.resolve().as_uri() + "?immutable=1", uri=True)) as conn:
            _, rows = inventory(conn, native, files)
        if any((work / name).read_bytes() != body for name, body in files.items()):
            raise ValueError("input changed")
        return rows


def score(files, rows):
    entry = next(n for n in files if Path(n).stem.lower() in ("lib", "entry"))
    provider = next(n for n in files if Path(n).stem.lower() == "provider")
    for key in ("local", "remote", "named"):
        expected = [entry if key == "local" else provider, key + "_sum"]
        found = [list(right[:2]) for left, right, *_ in rows
                 if left[:2] == (entry, "choose_" + key)]
        yield dict(case=key, expected=expected, observed=found, exact=found == [expected])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("inputs", "bin-dir", "builds", "node", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    args = parser.parse_args()
    groups = read_inputs(args.inputs)
    binary = args.bin_dir.resolve()
    commands = {"bloodgraph": [binary / "bloodgraph"]}
    identities = [binary / "bloodgraph", binary / "bloodgraph-worker", args.node.resolve()]
    for peer, pin in PINS.items():
        root = (args.builds / peer).resolve()
        if sp.check_output(["git", "-C", root, "rev-parse", "HEAD"], text=True).strip() != pin:
            raise ValueError("reference mismatch: " + peer)
        script = root / "dist/bin/codegraph.js"
        identities.append(script)
        commands[peer] = [args.node.resolve(), script]
    hashes = [digest(p.read_bytes()) for p in identities]
    incomplete = False
    with args.output.open("x") as stream:
        print(json.dumps(dict(manifest=MANIFEST, pins=PINS, sha256=hashes)), file=stream)
        for engine, cmd in commands.items():
            for (layout, lang), files in sorted(groups.items()):
                rows = replay(cmd, engine == "bloodgraph", files)
                cases = list(score(files, rows))
                print(json.dumps(dict(engine=engine, layout=layout, language=lang,
                                      cases=cases, calls=rows)), file=stream, flush=True)
                if engine == "bloodgraph" and not all(c["exact"] for c in cases):
                    incomplete = True
    if hashes != [digest(p.read_bytes()) for p in identities]:
        raise ValueError("binary or entry point changed")
    if incomplete:
        raise SystemExit("external-call gate open; see per-layout evidence")


if __name__ == "__main__":
    main()
