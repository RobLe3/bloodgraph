"""Development controls for CFScript query calls, not query execution."""

import argparse
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from cfml_scope import observations
from language_cells import indexed
from m1 import ROOT, references


def samples(tree):
    for form, args, calls in [
        ("baseline", "#lookup(42)#", ["lookup"]),
        ("quoted", "#outerCall(#lookup('),')#)#", ["outerCall", "lookup"]),
        ("comment", "#outerCall(#lookup(/* # */ 'x')#)#", ["outerCall", "lookup"]),
        ("literal", "#outerCall(#lookup('##ignore()##')#)#", ["outerCall", "lookup"]),
        (
            "nested",
            "#outerCall(#lookup(')')#, #label(3)#)#",
            ["outerCall", "lookup", "label"],
        ),
    ]:
        for quote, other, variant in [("'", '"', "single"), ('"', "'", "double")]:
            operand = args.replace("'", quote)
            for ending, sep in [("lf", "\n"), ("crlf", "\r\n")]:
                path = f"{form}_{variant}_{ending}.cfc"
                expression = f"queryExecute({quote}SELECT é🌿 {operand}{quote})"
                lines = [
                    "component {",
                    "  function loadRows(){",
                    f"    queryExecute({other}SELECT #formatRow({expression})#, #totalCount()#, SQL_ONLY(0){other});",
                    "  }",
                    "  function nextPage(){notifyUser();}",
                    "}",
                ]
                (tree / path).write_bytes(sep.join(lines).encode())
                methods = [
                    ("loadRows", 2, 2, 4, len(lines[3])),
                    ("nextPage", 5, 2, 5, len(lines[4])),
                ]
                refs = [
                    ("loadRows", name, 3)
                    for name in ("formatRow", *calls, "totalCount")
                ]
                refs.append(("nextPage", "notifyUser", 5))
                yield form, variant, ending, path, methods, sorted(refs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        source = base / "source"
        source.mkdir()
        fixtures = list(samples(source))
        out = csv.writer(sys.stdout, lineterminator="\n")
        out.writerow(["engine", "form", "quote", "ending", "methods", "calls", "exact"])
        for engine, cmd in references(args).items():
            with indexed(engine, cmd, source, base / engine) as (db, native):
                for form, quote, ending, path, methods, calls in fixtures:
                    m, c = observations(db, native, path)
                    out.writerow(
                        [
                            engine,
                            form,
                            quote,
                            ending,
                            int(m == methods),
                            int(c == calls),
                            int(m == methods and c == calls),
                        ]
                    )


if __name__ == "__main__":
    main()
