"""Audit call reference multisets at CFScript query boundaries, not runtime dispatch."""
from collections import Counter
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from cfml_scope import observations
from cfml_queries import samples
from competitive import PINS
from edit_guards import digest
from language_cells import indexed
from review_calls import arguments


def cases():
    for gap in (" ", "\u200a", "\u200b", "\u2060", "\xa0", "\ufeff"):
        for form, syntax, words in [
            ("bare", 'collect(?queryExecute("SELECT fakeSQL(), #price(/* # */ rate())#", [amount()]))',
             ["collect", "price", "rate", "amount"]),
            ("nested", """queryExecute("SELECT #wrap(?QuErYeXeCuTe('select #innerRate(/* # */ arg())#'))#, #tailItem()#")""",
             ["wrap", "innerRate", "arg", "tailItem"]),
            ("member", 'store.?queryExecute("text #item(/* # */ value())#")',
             ["store.queryExecute", "item", "value"]),
            ("static", 'Static::?queryExecute("text #other()#")', ["Static.queryExecute", "other"]),
            ("dynamic", 'wrap(?queryExecute(sqlText()))', ["wrap", "queryExecute", "sqlText"]),
        ]:
            yield form, gap, syntax.replace("?", gap), words
    for prefix in ("$", "é", "A", "_", "\u200c", "\u2061", "🍃"):
        word = prefix + "queryExecute"
        yield "prefix", prefix, word + '("value #piece(/* # */ leaf())#")', [word, "piece", "leaf"]


def fixtures(tree):
    for form, char, statement, words in cases():
        name = f"{form}_{ord(char):04x}.cfc"
        lines = ["component {", " function readEntries() {",
                 f'  hello("é🍃"); {statement}; finish();', " }", "}"]
        (tree / name).write_bytes("\r\n".join(lines).encode())
        yield name, [("readEntries", 2, 1, 4, 2)], [
            ("readEntries", word, 3) for word in ["hello", *words, "finish"]]
    for _, _, _, path, methods, refs in samples(tree):
        yield path, methods, refs


def main(args):
    readers = {"baseline": args.baseline_dir, "bloodgraph": args.bin_dir}
    commands = {k: [p.resolve() / "bloodgraph"] for k, p in readers.items()}
    for label, rev in PINS.items():
        repo = (args.builds / label).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("unexpected CodeGraph revision")
        commands[label] = [args.node, repo / "dist/bin/codegraph.js"]
    args.evidence.mkdir()
    with TemporaryDirectory() as td:
        tmp = Path(td)
        tree = tmp / "src"
        tree.mkdir()
        expected = list(fixtures(tree))
        hashes = {path: digest(tree / path) for path, _, _ in expected}
        print(json.dumps(dict(pins=PINS, workers={k: digest(p / "bloodgraph-worker")
                                                for k, p in readers.items()}, sources=hashes)))
        for label, cmd in commands.items():
            engine = "bloodgraph" if label in readers else label
            with indexed(engine, cmd, tree, tmp / label) as (db, native):
                if {row[0] for row in db.execute("SELECT path FROM files")} != hashes.keys():
                    raise ValueError(f"{label} missing files")
                with (args.evidence / (label + ".jsonl")).open("x") as out:
                    for path, methods, calls in expected:
                        actual, refs = observations(db, native, path)
                        print(json.dumps([path, actual, refs]), file=out)
                        missing = Counter(calls) - Counter(refs)
                        extra = Counter(refs) - Counter(calls)
                        print(json.dumps(dict(engine=label, path=path, methods=actual == methods,
                                              missing=sorted(missing.elements()), extra=sorted(extra.elements()))))


if __name__ == "__main__":
    main(arguments(__doc__, archive=False))
