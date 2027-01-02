"""Rescore the local, warm SDK-only diagnostic. Not a qualification runner."""

import argparse
import csv
import json
import math
from pathlib import Path
import sys

from competitive import ENGINES, PINS


def require(ok, message):
    if not ok:
        raise ValueError(message)


def score(events):
    header, *body, end = events
    require(end == {"verified": True}, "missing final artifact check")
    builds = header["meta"]["builds"]
    for engine, pin in PINS.items():
        require(builds[engine]["revision"] == pin, "wrong reference revision")
    graphs = {}
    groups = []
    warm = []
    completed = []
    for row in body:
        if "graph" in row:
            key = row["case"], row["engine"]
            require(key not in graphs and row["graph"]["exact"] is True, "bad fixture")
            require(row["info"]["files"] == 1000, "wrong source count")
            require(len(row["queries"]) == 8, "wrong query count")
            graphs[key] = row["info"], row["queries"]
        elif row.get("complete") is True:
            completed.append(row["case"])
        elif row["event"] == "samples":
            groups.append(row)
        elif row["event"] == "probe" and row["stage"] == "warm":
            warm.append((row["case"], row["clients"], row["pair"], row["engine"]))
            require(len(row["warm"]) == row["clients"] and all(
                r["ok"] is True for r in row["warm"]
            ), "reader warm-up failed")
    require(completed == ["ts~ts", "ts~rs"] and len(graphs) == 6, "incomplete cases")
    require(warm == [(r["case"], r["clients"], r["pair"], r["engine"])
                     for r in groups], "missing warm-up")
    results = []
    pending = iter(groups)
    for case in ("ts~ts", "ts~rs"):
        info, queries = graphs[case, "bloodgraph"]
        for n in (1, 8):
            timings = {engine: [] for engine in ENGINES}
            for pair in range(4):
                for engine in ENGINES[::-1] if pair % 2 else ENGINES:
                    require(graphs[case, engine] == (info, queries), "different inputs")
                    row = next(pending, None)
                    require(row and (row["case"], row["clients"], row["pair"], row["engine"])
                            == (case, n, pair, engine), "missing or reordered batch")
                    require(len(row["responses"]) == 128, "incomplete batch")
                    for i, observation in enumerate(row["responses"]):
                        question = queries[i % 8]
                        require(observation["ok"] is True and
                                (observation["round"], observation["client"]) == divmod(i, n)
                                and all(observation[k] == question[k] for k in ("name", "path")),
                                "wrong answer or client")
                        value = observation["us"]
                        require(math.isfinite(value) and value > 0, "invalid time")
                        timings[engine].append(value)
            for p in (50, 95, 99):
                values = {e: sorted(ts)[math.ceil(len(ts) * p / 100) - 1]
                          for e, ts in timings.items()}
                bg = values["bloodgraph"]
                best = min(values[e] for e in PINS)
                color = "GREEN" if bg * 2 <= best else "YELLOW" if bg < best else "RED"
                results.append(dict(case=case, clients=n, samples=512, percentile=p,
                                    **values, target_us=best / 2, status=color))
    require(next(pending, None) is None, "unexpected batch")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    args = parser.parse_args()
    with args.raw.open() as stream:
        rows = score(list(map(json.loads, stream)))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
