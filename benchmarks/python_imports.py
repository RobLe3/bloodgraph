"""Static Python call controls: independent repeated names or reviewer inputs. No timing."""

import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp
import symtable
import sys
from tempfile import TemporaryDirectory

from call_inventory import inventory
from candidate_cost import identity
from competitive import PINS
from language_cells import indexed
from prepare import hashes


def fixture(tree):
    """Deliberately repeat declaration names. Global name guesses cannot pass."""
    groups = {}
    for i in range(500):
        module = f"provider_{i:03}"
        path = f"consumer_{i:03}.py"
        form, statement, target = (
            ("named", f"from {module} import publish", "publish"),
            ("alias", f"from {module} import publish as send", "send"),
            ("module", f"import {module}", f"{module}.publish"),
            ("module_alias", f"import {module} as api", "api.publish"),
        )[i % 4]
        groups[path] = form
        (tree / f"{module}.py").write_bytes(
            f"def leaf():\n    return {i}\n"
            "def publish():\n    return leaf()\n"
            "def unused():\n    return None\n".encode()
        )
        (tree / path).write_bytes(
            f"{statement}\n"
            f"def invoke():\n    return {target}()\n"
            "def run():\n    return invoke()\n"
            "def leaf():\n    return None\n".encode()
        )
    return groups


def review_fixture(tree):
    """Reconstruct the public January review inputs; never run third-party code."""
    groups = {}
    digest = sha256()
    for i in range(1000):
        name = f"{i:04}"
        path = f"m{name}.py"
        head, suffix = "# local module", ""
        if i % 2 == 0:
            peer = f"{i+1:04}"
            head = f"from m{peer} import leaf{peer} as other{name}"
            suffix = f" + other{name}()"
            groups[path] = "alias_plus_local"
        data = "\n\n".join((
            head,
            f"def leaf{name}(): return 7",
            f"def entry{name}(): return leaf{name}(){suffix}",
            f"def unused{name}(): return 0\n",
        )).encode()
        digest.update(path.encode() + b"\0" + data + b"\0")
        (tree / path).write_bytes(data)
    # SHA recorded for each of the 16 archived native/python.jsonl rows.
    if digest.hexdigest() != "fa47be3a5f7bdf2bcdee027d3a89f5cbb4b90e09a418de10a2b2aaf923a63b25":
        raise ValueError("review input drift")
    return groups


def oracle(tree):
    """Resolve the generated subset via CPython without importing any source."""
    functions, pending = {}, []
    for file in sorted(tree.glob("*.py")):
        source = file.read_text(encoding="utf-8")
        table = symtable.symtable(source, file.name, "exec")
        imports = {}
        for node in ast.parse(source, filename=file.name).body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                (item,) = node.names
                name = item.asname or item.name
                if not table.lookup(name).is_imported():
                    raise ValueError("unexpected import scope")
                if isinstance(node, ast.Import):
                    imports[name] = (item.name + ".py", None)
                else:
                    imports[name] = (node.module + ".py", item.name)
                continue
            if not isinstance(node, ast.FunctionDef):
                raise ValueError("unexpected module statement")
            owner = file.name, node.name
            scope = table.lookup(node.name).get_namespace()
            functions[owner] = (*owner, node.lineno, node.col_offset, "function", None)
            for call in (c for c in ast.walk(node) if isinstance(c, ast.Call)):
                expr = call.func
                base = expr.value if isinstance(expr, ast.Attribute) else expr
                if (
                    not isinstance(base, ast.Name)
                    or not scope.lookup(base.id).is_global()
                ):
                    raise ValueError("unexpected call scope")
                module, member = imports.get(base.id, (file.name, base.id))
                if isinstance(expr, ast.Attribute):
                    if member is not None:
                        raise ValueError("not a module binding")
                    member = expr.attr
                pending.append((owner, (module, member), call.lineno))
    expected = Counter(
        (functions[src], functions[dst], line, "calls") for src, dst, line in pending
    )
    imported = sum(a[0] != b[0] for a, b, _, _ in expected)
    if len(functions) != 3000 or len(expected) != 1500 or imported != 500:
        raise ValueError("oracle coverage changed")
    return Counter(functions.values()), expected


def score(expected, observed, groups):
    hits = expected & observed
    imported = Counter()
    for (caller, target, _, _), count in hits.items():
        if caller[0] != target[0]:
            imported[groups[caller[0]]] += count
    return dict(
        correct=hits.total(),
        local=hits.total() - imported.total(),
        imported=imported.total(),
        per_form={key: imported[key] for key in sorted(set(groups.values()))},
        missing=(expected - observed).total(),
        extra=(observed - expected).total(),
    )


def write(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, sort_keys=True)
        stream.write("\n")


def fingerprint(label, command):
    if label == "bloodgraph":
        return dict(zip(("launcher", "worker"), identity(command[0].parent)))
    node, entry = command
    checkout = entry.parents[2]
    pin = sp.check_output(["git", "rev-parse", "HEAD"], cwd=checkout, text=True).strip()
    if pin != PINS[label] or sp.check_output(
        ["git", "status", "--porcelain", "--untracked-files=no"], cwd=checkout
    ):
        raise ValueError(f"{label} source differs from benchmark pin")
    return dict(
        pin=pin,
        cli=sha256(entry.read_bytes()).hexdigest(),
        node=sha256(node.read_bytes()).hexdigest(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, required=True)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--node", type=Path)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--development", type=Path)
    parser.add_argument("--review", action="store_true", help="use the January reviewer input")
    args = parser.parse_args()
    engines = {"bloodgraph": [args.bin_dir.resolve() / "bloodgraph"]}
    if any((args.node, args.release, args.development)):
        if not all((args.node, args.release, args.development)):
            parser.error("supply --node, --release and --development together")
        for label in PINS:
            entry = getattr(args, label).resolve() / "dist/bin/codegraph.js"
            engines[label] = [args.node.resolve(), entry]
    out = args.evidence_dir
    out.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "source"
        tree.mkdir()
        groups = review_fixture(tree) if args.review else fixture(tree)
        declarations, expected = oracle(tree)
        manifest = hashes(tree)
        counts = [500] if args.review else [125] * 4
        if len(manifest) != 1000 or sorted(Counter(groups.values()).values()) != counts:
            raise ValueError("fixture coverage changed")
        write(out / "manifest.json", manifest)
        write(
            out / "oracle.json",
            dict(
                python=sys.version,
                groups=groups,
                functions=sorted(declarations.elements()),
                calls=sorted(expected.elements()),
            ),
        )
        for label, command in engines.items():
            fingerprint_before = fingerprint(label, command)
            with indexed(label, command, tree, base / label, diagnose=True) as (
                db,
                native,
            ):
                if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise ValueError("index integrity check failed")
                _, raw = inventory(db, native, manifest)
                observed = Counter(row[:4] for row in raw)
                functions = Counter(
                    (*row, None)
                    for row in db.execute(
                        "SELECT path,name,start,col,kind FROM symbols WHERE kind='function'"
                        if native
                        else "SELECT file_path,name,start_line,start_column,kind FROM nodes WHERE kind='function'"
                    )
                )
                errors = [
                    path
                    for path, error in db.execute(
                        "SELECT path,error FROM files"
                        if native
                        else "SELECT path,errors FROM files"
                    )
                    if error not in (None, "", "[]", "null")
                ]
            if fingerprint_before != fingerprint(label, command) or any(
                sha256((base / label / "work" / name).read_bytes()).hexdigest()
                != digest
                for name, digest in manifest.items()
            ):
                raise ValueError("engine or input changed")
            exact = not errors and functions == declarations and observed == expected
            summary = dict(
                engine=label,
                files=len(manifest),
                diagnostics=len(errors),
                functions=(functions & declarations).total(),
                extra_functions=(functions - declarations).total(),
                **score(expected, observed, groups),
                exact=exact,
            )
            write(
                out / f"{label}.json",
                dict(
                    summary=summary,
                    fingerprint=fingerprint_before,
                    errors=errors,
                    functions=list(functions.elements()),
                    calls=raw,
                ),
            )
            print(json.dumps(summary), flush=True)
            if native:
                passed = exact
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
