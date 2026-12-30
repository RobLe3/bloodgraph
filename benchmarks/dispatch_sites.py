"""Directed dispatch probes. Keep file, call site and declaration line distinct."""

import argparse
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from language_cells import indexed
from m1 import ROOT, references

# Each source line has exactly one expected project call, except the
# shadowed Dart parameter: its value is unknown, not the top-level function.
# An ArkUI build executes framework calls too: select only ChildCounter.
SITES = [
    ("rb", "direct", 24, 23),
    ("rb", "include", 12, 5),
    ("rb", "prepend", 17, 2),
    ("rb", "parent", 20, 8),
    ("rs", "inherent", 3, 2),
    ("rs", "box", 4, 2),
    ("rs", "qualified_trait", 8, 6),
    ("dart", "direct", 2, 1),
    ("dart", "callback", 3, None),
    ("dart", "member", 6, 5),
    ("pas", "explicit", 8, 2),
    ("pas", "implicit", 12, 2),
    ("py", "instance", 5, 2),
    ("go", "receiver", 7, 5),
    ("swift", "instance", 3, 2),
    ("java", "int", 4, 2),
    ("java", "string", 5, 3),
    ("ets", "component", 7, 1),
]


def score(db, native, diagnose=False):
    nodes = {
        i: (p, n, line, kind)
        for i, p, n, line, kind in db.execute(
            "SELECT id,path,name,start,kind FROM symbols"
            if native
            else "SELECT id,file_path,name,start_line,kind FROM nodes"
        )
    }
    edges = list(
        db.execute(
            "SELECT src,dst,line,kind FROM edges"
            if native
            else "SELECT source,target,line,kind FROM edges"
        )
    )
    for ext, case, line, wanted in SITES:
        path = "case." + ext
        if not db.execute("SELECT 1 FROM files WHERE path=?", [path]).fetchone():
            raise ValueError(f"unindexed file: {path}")
        hits = set()
        # A component child is an instantiation, not a call to a function.
        relations = ("instantiates",) if ext == "ets" else ("calls", "callback_calls")
        for src, dst, site, kind in edges:
            if nodes[src][0] != path or site != line or kind not in relations:
                continue
            if ext == "ets" and nodes[dst][1] != "ChildCounter":
                continue
            hits.add(dst)
        candidates = {
            i
            for i, (p, n, start, k) in nodes.items()
            if p == path and start == wanted and k != "file"
        }
        if diagnose:
            print(
                ext,
                case,
                "expected",
                [nodes[i] for i in candidates],
                "observed",
                [nodes[i] for i in hits],
                file=sys.stderr,
            )
        exact = hits == candidates and (len(candidates) == 1 if wanted else not hits)
        yield dict(
            language=ext,
            probe=case,
            relation=relations[0],
            expected=int(wanted is not None),
            found=len(hits & candidates),
            extra=len(hits - candidates),
            exact=int(exact),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--diagnose", action="store_true")
    args = parser.parse_args()
    rows = []
    with TemporaryDirectory() as tmp:
        for label, cmd in references(args).items():
            with indexed(
                label, cmd, ROOT / "benchmarks/dispatch", Path(tmp) / label
            ) as (db, bg):
                rows.extend(
                    dict(engine=label, **row) for row in score(db, bg, args.diagnose)
                )
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
