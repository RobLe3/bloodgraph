"""Audit UTF-16 spans, direct edges and source in small embedded documents."""

import argparse
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from language_cells import indexed
from m1 import ROOT, references

# Each fragment contains two distinct definitions and a single directed call.
# No runtime, browser, templates or reference extractors produce the answer key.
WRAPS = {
    "vue": ("vue", '<script lang="ts">', "</script><template><div/></template>"),
    "setup": (
        "vue",
        '<script setup lang="ts">',
        "</script><template><div/></template>",
    ),
    "svelte": ("svelte", "<script>", "</script>\n<section/>"),
    "astro": ("astro", "---\n", "\n---\n<section/>"),
    "client": ("astro", "<section/>\n<script>", "</script>"),
    "cfml": ("cfm", "<cfscript>", "</cfscript>"),
    "component": ("cfc", "component {", "}"),
    "razor": ("razor", "@code {", "}"),
    "view": ("cshtml", "@functions {", "}"),
}


def sample(key, style):
    suffix, opening, closing = WRAPS[key]
    newline = "\r\n" if "crlf" in style else "\n"
    gap = "" if "inline" in style else "\n  "
    prefix = "/* 💡ä */ "
    tag = key + style.replace("_", "")
    target = "leaf" + tag
    source = "entry" + tag
    decl = "int " if suffix in ("razor", "cshtml") else "function "
    a = decl + target + "() { return 7; }"
    b = decl + source + "() { return " + target + "(); }"
    text = (
        opening + gap + prefix + a + gap + " " + prefix + b + gap + closing + "\n"
    ).replace("\n", newline)
    return (tag + "." + suffix, text, {target: a, source: b}, (source, target))


def check(db, native, case):
    path, text, expected, edge = case
    table, start, end, col, field, src, dst = (
        ("symbols", "start", "end", "col", "path", "src", "dst")
        if native
        else (
            "nodes",
            "start_line",
            "end_line",
            "start_column",
            "file_path",
            "source",
            "target",
        )
    )
    right_col = "end_col" if native else "end_column"
    rows = db.execute(
        f"SELECT id,name,{start},{col},{end},{right_col} FROM {table} WHERE {field}=? AND name IN (?,?)",
        [path, *expected],
    ).fetchall()
    ids = {row[0] for row in rows}
    pairs = db.execute(
        f"""SELECT a.id,b.id,a.name,b.name FROM edges e JOIN {table} a ON a.id=e.{src}
        JOIN {table} b ON b.id=e.{dst} WHERE e.kind IN ('calls','callback_calls') AND (a.{field}=? OR b.{field}=?)""",
        [path, path],
    )
    hits = extra = 0
    for i, j, x, y in pairs:
        if i not in ids and j not in ids:
            continue
        if not hits and i in ids and j in ids and (x, y) == edge:
            hits += 1
        else:
            extra += 1
    found = span = 0
    for name, needle in expected.items():
        matches = [row for row in rows if row[1] == name]
        if len(matches) != 1:
            continue
        found += 1
        _, _, line, left, last, right = matches[0]
        before = text[: text.index(needle)]
        first = before.count("\n") + 1
        col0 = len(before.split("\n")[-1].encode("utf-16-le")) // 2
        if (line, left, last, right) == (
            first,
            col0,
            first,
            col0 + len(needle.encode("utf-16-le")) // 2,
        ):
            span += 1
    return dict(
        found=found,
        spans=span,
        edge=hits,
        extra=extra,
        exact=int(found == span == 2 and hits == 1 and not extra),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "tree"
        tree.mkdir()
        cases = {}
        for key in WRAPS:
            for style in ("block", "block_crlf", "inline", "inline_crlf"):
                item = sample(key, style)
                cases[key, style] = item
                (tree / item[0]).write_bytes(item[1].encode())
        results = []
        for label, cmd in references(args).items():
            with indexed(label, cmd, tree, base / label) as (db, native):
                for (key, style), case in cases.items():
                    results.append(
                        dict(
                            engine=label,
                            route=key,
                            style=style,
                            **check(db, native, case),
                        )
                    )
        writer = csv.DictWriter(
            sys.stdout, fieldnames=list(results[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
