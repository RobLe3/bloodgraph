"""One authored link and a decoy per CodeGraph README language. No project execution."""

import argparse
import csv
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from language_cells import indexed
from language_depth import routes
from m1 import references
from pilot import ROOT, PIN

# $name and $value are replaced only in the probe templates below.
C = "int $name() { return $value; }"
JS = "function $name() { return $value; }"
TS = "function $name(): number { return $value; }"
LUA = "local function $name() return $value end"
TEMPLATES = {
    "ts": TS,
    "js": JS,
    "ets": TS,
    "py": "def $name():\n    return $value",
    "go": "func $name() int { return $value }",
    "rs": "fn $name() -> i32 { $value }",
    "java": C,
    "cs": C,
    "razor": C,
    "php": JS,
    "rb": "def $name\n  $value\nend",
    "c": C,
    "cpp": C,
    "m": C,
    "metal": C,
    "cu": "__device__ " + C,
    "swift": "func $name() -> Int { return $value }",
    "kt": "fun $name(): Int = $value",
    "scala": "def $name(): Int = $value",
    "dart": C,
    "svelte": JS,
    "vue": JS,
    "astro": JS,
    "pas": "function $name: Integer;\nbegin\n  $name := $value;\nend;",
    "lua": LUA,
    "r": "$name <- function() { $value }",
    "luau": LUA,
    "cfc": JS,
    "vb": "Function $name() As Integer\nReturn $value\nEnd Function",
    "erl": "$name() -> $value.",
    "sol": "function $name() internal pure returns (uint256) { return $value; }",
    "nix": "$name = x: $value;",
}
WRAP = {
    "go": ("package example", ""),
    "java": ("class ProbeJava {", "}"),
    "cs": ("class ProbeCs {", "}"),
    "razor": ("@code {", "}"),
    "php": ("<?php", ""),
    "scala": ("object ProbeScala {", "}"),
    "svelte": ("<script>", "</script>"),
    "vue": ("<script>", "</script>\n<template><div/></template>"),
    "astro": ("---", "---\n<p/>"),
    "cfc": ("component {", "}"),
    "pas": ("program Example;", "begin end."),
    "vb": ("Module ProbeVb", "End Module"),
    "erl": ("-module(probe).", ""),
    "sol": ("contract ProbeSol {", "}"),
    "nix": ("let", "in entrynix 1"),
}


def examples():
    for ext, template in TEMPLATES.items():
        leaf, entry, unused = [k + ext for k in ("leaf", "entry", "unused")]
        opening, closing = WRAP.get(ext, ("", ""))
        value = leaf + (" 0" if ext == "nix" else "()")
        parts = [
            template.replace("$name", n).replace("$value", v)
            for n, v in [(leaf, "7"), (entry, value), (unused, "9")]
        ]
        yield (
            ext,
            {"probe." + ext: "\n".join([opening, *parts, closing, ""])},
            entry,
            leaf,
            "calls",
        )
    yield (
        "cbl",
        {
            "probe.cbl": """       IDENTIFICATION DIVISION.
       PROGRAM-ID. EXAMPLE.
       PROCEDURE DIVISION.
       ENTRYCBL.
           PERFORM LEAFCBL
           STOP RUN.
       LEAFCBL.
           DISPLAY 'OK'.
       UNUSEDCBL.
           DISPLAY 'NO'.
"""
        },
        "ENTRYCBL",
        "LEAFCBL",
        "calls",
    )
    yield (
        "tf",
        {
            "probe.tf": """variable "leaftf" { default = 7 }
variable "unusedtf" { default = 9 }
output "entrytf" { value = var.leaftf }
"""
        },
        "entrytf",
        "leaftf",
        "references",
    )
    yield (
        "liquid",
        {
            "sections/example.liquid": "{% render 'leafliquid' %}\n",
            "snippets/leafliquid.liquid": "Hello\n",
            "snippets/unusedliquid.liquid": "Unused\n",
        },
        "sections/example.liquid",
        "snippets/leafliquid.liquid",
        "references",
    )


def evaluate(db, bg, case, verbose=False):
    ext, sources, caller, target, relation = case
    nodes = {
        i: (file, name, kind)
        for i, file, name, kind in db.execute(
            "SELECT id,path,name,kind FROM symbols"
            if bg
            else "SELECT id,file_path,name,kind FROM nodes"
        )
    }

    def named(key):
        return [
            i
            for i, (p, n, k) in nodes.items()
            if p in sources
            and (
                p == key and k == "file"
                if ext == "liquid"
                else n == key and k != "file"
            )
        ]

    a, b = named(caller), named(target)
    actual = set()
    for x, y, k in db.execute(
        "SELECT src,dst,kind FROM edges"
        if bg
        else "SELECT source,target,kind FROM edges"
    ):
        if x not in nodes or y not in nodes:
            raise ValueError("orphaned edge")
        if k == "callback_calls":
            k = "calls"
        if k == relation and (x in a or y in a or x in b or y in b):
            actual.add((x, y))
    unique = len(a) == len(b) == 1
    wanted = {(a[0], b[0])} if unique else set()
    # The outer Nix expression applies entry to 1. Count that link too.
    if ext == "nix":
        files = [i for i, (p, _, k) in nodes.items() if p in sources and k == "file"]
        unique = unique and len(files) == 1
        if unique:
            wanted.add((files[0], a[0]))
    if verbose and not (unique and wanted == actual):
        print(
            ext,
            [v for v in nodes.values() if v[0] in sources],
            [(nodes[x], nodes[y]) for x, y in actual],
            file=sys.stderr,
        )
    return dict(
        relation=relation,
        located=int(unique),
        expected=2 if ext == "nix" else 1,
        hit=len(actual & wanted),
        extra=len(actual - wanted),
        exact=int(unique and actual == wanted),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--diagnose", action="store_true")
    args = parser.parse_args()
    repo = Path(os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")).resolve()
    table = routes(
        sp.check_output(["git", "-C", repo, "show", PIN + ":README.md"], text=True)
    )
    cases = list(examples())
    labels = [
        next(name for name, exts in table.items() if "." + case[0] in exts)
        for case in cases
    ]
    if set(labels) != set(table) or len(labels) != len(table):
        raise ValueError("need exactly one probe per README language")
    rows = []
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "source"
        for _, sources, *_ in cases:
            for path, text in sources.items():
                dest = tree / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("x") as f:
                    f.write(text)
        for label, cmd in references(args).items():
            with indexed(label, cmd, tree, base / label) as (db, bg):
                for name, case in zip(labels, cases, strict=True):
                    rows.append(
                        dict(
                            language=name,
                            engine=label,
                            **evaluate(db, bg, case, args.diagnose),
                        )
                    )
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
