"""Summarize matched --neighbors trials. Peer timings are descriptive only."""

import csv
import json
import math
from pathlib import Path
import sys

from competitive import PINS
from sdk_paths import ORDERS

CASES = {"chain": 3, "direct": 24, "tree": 48, "out": 49, "in": 49}


def summarize(forward, reverse, pins):
    result = []
    baseline = {}
    for trial, events, engines in [
        ("prior-first", forward, ["prior", "candidate"]),
        ("candidate-first", reverse, ["candidate", "prior"]),
        ("peers", pins, ["candidate", *PINS]),
    ]:
        header, *body, end = events
        if end != {"verified": True} or not header["neighbors"] or header["profile"]:
            raise ValueError("not a verified neighbor timing run")
        if (header["width"], header["rounds"], header["count"]) != (24, 12, 20) or (
            header["input"] != "082d2a8e05f69edc7a61f57ef43e56a6bcda1b2bd8d34de71593ddc485ddc874"
        ):
            raise ValueError("unexpected workload")
        builds = dict(zip(engines, header["builds"], strict=True))
        if trial == "prior-first":
            baseline = builds
            if baseline["prior"]["sdk"] == baseline["candidate"]["sdk"] or any(
                baseline["prior"].get(k) != baseline["candidate"].get(k)
                for k in ("launcher", "worker", "workspace")
            ):
                raise ValueError("expected an SDK-only comparison")
        for name, build in builds.items():
            if name in PINS:
                if build["pin"] != PINS[name]:
                    raise ValueError("wrong reference")
            elif build != baseline[name]:
                raise ValueError("changed build or wrong order")
        if any(header[k] != forward[0][k] for k in ("node", "os", "arch")):
            raise ValueError("different host configuration")
        peers = trial == "peers"
        batches = iter(body)
        for label, size in CASES.items():
            routes = []
            for slot in range(len(engines)):
                r = next(batches, {})
                if r.get("workload") != label or r["slot"] != slot:
                    raise ValueError("missing route")
                route = r["route"]
                if len({s[0] for s in route}) != size or len(route) != size:
                    raise ValueError("wrong endpoint count")
                if routes and (sorted(s[0] for s in route) != sorted(s[0] for s in routes[0])
                               or (not peers and route != routes[0])):
                    raise ValueError("different neighbors")
                routes.append(route)
            times = [[] for _ in engines]
            cpu = [0 for _ in engines]
            for i, order in enumerate(ORDERS * 2 if peers else [(0, 1), (1, 0)] * 6):
                for slot in order:
                    row = next(batches, {})
                    if (row.get("label"), row.get("round"), row.get("slot")) != (label, i, slot):
                        raise ValueError("missing or reordered batch")
                    samples = row["times_ns"]
                    if len(samples) != 20 or not all(type(t) is int and t > 0
                                                     for t in [*samples, row["cpu_us"]]):
                        raise ValueError("invalid timing")
                    times[slot].extend(samples)
                    cpu[slot] += row["cpu_us"]
            for slot, engine in enumerate(engines):
                data = sorted(times[slot])
                result.append(dict(trial=trial, case=label, engine=engine, samples=len(data),
                                   **{f"p{q}_us": data[math.ceil(q * len(data) / 100) - 1] / 1000
                                      for q in (50, 95, 99)},
                                   cpu_us=round(cpu[slot] / len(data), 3),
                                   same_ordered_edges=routes[slot] == routes[0]))
        if list(batches):
            raise ValueError("extra batches")
    return result


if __name__ == "__main__":
    rows = summarize(*[list(map(json.loads, Path(p).read_text().splitlines())) for p in sys.argv[1:]])
    out = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
