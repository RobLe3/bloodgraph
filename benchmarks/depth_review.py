"""Attach reviewed findings to exact language_depth.py --differences rows."""

import argparse
from collections import Counter
import csv
from pathlib import Path
import sys

KEYS = """reference only language extension relation scope absent_ids
source_file source_line source_kind source_id target_file target_line target_kind target_id""".split()
LABELS = (
    "Bloodgraph defect",
    "CodeGraph defect",
    "Legitimate semantic difference",
    "Unsupported construct",
    "Unresolved evidence",
)
UNRESOLVED = LABELS[-1]


def blocks_parity(classification):
    # Reviewing a defect is not the same thing as fixing it.
    return classification not in ("CodeGraph defect", "Legitimate semantic difference")


def key(row):
    peer = row["reference"]
    if peer not in ("release", "development") or row["only"] not in (
        peer,
        "bloodgraph",
    ):
        raise ValueError("unexpected engine pair")
    identity = tuple(row[field] for field in KEYS)
    if not all(identity):
        raise ValueError("incomplete endpoint identity")
    return identity


def check_inventory(rows, matrix):
    # Reject a filtered worklist, even if all the remaining entries are
    # adjudicated. Do not combine missing calls with containment or references.
    actual = Counter()
    for row in rows:
        mode = row["relation"]
        if mode not in ("calls", "contains"):
            mode = "other"
        side = "bg" if row["only"] == "bloodgraph" else "ref"
        actual[row["reference"], row["language"], row["extension"], mode, side] += 1
    expected = Counter()
    routes = set()
    for row in matrix:
        route = (row["reference"], row["language"], row["extension"])
        if route in routes:
            raise ValueError("duplicate language route")
        routes.add(route)
        for mode in ("calls", "contains", "other"):
            for side in ("bg", "ref"):
                expected[(*route, mode, side)] = int(row[f"{mode}_{side}_only"])
    if actual != expected:
        raise ValueError("difference inventory disagrees with depth matrix")


def review(differences, decisions):
    results = {}
    for row in differences:
        identity = key(row)
        if identity in results:
            raise ValueError("duplicate difference")
        results[identity] = dict(row, classification=UNRESOLVED, evidence="")
    if {r["reference"] for r in results.values()} != {"release", "development"}:
        raise ValueError("need a difference inventory for both pins")
    for row in decisions:
        identity = key(row)
        if identity not in results:
            raise ValueError(f"review no longer matches an endpoint: {identity}")
        item = results[identity]
        if item["classification"] != UNRESOLVED:
            raise ValueError("duplicate decision")
        if row["classification"] not in LABELS[:-1] or not row["evidence"].strip():
            raise ValueError("decision needs a category and evidence")
        item.update(classification=row["classification"], evidence=row["evidence"])
    return list(results.values())


def latest_matrix(directory):
    # Compare versions numerically: v99 sorts after v110 as text.
    matrices = [(int(path.stem[7:]), path) for path in directory.glob("depth-v*.csv")
                if path.stem[7:].isdigit() and path.is_file()]
    if not matrices:
        raise ValueError("no recorded language-depth matrix")
    return max(matrices)[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("differences", type=Path)
    parser.add_argument(
        "--reviews", type=Path, default=Path(__file__).with_name("depth-reviews.csv")
    )
    parser.add_argument(
        "--strict", action="store_true", help="reject unresolved evidence, Bloodgraph defects and unsupported constructs"
    )
    parser.add_argument(
        "--matrix", type=Path, default=latest_matrix(Path(__file__).parent)
    )
    args = parser.parse_args()
    with args.differences.open() as data, args.reviews.open() as notes:
        rows = review(csv.DictReader(data), csv.DictReader(notes))
    with args.matrix.open() as matrix:
        check_inventory(rows, csv.DictReader(matrix))
    writer = csv.DictWriter(
        sys.stdout,
        fieldnames=[*KEYS, "classification", "evidence"],
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(rows)
    counts = Counter((r["reference"], r["classification"]) for r in rows)
    for pin in ("release", "development"):
        print(pin, {k: counts[pin, k] for k in LABELS}, file=sys.stderr)
    if args.strict and any(blocks_parity(r["classification"]) for r in rows):
        sys.exit("language depth blocked: unresolved evidence, defects or unsupported constructs")


if __name__ == "__main__":
    main()
