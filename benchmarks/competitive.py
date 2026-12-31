"""Read one verified language-kit dashboard, not a release qualification or a timing runner."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys

PINS = {
    "release": "1dd70eb2f9987e2110f8962557f467f6107a94ae",
    "development": "84428f9836c126e8fff812c0e4bb592d0bc3f13f",
}
ENGINES = ("bloodgraph", *PINS)
# Fresh samples, sync cycles, searches per channel/load, reader loads.
PLANS = {
    "smoke": (1, 1, 4, (1,)),
    "scan": (2, 2, 16, (1, 8)),
    "full": (10, 10, 960, (1, 8, 32)),
}
TABLES = {
    "inventory": (),
    "performance": (),
    "sync_ms": ("action",),
    "quality": ("metric",),
    "attempts_us": ("channel", "clients"),
    "readers_us": ("channel_clients",),
    "daemon": ("clients",),
    "languages": ("fixture", "indexed"),
}


def load(folder):
    """Check all consumed bytes, not just the human-readable totals."""
    hashes = json.loads((folder / "archive.json").read_text())

    def read(name):
        raw = (folder / name).read_bytes()
        if sha256(raw).hexdigest() != hashes.get(name):
            raise ValueError(f"{name}: digest mismatch")
        return raw.decode()

    builds = json.loads(read("builds.json"))
    for peer, pin in PINS.items():
        if builds.get(peer, {}).get("revision") != pin:
            raise ValueError(f"unverified {peer} reference")
    groups = defaultdict(lambda: defaultdict(dict))
    for table, fields in TABLES.items():
        if (
            table in ("daemon", "attempts_us", "sync_ms")
            and table + ".csv" not in hashes
        ):
            continue
        for row in csv.DictReader(read(table + ".csv").splitlines(keepends=True)):
            group = groups[row["mode"], row["files"], row["case"]][table]
            key = (row["engine"], *(row[f] for f in fields))
            if key[0] not in ENGINES or key in group:
                raise ValueError(f"{table}: unknown engine or duplicate row {key}")
            group[key] = row
    return builds["bloodgraph"]["revision"], groups


def number(value):
    if value in ("", None):
        return None
    n = float(value)
    if not isfinite(n) or n < 0:
        raise ValueError(f"invalid observation {value}")
    return n


def classify(values, factor, *, failure=False, unsupported=False, blocked=""):
    """All metrics are costs or error rates; lower is better. Never average peers."""
    ours, *peers = values
    if failure:
        return "RED", "", None, "incorrect or unavailable candidate result"
    if unsupported:
        return "N/A", "", None, "no Blood frontend in either pin"
    if blocked or None in values:
        return "GREY", "", None, blocked or "missing or undefined measurement"
    best = min(peers)
    ref = "+".join(e for e, v in zip(PINS, peers) if v == best)
    target = factor * best
    if ours <= target:
        color = "GREEN"
    elif ours < best:
        color = "YELLOW"
    elif ours > best:
        color = "RED"
    else:
        return "GREY", ref, target, "tie, no superiority"
    return color, ref, target, ""


def compare(key, tables):
    mode, files, case = key
    cold, cycles, slots, loads = PLANS[mode]
    statuses = [
        tables["inventory"].get((e,), {}).get("result", "missing") for e in ENGINES
    ]
    unsupported = case in ("blood", "blood+rs", "ts~blood") and statuses[1:] == [
        "N/A",
        "N/A",
    ]

    def rows(table, *parts):
        return [tables[table].get((e, *parts), {}) for e in ENGINES]

    def cell(
        metric,
        values,
        n,
        *,
        phase="",
        clients="",
        percentile="",
        factor=0.5,
        failure=False,
        blocked="",
    ):
        color, peer, target, reason = classify(
            values, factor, failure=failure, unsupported=unsupported, blocked=blocked
        )
        return dict(
            mode=mode,
            files=files,
            case=case,
            phase=phase,
            clients=clients,
            metric=metric,
            percentile=percentile,
            color=color,
            strongest=peer,
            target=target,
            reason=reason,
            **dict(zip(ENGINES, values)),
            **{e + "_n": count for e, count in zip(ENGINES, n)},
        )

    if statuses[0] == "missing":
        yield cell("coverage", [None] * 3, [0] * 3, blocked="missing workload")
        return

    perf = rows("performance")
    invalid = any(s != "clean" or p.get("status") != s for s, p in zip(statuses, perf))
    invalid |= any(
        int(p.get("cold_n", 0)) != cold
        or int(p.get("sync_n", 0)) != 3 * cycles
        or int(p.get("edit_issues", 0))
        for p in perf
    )
    routes = [
        {k[1:]: int(r["count"]) for k, r in tables["languages"].items() if k[0] == e}
        for e in ENGINES
    ]
    invalid |= sum(routes[0].values()) != int(files) or any(
        r != routes[0] for r in routes[1:]
    )

    for metric in ("symbols", "calls", "references", "cross_file", "cross_language"):
        facts = rows("quality", metric)
        expected = [r.get("expected") for r in facts]
        mismatch = None in expected or len(set(expected)) != 1
        invalid |= mismatch
        for r in facts:
            if not r:
                continue
            if int(r["tp"]) + int(r["fn"]) != int(r["expected"]):
                raise ValueError(f"{case}: inconsistent {metric} denominator")
            invalid |= any(
                int(r.get(field, 0))
                for field in (
                    "missing_files",
                    "extra_files",
                    "stale_files",
                    "diagnostics",
                )
            )
        for name, error in (("precision_error", "fp"), ("recall_error", "fn")):
            errors = [int(r.get(error, 0)) for r in facts]
            n = [int(r.get("tp", 0)) + err for r, err in zip(facts, errors)]
            invalid |= any(errors)
            yield cell(
                name,
                [err / total if total else None for err, total in zip(errors, n)],
                n,
                phase=metric,
                failure=bool(errors[0]),
                blocked="different or missing oracle" if mismatch else "",
            )

    # Review status suppresses speed credit for the whole case. Counts still show
    # precisely which reader(s) failed. Response lengths are not equivalent payloads.
    gate = "review, missing pin, route or coverage mismatch" if invalid else ""
    if mode == "smoke":
        gate = "smoke only"
    for field in ("cold_ms", "cpu_ms", "sampled_rss_bytes", "index_bytes"):
        yield cell(
            field,
            [number(r.get(field)) for r in perf],
            [r.get("cold_n") for r in perf],
            phase="index",
            percentile="p50",
            factor=0.7 if field.endswith("bytes") else 0.5,
            blocked=gate,
        )
    for action in ("all", "add", "rename", "delete"):
        sync = rows("sync_ms", action)
        n = [int(r.get("n", 0)) for r in sync]
        missing = any(i != cycles * (3 if action == "all" else 1) for i in n)
        for q in ("p50", "p95", "p99"):
            yield cell(
                "sync_ms",
                [number(r.get(q)) for r in sync],
                n,
                phase=action,
                percentile=q,
                blocked="incomplete edits" if missing else gate,
            )

    if case == "liquid":  # File nodes only, no eligible symbol queries.
        return
    for channel in ("cli", "sdk", "mcp"):
        for clients in loads:
            load = str(clients)
            reads = rows("attempts_us", channel, load)
            n = [int(r.get("scheduled", 0)) for r in reads]
            correct = [int(r.get("correct", 0)) for r in reads]
            if any(not 0 <= c <= s for c, s in zip(correct, n)):
                raise ValueError(f"{case}: inconsistent reader denominator")
            missing = n != [slots] * 3
            unverified = (
                channel == "mcp"
                and clients > 1
                and any(
                    r.get("verified") != "True" or r.get("observations") != "2"
                    for r in rows("daemon", load)[1:]
                )
            )
            block = "missing load" if missing else ""
            if unverified:
                block = "unverified daemon"
            yield cell(
                "search_error",
                [(s - c) / s if s else None for c, s in zip(correct, n)],
                n,
                phase=channel,
                clients=clients,
                failure=bool(n[0] and correct[0] < n[0]),
                blocked=block,
            )
            if correct != n:
                block = "incomplete load"
            for q in ("p50", "p95", "p99"):
                yield cell(
                    "search_us",
                    [number(r.get(q)) for r in reads],
                    correct,
                    phase=channel,
                    clients=clients,
                    percentile=q,
                    blocked=block or gate,
                )
            payload = rows("readers_us", f"{channel}/{load}")
            yield cell(
                "response_bytes",
                [number(r.get("bytes_p50")) for r in payload],
                correct,
                phase=channel,
                clients=clients,
                percentile="p50",
                factor=0.7,
                blocked="payload equivalence unverified",
            )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    revision, groups = load(parser.parse_args().report)
    writer = None
    for key in sorted(groups):
        for result in compare(key, groups[key]):
            row = dict(
                candidate=revision,
                repository="language-kit",
                corpus="synthetic",
                **result,
            )
            if writer is None:
                writer = csv.DictWriter(sys.stdout, fieldnames=row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)


if __name__ == "__main__":
    main()
