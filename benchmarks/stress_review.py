"""Recompute a successful stress gate from its raw records, not its CSV flags."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from candidate_cost import identity
from edit_score import audit, check_phases
from stress import coverage


def review(events, binaries, launcher, required):
    if len(events) != 32:
        raise ValueError("need a header, 30 edits and an audited footer")
    header, *edits, footer = events
    if (header["project"], header["path"], header["importers"]) != (
        "typescript",
        "src/compiler/types.ts",
        213,
    ):
        raise ValueError("not the frozen Microsoft high fan-in cell")
    if header["launcher"] != launcher or header["required_per_kind"] != required:
        raise ValueError("unexpected launcher or load mode")
    score = audit([header, *edits, {"event": "complete"}], binaries, percentiles=True)
    for row in edits:
        check_phases(row, 8)
        loads = row["loads"]
        if not isinstance(loads, list) or len(loads) != 2:
            raise ValueError("missing load boundaries")
        for boundary in loads:
            if set(boundary) != {"cargo", "index"}:
                raise ValueError("unexpected load kinds")
            for ids in boundary.values():
                if (
                    not isinstance(ids, list)
                    or any(type(i) is not int or i < 0 for i in ids)
                    or ids != sorted(set(ids))
                ):
                    raise ValueError("invalid load IDs")
        before, after = [{k: set(ids) for k, ids in edge.items()} for edge in loads]
        if not coverage(before, after, required):
            raise ValueError("same jobs did not span the edit")
    expected = dict(event="audited", accepted=True, overlap=True, score=score)
    if score["passed"] != 30 or footer != expected:
        raise ValueError("failed gate or inconsistent footer")
    return score


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("--bin-dir", required=True, type=Path)
    parser.add_argument(
        "--launcher",
        required=True,
        type=Path,
        help="CodeGraph release launcher used for indexing load",
    )
    parser.add_argument("--mode", choices=("maximum", "staggered"), required=True)
    args = parser.parse_args()
    pair = dict(
        zip(("bloodgraph", "bloodgraph-worker"), identity(args.bin_dir), strict=True)
    )
    with args.raw.open() as stream:
        result = review(
            list(map(json.loads, stream)),
            pair,
            sha256(args.launcher.read_bytes()).hexdigest(),
            2 if args.mode == "maximum" else 1,
        )
    print(json.dumps(dict(mode=args.mode, binaries=pair, score=result)))
