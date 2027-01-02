"""Rescore opposite starting orders without merging batches and individual queries."""

import argparse
import csv
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

from score import paired, percentile

CASES = ("byID", "callers", "byFile", "warm", "empty", "top1", "top4", "top8", "top20", "top64")


def cases(header):
    if header.get("rotate"):
        if any(header.get(k) for k in ("batches", "latency", "churn")):
            raise ValueError("conflicting rotation mode")
        return ("rotate8", "rotate20", "rotate64")
    if header.get("churn"):
        return ("disjoint", "same", "rotating", "partial")
    return ("same", "rotating", "absent") if header.get("batches") else CASES


def read(path):
    with path.open() as stream:
        header, *rows, footer = map(json.loads, stream)
    if footer.get("verified") is not True:
        raise ValueError("unverified reader comparison")
    left, right = header["builds"]
    for build in (left, right):
        if not all(re.fullmatch("[0-9a-f]{64}", build[k]) for k in ("launcher", "worker", "sdk")):
            raise ValueError("missing build identity")
    if any(left[k] != right[k] for k in ("launcher", "worker")) or left["sdk"] == right["sdk"]:
        raise ValueError("expected identical binaries and distinct adapters")
    count, rounds = header["count"], header["rounds"]
    if (count, rounds) != (128, 14) or not header.get("node"):
        raise ValueError("unexpected page sample")
    if [(r["trial"], r["name"]) for r in rows] != [(i, n) for i in range(rounds) for n in cases(header)]:
        raise ValueError("incomplete or reordered trials")
    return header, rows


def compare(first, second):
    meta, forward = read(first)
    other, reverse = read(second)
    if other != dict(meta, builds=meta["builds"][::-1]):
        raise ValueError("expected matching inputs with reversed adapters")
    for start, rows in (("baseline", forward), ("candidate", reverse)):
        for name in cases(meta):
            block = [r for r in rows if r["name"] == name]
            if meta.get("latency", False):
                samples = [r["samples_ns"] for r in block]
                if not all(len(pair) == 2 and all(
                    len(side) == meta["count"] and all(type(t) is int and t > 0 for t in side)
                    for side in pair
                ) for pair in samples):
                    raise ValueError("incomplete or invalid individual timings")
                series = [[t / 1000 for pair in samples for t in pair[i]] for i in range(2)]
            else:
                series = [[r[key] for r in block] for key in ("baseline_us", "candidate_us")]
                if not all(math.isfinite(t) and t > 0 for side in series for t in side):
                    raise ValueError("invalid batch timings")
            a, b = series if start == "baseline" else series[::-1]
            if meta.get("latency", False):
                for p in (50, 95, 99):
                    yield [start, name, f"p{p}", len(a), percentile(a, p), percentile(b, p), "", ""]
            else:
                yield [start, name, "median_batch_mean", len(a), round(median(a), 4),
                       round(median(b), 4), *(round(t, 4) for t in paired(a, b))]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_first", type=Path)
    parser.add_argument("candidate_first", type=Path)
    args = parser.parse_args()
    rows = list(compare(args.baseline_first, args.candidate_first))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["first", "operation", "measure", "samples", "baseline_us", "candidate_us",
                     "ratio_low", "ratio_high"])
    writer.writerows(rows)
