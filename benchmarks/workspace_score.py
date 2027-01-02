"""Score call-line → implementation positives; not a dispatch or precision oracle."""

import csv
import json
from hashlib import sha256
from pathlib import Path
import sys
from collections import Counter

from competitive import ENGINES
from prepare import PROJECTS


def main():
    directory = Path(sys.argv[1])
    raw, enriched = map(json.loads, Path(sys.argv[2]).read_text().splitlines())
    if (
        raw["enriched"]
        or not enriched["enriched"]
        or raw["selected"] != enriched["selected"]
        or raw["pin"] != enriched["pin"]
        or enriched["pin"] != PROJECTS["excalidraw"][0]
    ):
        raise ValueError("unmatched controls")
    hashes = json.loads((directory / "hashes.json").read_text())
    expected = set(map(tuple, enriched["sites"]))
    if not expected or raw["sites"]:
        raise ValueError("review changed compiler controls")
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(
        ["engine", "extension", "expected", "present", "missing", "competing_lines"]
    )
    for engine in ENGINES:
        file = directory / (engine + ".jsonl")
        contents = file.read_bytes()
        if sha256(contents).hexdigest() != hashes[file.name]:
            raise ValueError("changed engine evidence")
        calls = {
            (src[0], line, dst[0], dst[1], dst[2])
            for src, dst, line, *_ in map(json.loads, contents.splitlines())
        }
        fanout = Counter(site[:2] for site in calls)
        for ext in sorted({Path(site[0]).suffix for site in expected}):
            scope = {s for s in expected if Path(s[0]).suffix == ext}
            found = scope & calls
            out.writerow(
                [
                    engine,
                    ext,
                    len(scope),
                    len(found),
                    len(scope - found),
                    len({s[:2] for s in found if fanout[s[:2]] > 1}),
                ]
            )


if __name__ == "__main__":
    main()
