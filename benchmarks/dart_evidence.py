"""Correlate Dart analyzer spans with cross-file graph sites. Never label the ledger."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import re
import sys

UNBOUND = {"UNDEFINED_CLASS", "UNDEFINED_FUNCTION", "UNDEFINED_IDENTIFIER",
           "UNDEFINED_METHOD", "NON_TYPE_AS_TYPE_ARGUMENT", "CREATION_WITH_NON_TYPE"}


def highlighted(line, name, errors):
    # A graph line has no column. Reject even one unmarked homonym on that line.
    matches = list(re.finditer(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])", line))
    spans = []
    for m in matches:
        col = len(line[:m.start()].encode("utf-16-le")) // 2 + 1
        length = len(name.encode("utf-16-le")) // 2
        codes = sorted(errors.get((col, length), set()) & UNBOUND)
        if not codes:
            return []
        spans.append(f"{col}:{'+'.join(codes)}")
    return spans


def audit(root, log, uses, differences):
    errors = defaultdict(lambda: defaultdict(set))
    sources = {p.name: p.read_text().splitlines() for p in root.glob("*.dart")}
    if len(sources) != 21:
        raise ValueError("expected the 21 pinned Dart fixtures")
    for line in log:
        if not line.startswith("ERROR|"):
            continue
        _, _, code, file, n, col, width, _ = line.split("|", 7)
        path = Path(file)
        if path.parent.resolve() != root or path.name not in sources:
            raise ValueError(f"unmatched source: {file}")
        errors[path.name, int(n)][int(col), int(width)].add(code)
    sites = defaultdict(list)
    for site in uses:
        sites[site["engine"], site["source_id"], site["target_id"], site["relation"]].append(site)
    for row in differences:
        if row["language"] != "Dart" or row["scope"] != "language" or row["relation"] not in (
            "calls", "references", "instantiates"
        ):
            continue
        key = row["only"], row["source_id"], row["target_id"], row["relation"]
        if not sites[key]:
            raise ValueError(f"missing sites: {key}")
        details = []
        for site in sites[key]:
            file, n = Path(site["path"]).name, int(site["line"])
            if row["source_file"] != site["path"] or n < 1:
                raise ValueError(f"inconsistent source: {site}")
            spans = highlighted(sources[file][n-1], site["name"], errors[file, n])
            if len(spans) < int(site["occurrences"]):
                break
            details.append(f"{n}@" + ",".join(spans))
        else:
            yield dict(reference=row["reference"], engine=row["only"], source=file,
                       owner=row["source_line"], relation=row["relation"],
                       destination=Path(row["target_file"]).name, declaration=row["target_line"],
                       name=site["name"], diagnostics=";".join(details),
                       source_id=row["source_id"], target_id=row["target_id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "log", "uses", "differences"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    with args.log.open() as log, args.uses.open() as uses, args.differences.open() as diff:
        rows = list(audit(args.root.resolve(), log, csv.DictReader(uses), csv.DictReader(diff)))
    if not rows:
        raise SystemExit("no complete span matches")
    out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
