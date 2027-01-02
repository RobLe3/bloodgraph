"""Find unresolved roots of simple Dart member uses. No automatic verdicts."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
import re
import sys


def unbound_root(text, member, errors):
    # This audit covers only simple receiver.member or receiver.make().member.
    # An unmarked homonym or a partial chain makes a line-level match unsafe.
    ident = r"[A-Za-z_$][\w$]*"
    if any(token in text for token in ("//", "/*", '"', "'", "$")):
        return None
    if len(re.findall(r"(?<![\w$])" + re.escape(member) + r"(?![\w$])", text)) != 1:
        return None
    match = re.search(r"(?<![\w$.])(" + ident + r")\.(?:" + ident + r"\(\)\.)?"
                      + re.escape(member) + r"(?![\w$])", text)
    if not match:
        return None
    name = match[1]
    col = 1 + len(text[:match.start(1)].encode("utf-16-le")) // 2
    if (col, len(name), "UNDEFINED_IDENTIFIER") in errors and name.isascii():
        return name, col
    return None


def audit(root, log, uses, differences):
    files = {f.name: f.read_text().splitlines() for f in root.glob("*.dart")}
    if len(files) != 21:
        raise ValueError("expected the pinned 21 Dart files")
    errors = defaultdict(set)
    broken = set()
    for line in log:
        if not line.startswith("ERROR|"):
            continue
        _, category, code, file, n, col, width, _ = line.split("|", 7)
        path = Path(file)
        if path.parent.resolve() != root or path.name not in files:
            raise ValueError(f"unmatched source: {file}")
        if category == "SYNTACTIC_ERROR":
            broken.add(path.name)
        errors[path.name, int(n)].add((int(col), int(width), code))
    sites = defaultdict(list)
    for site in uses:
        if site["relation"] == "calls":
            sites[site["engine"], site["source_id"], site["target_id"]].append(site)
    for row in differences:
        if (row["language"], row["scope"], row["relation"]) != ("Dart", "language", "calls"):
            continue
        src, dst = (Path(row[side + "_file"]).name for side in ("source", "target"))
        if src in broken or dst in broken:
            continue
        key = row["only"], row["source_id"], row["target_id"]
        # A single rejected site cannot establish a multi-site pair is wrong.
        if len(sites[key]) != 1:
            continue
        site = sites[key][0]
        if site["path"] != row["source_file"] or site["occurrences"] != "1":
            continue
        n = int(site["line"])
        if not 1 <= n <= len(files[src]):
            continue
        root_token = unbound_root(files[src][n - 1], site["name"], errors[src, n])
        if root_token:
            yield dict(reference=row["reference"], engine=row["only"], source=src,
                       line=n, receiver=root_token[0], column=root_token[1], member=site["name"],
                       destination=dst, declaration=row["target_line"],
                       source_id=row["source_id"], target_id=row["target_id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "log", "uses", "differences"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    with args.log.open() as log, args.uses.open() as uses, args.differences.open() as diff:
        rows = list(audit(args.root.resolve(), log, csv.DictReader(uses), csv.DictReader(diff)))
    if not rows:
        raise SystemExit("no unbound qualifiers found")
    out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
