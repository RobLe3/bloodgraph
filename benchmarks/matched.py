"""Audit two opposite-order compatibility replays without exporting question data."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

from freeze import QUOTAS
from load_score import analyze
from m1 import ROOT
import refresh
from score import ENGINES, read


def check_pair(forward, reverse):
    setup = forward[0]
    if (
        setup.get("profile") != "compat"
        or setup.get("reverse") is not False
        or setup.get("engines") != list(ENGINES)
        or reverse[0] != dict(setup, reverse=True)
        or set(setup.get("binaries", {})) != {"bloodgraph", "bloodgraph-worker"}
        or set(setup.get("reference_files", {})) != set(ENGINES[1:])
    ):
        raise ValueError("need matching compatibility builds in opposite orders")
    expected = []
    projects = refresh.COUNTS if setup.get("manifest") == refresh.MANIFEST else QUOTAS
    for i, project in enumerate(projects):
        order = ENGINES[i:] + ENGINES[:i]
        expected.append([(project, engine) for engine in order])
    for backwards, rows in enumerate((forward, reverse)):
        observed = []
        for r in rows[1:]:
            if r["event"] == "answer":
                key = (r["project"], r["engine"])
                if not observed or key != observed[-1]:
                    observed.append(key)
        stride = -1 if backwards else 1
        if observed != [key for group in expected for key in group[::stride]]:
            raise ValueError("observed engine order differs from setup")


def outcome(row):
    # A labeled source section must be checked at its declared location.
    if row["task"] == "node":
        return row["located_source"]
    return row["exact"]


def comparison(candidate, reference):
    if not candidate or candidate.keys() != reference.keys():
        raise ValueError("mismatched questions")
    wins = losses = unstable = 0
    for name in candidate:
        bg, ref = candidate[name], reference[name]
        wins += all(bg) and not all(ref)
        losses += all(ref) and not all(bg)
        unstable += len(set(bg)) > 1 or len(set(ref)) > 1
    return dict(gained=wins, lost=losses, varying=unstable)


def report(rows, corpus, *, partition="development"):
    scored = analyze(rows, corpus, partition=partition)
    groups = defaultdict(lambda: defaultdict(list))
    for row in rows[1:]:
        if row["event"] != "answer":
            continue
        key = tuple(row[k] for k in ("project", "clients", "task", "suffix", "vendor"))
        groups[key, row["engine"]][row["name"]].append(outcome(row))

    for row in scored["cells"]:
        key = tuple(row[k] for k in ("project", "clients", "task", "suffix", "vendor"))
        a = groups[key, "bloodgraph"]
        b = groups[key, row["engine"]]
        change = (
            comparison(a, b)
            if row["engine"] != "bloodgraph"
            else dict(gained=None, lost=None, varying=None)
        )
        bounds = {}
        for metric in ("p50", "p95"):
            interval = row["ratio_ci"].get(metric) or (None, None)
            bounds[metric + "_low"], bounds[metric + "_high"] = interval
        yield dict(
            revision=rows[0]["revision"][:12],
            order="reverse" if rows[0]["reverse"] else "forward",
            **{k: v for k, v in row.items() if k != "ratio_ci"},
            **change,
            **bounds,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forward", type=Path)
    parser.add_argument("reverse", type=Path)
    parser.add_argument("--round2", action="store_true")
    args = parser.parse_args()
    base = refresh.SPLIT if args.round2 else ROOT / ".build/semantic"
    corpus = (base / "development.json").read_bytes()
    if (
        sha256(corpus).hexdigest()
        != json.loads((base / "commitments.json").read_text())["development"]
    ):
        raise ValueError("modified development corpus")
    pair = read(args.forward), read(args.reverse)
    check_pair(*pair)
    records = [result for run in pair for result in report(run, corpus)]
    writer = csv.DictWriter(
        sys.stdout, fieldnames=list(records[0]), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(records)


if __name__ == "__main__":
    main()
