"""Recompute the January 2 Linux timing breakdown without extracting or running the packet."""

import csv
import hashlib
import io
from pathlib import Path
from statistics import median
import sys
import zipfile


def table(z, name, digest):
    member = z.getinfo(f"b146/results/{name}.csv")
    if member.file_size > 1_000_000:
        raise ValueError(name)
    data = z.read(member)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{name}: not the reviewed input")
    return list(csv.DictReader(io.StringIO(data.decode())))


def review(archive, stream):
    with zipfile.ZipFile(archive) as z:
        runs = table(
            z,
            "index-runs",
            "d87b9517bf70a4a4b66de976b871770c051505fdc25928c246bd425c9e3c07ae",
        )
        quality = table(
            z,
            "quality-by-project",
            "38d46015c0ae8fed54f7bb07d5314541f5175f51550dfd386dc112619d1ef62f",
        )
    if sorted(int(r["slot"]) for r in runs) != list(range(48)):
        raise ValueError("incomplete schedule")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(
        [
            "project",
            "engine",
            "wall_s",
            "cpu_s",
            "median_cpu_per_wall",
            "min_cpu_per_wall",
            "max_cpu_per_wall",
            "index_mib",
            "peak_mib",
            "pairs",
            "expected",
            "js_ts_sites",
            "js_ts_expected",
        ]
    )
    projects = ["codegraph", "excalidraw", "python"]
    for project in projects:
        if (
            len(
                {
                    (r["git_head"], r["source_files"], r["expected_pairs"])
                    for r in runs
                    if r["project"] == project
                }
            )
            != 1
        ):
            raise ValueError("mixed project inputs")
    for group in projects + ["total"]:
        names = projects if group == "total" else [group]
        for engine in ("bg", "veins"):
            rounds = []
            for trial in range(4):
                cells = [
                    r
                    for r in runs
                    if r["engine"] == engine
                    and r["project"] in names
                    and int(r["round"]) == trial + 1
                ]
                matched = [
                    r
                    for r in quality
                    if r["engine"] == engine
                    and r["project"] in names
                    and int(r["trial"]) == trial
                ]
                for records in (cells, matched):
                    if sorted(r["project"] for r in records) != sorted(names):
                        raise ValueError("missing or duplicate cell")
                for q in matched:
                    cell = next(r for r in cells if r["project"] == q["project"])
                    if (
                        q["matched_files"] != cell["source_files"]
                        or q["pairs_found"] != cell["correct_pairs"]
                    ):
                        raise ValueError("inconsistent coverage")
                wall = sum(float(r["wall_ms"]) for r in cells) / 1000
                cpu = sum(float(r["cpu_ms"]) for r in cells) / 1000
                rounds.append(
                    (
                        wall,
                        cpu,
                        cpu / wall,
                        sum(int(r["index_bytes"]) for r in cells) / 2**20,
                        max(int(r["rss_bytes"]) for r in cells) / 2**20,
                        *(
                            sum(int(r[k]) for r in cells)
                            for k in ("correct_pairs", "expected_pairs")
                        ),
                        *(
                            sum(int(q[k] or 0) for q in matched)
                            for k in ("exact_sites", "sites")
                        ),
                    )
                )
            wall, cpu, cores, storage, peak, *counts = zip(*rounds)
            if any(len(set(values)) != 1 for values in counts):
                raise ValueError("quality varied across rounds")
            summary = (
                median(wall),
                median(cpu),
                median(cores),
                min(cores),
                max(cores),
                median(storage),
                max(peak),
            )
            writer.writerow(
                [
                    group,
                    engine,
                    *(round(x, 4) for x in summary),
                    *(values[0] for values in counts),
                ]
            )


if __name__ == "__main__":
    review(Path(sys.argv[1]), sys.stdout)
