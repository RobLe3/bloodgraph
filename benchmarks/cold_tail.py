"""Show full cold trial ranges. A ten-run maximum is not a production percentile."""

import argparse
import csv
from pathlib import Path
from statistics import median
import sys

from cold_scope import analyze, THRESHOLDS
from score import ENGINES, percentile, read


def report(runs, trials=False):
    baseline = None
    seen = set()
    result = []
    for rows in runs:
        # Apply the same coverage, identity and order checks as the main scorer.
        list(analyze(rows))
        header = rows[0]
        project = header["project"]
        environment = {k: v for k, v in header.items() if k != "project"}
        if baseline is None:
            baseline = environment
        if project in seen or baseline != environment:
            raise ValueError("duplicate project or mismatched builds and environment")
        seen.add(project)
        label = dict(project=project, revision=header["revision"][:12])
        if trials:
            for i, row in enumerate(rows[1:]):
                result.append(
                    dict(
                        **label,
                        trial=row["trial"],
                        sequence=i + 1,
                        engine=row["engine"],
                        calls=row["calls"],
                        **{k: row[k] for k in THRESHOLDS},
                    )
                )
            continue
        for engine in ENGINES:
            group = [r for r in rows[1:] if r["engine"] == engine]
            for metric in THRESHOLDS:
                values = [r[metric] for r in group]
                result.append(
                    dict(
                        **label,
                        engine=engine,
                        calls=group[0]["calls"],
                        metric=metric,
                        trials=len(values),
                        minimum=min(values),
                        median=median(values),
                        p95=percentile(values, 95),
                        p99=percentile(values, 99),
                        maximum=max(values),
                    )
                )
    if not result:
        raise ValueError("empty comparison")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument(
        "--trials",
        action="store_true",
        help="emit ordered trial costs instead of percentiles",
    )
    args = parser.parse_args()
    rows = report((read(p) for p in args.logs), args.trials)
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
