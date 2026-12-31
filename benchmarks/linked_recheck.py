"""Reaudit two opposite starts of fresh_cost.py without pooling directions."""

import argparse
import csv
import json
from pathlib import Path
import sys

from candidate_cost import identity
from fresh_cost import compare


def both_orders(forward, reverse, ids):
    # The runner always starts with its first argument. Verify both pairs
    # against the same binary identities after reversing the second stream.
    result = []
    cells = set()
    for first, runs in (("previous", forward), ("candidate", reverse[::-1])):
        for entry in compare(runs, ids):
            if entry["workload"] != "linked":
                raise ValueError("expected linked edits")
            cells.add((entry["project"], entry["clients"]))
            result.append(dict(first=first, **entry))
    if len(cells) != 1 or len(result) != 12:
        raise ValueError("different or partial linked cells")
    return result


def read(folder):
    streams = []
    for name in ("0.jsonl", "1.jsonl"):
        with (folder / name).open() as stream:
            streams.append([json.loads(line) for line in stream])
    return streams


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument(
        "--pair",
        nargs=2,
        action="append",
        type=Path,
        metavar=("FORWARD_DIR", "REVERSE_DIR"),
        required=True,
    )
    args = parser.parse_args()
    ids = list(map(identity, (args.previous, args.candidate)))
    seen = set()
    rows = []
    for forward, reverse in args.pair:
        batch = both_orders(read(forward), read(reverse), ids)
        cell = batch[0]["project"], batch[0]["clients"]
        if cell in seen:
            raise ValueError("duplicate linked cell")
        seen.add(cell)
        rows.extend(batch)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if any(row["candidate_passed"] != row["pairs"] for row in rows):
        sys.exit("candidate missed a deadline")


if __name__ == "__main__":
    main()
