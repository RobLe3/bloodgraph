"""Score a complete pinned sdk-paths.cjs diagnostic, not release qualification."""

import csv
import json
import math
import sys
from pathlib import Path

from competitive import ENGINES, PINS, classify

CASES = {"one": 2, "chain": 4, "fan": 4, "cycle": 0, "near": 2}
SEARCH = {"exact": ["entry"], "alternate": ["entry", "finish"], "absent": ["missing"],
          "prefix": ["left"], "rotate": ["left", "right"]}
ORDERS = [(0, 1, 2), (2, 1, 0), (1, 2, 0), (0, 2, 1), (2, 0, 1), (1, 0, 2)]


def score(events):
    header, *body, end = events
    if end != {"verified": True} or header["profile"] or header.get("sparse"):
        raise ValueError("need a verified complete timing run")
    ids = header.get("idsOnly", False)
    search = header.get("searchOnly", False)
    if ids and search:
        raise ValueError("conflicting workloads")
    count = 110 if ids or search else 20
    if (header["count"], header["rounds"], header["width"]) != (count, 12, 24):
        raise ValueError("unexpected workload")
    if (
        header["input"]
        != "046557e4bad5188ac26ecf7dd3151ac894928b1335b713f9b1f4309f67ab940e"
    ):
        raise ValueError("fixture changed")
    if [b.get("pin") for b in header["builds"]] != [None, *PINS.values()]:
        raise ValueError("wrong engine order or reference pin")
    rows = iter(body)
    result = []
    cases = {"hot": 1, "sweep": 55, "batch": 55} if ids else CASES
    if search:
        cases = {label: len(queries) for label, queries in SEARCH.items()}
    for case, length in cases.items():
        routes = []
        for slot in range(3):
            r = next(rows, {})
            if r.get("workload") != case or r["slot"] != slot:
                raise ValueError("missing route")
            if search and r.get("queries") != SEARCH[case]:
                raise ValueError("unexpected search queries")
            routes.append(r["sites" if ids or search else "route"])
        if ids or search:
            names = ["entry", *(f"{layer}{i}" for layer in ("left", "right") for i in range(24)),
                     "finish", "isolated", "a", "b", "c", "d"]
            if search:
                expected = [[[n, "function", "routes.ts", i + 1] for i, n in enumerate(names)
                             if n.startswith(query)] for query in SEARCH[case]]
                if routes[0] != expected:
                    raise ValueError("wrong ranked search page")
            elif routes[0] != [[n, "function", "routes.ts", i + 1] for i, n in enumerate(names[:length])]:
                raise ValueError("ID sweep omitted or substituted a site")
        if any(route != routes[0] for route in routes) or (
            len(routes[0]) != length if length else routes[0] is not None
        ):
            raise ValueError("different route identities or reachability")
        times = [[], [], []]
        cpu = [0, 0, 0]
        for trial, order in enumerate(ORDERS * 2):
            for slot in order:
                row = next(rows, {})
                if row.get("label") != case or (row["round"], row["slot"]) != (
                    trial,
                    slot,
                ):
                    raise ValueError("missing or reordered batch")
                samples = row["times_ns"]
                if len(samples) != count or not all(
                    type(t) is int and t > 0 for t in [*samples, row["cpu_us"]]
                ):
                    raise ValueError("invalid measurement")
                times[slot].extend(samples)
                cpu[slot] += row["cpu_us"]
        metrics = {
            f"p{p}": [
                sorted(ts)[math.ceil(len(ts) * p / 100) - 1] / 1000 for ts in times
            ]
            for p in (50, 95, 99)
        }
        metrics["cpu_mean"] = [c / len(ts) for c, ts in zip(cpu, times)]
        for metric, values in metrics.items():
            color, ref, target, _ = classify(values, 0.5)
            result.append(
                dict(
                    case=case,
                    readers=1,
                    samples=count * 12,
                    metric_us=metric,
                    **dict(zip(ENGINES, (round(v, 4) for v in values))),
                    best=ref,
                    target=round(target, 4),
                    diagnostic=color,
                )
            )
    if next(rows, None) is not None:
        raise ValueError("unexpected extra batches")
    return result


if __name__ == "__main__":
    with Path(sys.argv[1]).open() as f:
        rows = score(list(map(json.loads, f)))
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
