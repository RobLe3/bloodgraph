"""Turn a local comparison report into planning targets, not a victory claim."""

import argparse
from collections import defaultdict
from html.parser import HTMLParser
import json
import math
from pathlib import Path
from statistics import median, mean

# Reduce remaining errors and elapsed/CPU time by half. Space by 30%.
COST = {"wall": 0.5, "p95": 0.5, "cpu": 0.5, "mem": 0.7, "bytes": 0.7, "disk": 0.7}


class Data(HTMLParser):
    """Read the embedded JSON only. No browser, script execution or network."""

    active = False

    def __init__(self):
        super().__init__()
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            attrs = dict(attrs)
            self.active = (
                attrs.get("type") == "application/json" and attrs.get("id") == "data"
            )
            if self.active:
                self.blocks.append("")

    def handle_data(self, data):
        if self.active:
            self.blocks[-1] += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False


def read_report(path):
    parser = Data()
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    if len(parser.blocks) != 1:
        raise ValueError("expected one embedded comparison dataset")
    return json.loads(parser.blocks[0])


def summary(rows, scored=True):
    failures = sum(row["bad"] > 0 for row in rows)
    out = {"questions": len(rows), "failed": failures}
    for key in COST:
        values = [r.get(key) if not r["bad"] else None for r in rows]
        # Never let a timeout look fast or disappear from the denominator.
        if any(v is None and not r["bad"] for v, r in zip(values, rows)):
            continue
        value = median(math.inf if v is None else v for v in values)
        if math.isfinite(value):
            out[key] = value
    if scored:
        out["exact"] = sum(
            not r["bad"]
            and r.get("truth") is not None
            and r["missed"] == r["extra"] == 0
            for r in rows
        )
        out["recall"] = mean(0 if r["bad"] else r["recall"] for r in rows)
        # Match the report's precision denominator; also expose abstentions.
        precision = [
            r["precision"] for r in rows if r["precision"] is not None and not r["bad"]
        ]
        out["precision_n"] = len(precision)
        if precision:
            out["precision"] = mean(precision)
    return out


def targets(baselines):
    counts = {v["questions"] for v in baselines.values()}
    if len(counts) != 1:
        raise ValueError("unmatched question counts")
    n = counts.pop()
    goal = {"failed": 0}
    for metric, scale in COST.items():
        vals = [v[metric] for v in baselines.values() if metric in v]
        if vals:
            goal[metric] = min(vals) * scale
    for metric in ("recall", "precision", "exact"):
        vals = [v[metric] for v in baselines.values() if metric in v]
        if vals:
            goal[metric] = (
                math.ceil((n + max(vals)) / 2)
                if metric == "exact"
                else (1 + max(vals)) / 2
            )
    return {"reference": baselines, "target": goal}


def build(data):
    cases = data["cases"]
    tools = set(data["tools"])
    if not cases or not tools or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("empty dataset or duplicate question")
    buckets = defaultdict(list)
    for c in cases:
        if set(c["tools"]) != tools:
            raise ValueError("missing comparator")
        for key in [
            "overall",
            "task/" + c["group"],
            "repo/" + c["subject"],
            "cell/" + c["set"] + "/" + c["group"],
        ]:
            buckets[key].append(c)
        if c["group"] == "callers":
            buckets["fan-in/" + c["stratum"]].append(c)
    results = {}
    for key, items in buckets.items():
        results[key] = targets(
            {t: summary([c["tools"][t] for c in items]) for t in sorted(tools)}
        )
    # Do not pool session starts, explicit refreshes or freshness leases with warm reads.
    for section in ("edits", "cold", "big", "lease"):
        pairs = defaultdict(dict)
        for row in data[section]:
            pair = pairs[row["id"]]
            if row["tool"] in pair:
                raise ValueError("duplicate observation")
            pair[row["tool"]] = row
        for key, pair in pairs.items():
            scored = next(iter(pair.values()))["group"] != "index-cold"
            expected = (
                {"cbm", "veins2", "veins2w"}
                if section == "lease"
                else ((tools - {"cbm"}) | {"cbm-steps"} if scored else tools)
            )
            if set(pair) != expected:
                raise ValueError("incomplete comparison: " + key)
            for tool, row in pair.items():
                mode = "lease-skip" if tool == "veins2w" else section
                bucket = mode + "/" + key
                results.setdefault(bucket, {})[tool] = summary([row], scored)
        for key in list(results):
            if key.startswith(section + "/") or (
                section == "lease" and key.startswith("lease-skip/")
            ):
                results[key] = targets(results[key])
    for repo, rows in data["session_start"].items():
        results["startup/" + repo] = targets(
            {t: summary([r], False) for t, r in rows.items()}
        )
    for repo, s in data["subjects"].items():
        space = {"cbm": s["old"]["bytes"]}
        for t in tools - {"cbm"}:
            space[t] = sum(s["foot"][t].values())
        results["disk/" + repo] = targets(
            {t: {"questions": 1, "disk": v} for t, v in space.items()}
        )
    return {
        "status": "historical targets only",
        "versions": data["tools"],
        "revisions": {k: s["commit"] for k, s in data["subjects"].items()},
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = build(read_report(args.html))
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
        return
    print(
        "Planning targets only. Times in ms; exact requires zero missing and zero extra."
    )
    print("Group                 Exact    Recall  Precision   Wall     CPU")
    for key, row in report["results"].items():
        if key != "overall" and not key.startswith(("task/", "repo/")):
            continue
        g = row["target"]
        n = next(iter(row["reference"].values()))["questions"]
        print(
            f"{key:19} {g['exact']:4}/{n:<4} {g['recall']:8.2%} {g['precision']:9.2%} {g['wall']:7.3f} {g['cpu']:7.3f}"
        )


if __name__ == "__main__":
    main()
