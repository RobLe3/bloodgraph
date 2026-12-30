"""Private second-pool diagnostics: separate paired gates and historical planning lines."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from hashlib import sha256
from pathlib import Path
import sys

from historical import MAP, quality, threshold
from matched import check_pair, report
from refresh import SPLIT
from round2 import EXPECTED
from score import ENGINES, read
from targets import read_report, build


def located(row):
    if row["task"] != "node":
        return row
    passed = row["located_source"]
    return dict(
        row, exact=passed, hits=int(passed), extra=[], missed=[] if passed else [True]
    )


def compare(observed, old):
    ours = observed["bloodgraph"]
    references = {e: observed[e] for e in ENGINES[1:]}
    n = ours["questions"]
    if {r["questions"] for r in references.values()} != {n}:
        raise ValueError("unmatched workload")
    record = dict(
        questions=n,
        exact=ours["exact"],
        paired_exact_target=threshold(references, n),
        historical_exact_line=threshold(old, n) if old else None,
        failed=ours["failed"],
        unstable=ours["unstable"],
        reference_failures=sum(r["failed"] for r in references.values()),
        reference_unstable=sum(r["unstable"] for r in references.values()),
    )
    for metric in ("recall", "precision"):
        record[metric] = ours.get(metric)
        for key, sample in (("paired", references), ("historical", old)):
            values = [r[metric] for r in sample.values() if r.get(metric) is not None]
            record[key + "_" + metric] = (1 + max(values)) / 2 if values else None
    record["precision_n"] = ours["precision_n"]
    record["reference_abstentions"] = sum(
        n - r["precision_n"] for r in references.values()
    )
    return record


def audit(rows, raw, targets):
    def group(x):
        return tuple(
            x[key] for key in ("project", "suffix", "vendor", "task", "clients")
        )

    metrics = defaultdict(dict)
    for cell in report(rows, raw):
        metrics[group(cell)][cell["engine"]] = cell
    replies = defaultdict(list)
    for row in rows[1:]:
        if row["event"] == "answer":
            replies[group(row), row["engine"]].append(located(row))
    for key, by_engine in sorted(metrics.items()):
        project, suffix, vendor, task, clients = key
        scores = {engine: quality(replies[key, engine]) for engine in ENGINES}
        # Never compare a vendor slice or embedded markup directly with an
        # undifferentiated TypeScript cohort. No historical timing ratios.
        old = {}
        if suffix == ".ts" and not vendor:
            old = targets["cell/typescript/" + MAP[task]]["reference"]
        cell = dict(
            revision=rows[0]["revision"][:12],
            order=by_engine["bloodgraph"]["order"],
            project=project,
            language=suffix,
            vendor=vendor,
            task=task,
            clients=clients,
            **compare(scores, old),
        )
        if task not in ("callers", "callees"):
            for name in (
                "recall",
                "precision",
                "paired_recall",
                "paired_precision",
                "historical_recall",
                "historical_precision",
                "precision_n",
                "reference_abstentions",
            ):
                cell[name] = None
        for metric in ("p50_high", "p95_high"):
            vals = [by_engine[engine][metric] for engine in ENGINES[1:]]
            cell["worst_paired_" + metric] = max(vals) if None not in vals else None
        cell["lost_max"] = max(by_engine[e]["lost"] for e in ENGINES[1:])
        yield cell


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("forward", type=Path)
    parser.add_argument("reverse", type=Path)
    args = parser.parse_args()
    raw = (SPLIT / "development.json").read_bytes()
    if sha256(raw).hexdigest() != EXPECTED["development"]:
        raise ValueError("not the committed development set")
    data = read_report(args.html)
    if set(data["tools"]) != {"cbm", "veins", "veins2"}:
        raise ValueError("unexpected historical cohort")
    targets = build(data)["results"]
    pair = [read(args.forward), read(args.reverse)]
    check_pair(*pair)
    records = [result for rows in pair for result in audit(rows, raw, targets)]
    writer = csv.DictWriter(
        sys.stdout, fieldnames=list(records[0]), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(records)


if __name__ == "__main__":
    main()
