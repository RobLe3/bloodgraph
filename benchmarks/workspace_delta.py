"""Compare compiler-supported workspace additions at call-line granularity."""

from collections import Counter
import json
from pathlib import Path
import sys


def score(lines):
    supported = Counter()
    additions = Counter()
    summary = None
    for row in lines:
        if summary is not None:
            raise ValueError("unexpected data after summary")
        if "summary" in row:
            summary = row["summary"]
            continue
        available = Counter(tuple(c["target"]) for c in row["calls"] if "target" in c)
        first = len(row["observed"]) - len(row["added"])
        if first < 0 or row["observed"][first:] != row["added"]:
            raise ValueError("retained rows must precede additions")
        for pos, entry in enumerate(row["observed"]):
            target = tuple(entry[1])
            hit = available[target] > 0
            if hit:
                available[target] -= 1
            if pos >= first:
                site = row["file"], row["line"], target
                additions[site] += 1
                supported[site] += int(hit)
    if not summary or summary["scope"] != "added" or not summary.get("declaredMethods"):
        raise ValueError("need a complete --methods --delta report")
    if (not additions or additions.total() != summary["added"]
            or (additions - supported).total() != summary["unconfirmedAdded"]):
        raise ValueError("inconsistent evidence")
    inputs = {k: summary[k] for k in ("compiler", "compilerHash", "es5")}
    inputs.update({k: summary["evidence"][k] for k in ("pin", "metadata", "oracle")})
    return inputs, supported, additions - supported


def compare(before, after):
    inputs, old, uncertain = before
    current, new, remaining = after
    if inputs != current:
        raise ValueError("unmatched evidence")
    return dict(previous=old.total(), candidate=new.total(),
                gained=(new - old).total(), lost=(old - new).total(),
                unconfirmed=remaining.total(),
                new_unconfirmed=(remaining - uncertain).total())


if __name__ == "__main__":
    def load(file):
        with Path(file).open() as stream:
            return score(map(json.loads, stream))

    result = compare(load(sys.argv[1]), load(sys.argv[2]))
    print(json.dumps(result))
    if result["lost"] or result["new_unconfirmed"]:
        sys.exit("review changed line destinations")
