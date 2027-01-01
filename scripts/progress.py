"""Read-only terminal progress. No daemon, scheduler installation or repo writes."""

import argparse
import csv
from pathlib import Path
from datetime import datetime
import json
import math
import re
import subprocess
import time
from urllib.request import urlopen

API = "https://api.github.com/repos/RobLe3/bloodgraph/issues?milestone=1&state=all&per_page=100"
GROUPS = {
    "Foundation": range(1, 5),
    "Index & languages": (*range(5, 12), 24, 25),
    "Resolution & queries": range(12, 18),
    "CLI & MCP": range(18, 21),
    "Benchmark": range(21, 24),
}


def issue_pages(api):
    # gh handles authenticated rate limits and pagination when installed.
    try:
        result = subprocess.run(
            ["gh", "api", "--paginate", "--slurp", api],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        pages = json.loads(result.stdout)
    except (FileNotFoundError, subprocess.CalledProcessError):
        pages = []
        while True:
            with urlopen(f"{api}&page={len(pages) + 1}", timeout=15) as response:
                page = json.load(response)
            pages.append(page)
            if len(page) < 100:
                break
    return [item for page in pages for item in page if "pull_request" not in item]


def completed(issue):
    return issue["state"] == "closed" and issue.get("state_reason") == "completed"


def issues():
    return {i["number"]: completed(i) for i in issue_pages(API)}


def blockers(rows, expected):
    """Report direct children of #26, not the release milestone checklist."""
    numbers = {row["number"] for row in rows}
    if not expected or len(rows) != expected or len(numbers) != expected:
        raise ValueError("incomplete or duplicate production issue inventory")
    groups = {"P0": [], "P1": [], "Other": []}
    for row in rows:
        if row["repository_url"] != API.split("/issues?")[0]:
            raise ValueError("unexpected project on production issue")
        priority = row["title"].partition(" · ")[0]
        groups.get(priority, groups["Other"]).append(row)
    result = []
    for priority, group in groups.items():
        if group:
            ids = sorted(row["number"] for row in group if not completed(row))
            line = bar(f"{priority} issues completed", [completed(r) for r in group])
            if ids:
                line += "  outstanding: " + " ".join(f"#{n}" for n in ids)
            result.append(line)
    return result


def gates(body):
    matches = re.findall(r"^- \[([ xX])\] M([1-6])\b", body, re.M)
    if sorted(n for _, n in matches) != list("123456"):
        raise ValueError("unexpected milestone checklist in #26")
    return [flag.lower() == "x" for flag, _ in matches]


def release():
    url = API.split("?")[0] + "/26"
    try:
        data = subprocess.check_output(
            ["gh", "api", url],
            text=True,
            timeout=30,
            stderr=subprocess.PIPE,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        with urlopen(url, timeout=15) as response:
            data = response.read()
    record = json.loads(data)
    milestones = gates(record["body"])
    try:
        children = issue_pages(url + "/sub_issues?per_page=100")
        queue = blockers(children, record["sub_issues_summary"]["total"])
    except (OSError, KeyError, ValueError, TypeError, subprocess.TimeoutExpired) as error:
        queue = [f"Production issue inventory unavailable: {error}"]
    return milestones, queue


def bar(name, values):
    return count_bar(name, sum(values), len(values))


def count_bar(name, done, total):
    if not total:
        return f"{name:<21} unavailable"
    blocks = 20 * done // total
    return f"{name:<21} {'█' * blocks}{'░' * (20 - blocks)} {100 * done / total:5.1f}%  {done}/{total}"


def development(cells):
    """Show the last complete reviewed replay, never a partial live run."""
    if not cells or not re.fullmatch(r"[a-f0-9]{7,40}", cells[-1]["runner"]):
        raise ValueError("missing development revision")
    revision = cells[-1]["runner"]
    measured = {}
    counts = {"codegraph": 30, "typescript": 30, "excalidraw": 15}
    for c in cells:
        if c["runner"] != revision or c["engine"] != "bloodgraph":
            continue
        key = (int(c["clients"]), c["project"], c["task"], c["suffix"], c["vendor"])
        n = int(c["questions"])
        exact = int(c["always_exact"])
        if key in measured or not 0 <= exact <= n or n <= 0 or int(c["n"]) != n * 30:
            raise ValueError("invalid or duplicate development cell")
        measured[key] = (n, exact)
    expected = {
        (clients, project, task): n
        for clients in [1, 8]
        for project, n in counts.items()
        for task in ("callers", "callees", "query", "node")
    }
    actual = {}
    for key, (n, _) in measured.items():
        actual[key[:3]] = actual.get(key[:3], 0) + n
    if actual != expected:
        raise ValueError("incomplete development run")
    lines = [f"M2 development at {revision} (exact on all 30 attempts, not holdout):"]
    for clients in (1, 8):
        scores = []
        for key, (n, exact) in measured.items():
            if key[0] == clients:
                scores.extend([True] * exact + [False] * (n - exact))
        lines.append(bar(f"  {clients} client" + ("s" if clients > 1 else ""), scores))
    return lines


def compatibility(cells, split):
    """Report each order/load; never fill a missing result from another run."""
    counts = {"development": (30, 30, 15), "holdout": (10, 10, 5)}[split]
    second = ("vite", "core", "router")
    names = {c["project"] for c in cells}
    if names == set(second):
        projects = dict(zip(second, counts, strict=True))
        label = "second sample"
    else:
        projects = dict(
            zip(("codegraph", "typescript", "excalidraw"), counts, strict=True)
        )
        label = "original sample"
    revisions = {c["revision"] for c in cells}
    if len(revisions) != 1 or not re.fullmatch(r"[a-f0-9]{12}", next(iter(revisions))):
        raise ValueError("missing or mixed revisions")
    expected = {
        (order, clients, engine, project, task): n
        for order in ("forward", "reverse")
        for clients in ("1", "8")
        for engine in ("bloodgraph", "release", "development")
        for project, n in projects.items()
        for task in ("query", "node", "callers", "callees")
    }
    actual = {}
    seen = set()
    totals = {}
    sample = {}
    for c in cells:
        key = tuple(c[k] for k in ("order", "clients", "engine", "project", "task"))
        stamp = (*key, c["suffix"], c["vendor"])
        n = int(c["questions"])
        exact = int(c["always_located"] if c["task"] == "node" else c["always_exact"])
        if stamp in seen or int(c["n"]) != 30 * n or n <= 0 or not 0 <= exact <= n:
            raise ValueError("invalid compatibility result")
        seen.add(stamp)
        actual[key] = actual.get(key, 0) + n
        totals[key[:3]] = totals.get(key[:3], 0) + exact
        group = (*key[3:], c["suffix"], c["vendor"])
        if sample.setdefault(group, n) != n:
            raise ValueError("unmatched question counts")
    if actual != expected or len(seen) != 12 * len(sample):
        raise ValueError("incomplete compatibility comparison")
    lines = [
        f"M2 matched {split} ({label}) at {next(iter(revisions))} (located source, not a gate):"
    ]
    total = 4 * sum(counts)
    for clients in ("1", "8"):
        for order in ("forward", "reverse"):
            bg, release, dev = (
                totals[order, clients, engine]
                for engine in ("bloodgraph", "release", "development")
            )
            score = bar(f"  {order}, n={clients}", [True] * bg + [False] * (total - bg))
            lines.append(
                f"{score}  CodeGraph release {release}/{total}, dev {dev}/{total}"
            )
    return lines


# Frozen development cells, not an aggregate accuracy gate. A better
# peer can raise the half-error target, never lower the owner's floor.
METHODS = {
    ("typescript", ".ts"): (3066, 2925, "Microsoft TS"),
    ("codegraph", ".ts"): (5040, 5002, "CodeGraph TS"),
    ("excalidraw", ".ts"): (3116, 3105, "Excalidraw TS"),
    ("excalidraw", ".tsx"): (1121, 1091, "Excalidraw TSX"),
    ("codegraph", ".js"): (188, 187, "Commander vendor JS"),
}


def method_progress(rows):
    scores = {}
    engines = ("bloodgraph", "release", "development")
    for row in rows:
        key = (row["project"], row["caller_extension"])
        engine = row["engine"]
        n, exact = int(row["sites"]), int(row["exact"])
        if (
            key not in METHODS
            or n != METHODS[key][0]
            or engine not in engines
            or not 0 <= exact <= n
            or (key, engine) in scores
        ):
            raise ValueError("unexpected method cell")
        scores[key, engine] = exact
    if len(scores) != len(METHODS) * len(engines):
        raise ValueError("incomplete method comparison")
    passed = []
    details = []
    for key, (n, floor, label) in METHODS.items():
        current, a, b = (scores[key, e] for e in engines)
        required = max(floor, n - (n - max(a, b)) // 2)
        passed.append(current >= required)
        gap = max(0, required - current)
        details.append(f"  {label}: {current}/{n} exact; target {required}; gap {gap}")
    return [bar("M5 method floors", passed), *details]


def preservation_progress(rows):
    """The delta audit compares site identities. Gains cannot cancel losses."""
    # Do not silently adopt a smaller control set or lower pre-change score.
    baseline = {
        ("codegraph", "owned", ".ts"): (6581, 6581),
        ("typescript", "owned", ".ts"): (26402, 26402),
        ("excalidraw", "owned", ".ts"): (376, 376),
        ("codegraph", "members", ".js"): (188, 188),
        ("codegraph", "members", ".ts"): (5040, 5007),
        ("typescript", "members", ".ts"): (3066, 2929),
        ("excalidraw", "members", ".ts"): (3116, 3105),
        ("excalidraw", "members", ".tsx"): (1121, 1121),
    }
    cells, details = [], []
    exact = total = gains = losses = 0
    for row in rows:
        key = (row["project"], row["control"], row["caller_extension"])
        if key not in baseline:
            raise ValueError("unexpected or repeated site group")
        size, floor = baseline.pop(key)
        before, after, gained, lost, extras, removed = (
            int(row[k])
            for k in (
                "previous",
                "candidate",
                "gained",
                "lost",
                "added_extras",
                "removed_extras",
            )
        )
        if (
            int(row["sites"]) != size
            or not floor <= before <= size
            or not 0 <= lost <= before
            or not 0 <= gained <= size - before
            or before + gained - lost != after
            or min(extras, removed) < 0
        ):
            raise ValueError("inconsistent site delta")
        total += size
        exact += after
        gains += gained
        losses += lost
        cells.append(lost == extras == 0)
        if not cells[-1]:
            details.append(f"  {' '.join(key)}: lost {lost}, new extras {extras}")
    if baseline:
        raise ValueError("missing site group")
    return [
        bar("Groups without loss", cells),
        count_bar("Development exact", exact, total),
        f"  {total - exact} non-exact; gained {gains}, lost {losses} by identity",
        *details,
    ]


def edit_progress(rows, label="M5 edit workloads"):
    """Report each cell separately. Never let a pooled score hide a missed edit."""
    required = {
        (project, workload, clients)
        for project in ("codegraph", "typescript", "excalidraw")
        for workload, clients in (("dense", 8), ("linked", 1), ("linked", 8))
    }
    cells = []
    details = []
    for row in rows:
        key = (row["project"], row["workload"], int(row["clients"]))
        if key not in required:
            raise ValueError("unexpected or repeated edit workload")
        required.remove(key)
        project, workload, clients = key
        passed, edits, rebuilds = (int(row[k]) for k in ("passed", "edits", "rebuilds"))
        expected = 3 if workload == "dense" else 0
        mid, p95, p99, worst = (
            float(row[k]) for k in ("median_ms", "p95_ms", "p99_ms", "max_ms")
        )
        if (
            edits != 30
            or not 0 <= passed <= edits
            or not 0 <= rebuilds <= expected
            or not 0 < mid <= p95 <= p99 == worst < float("inf")
            or (passed == edits and worst >= 2000)
        ):
            raise ValueError("invalid or partial edit workload")
        cells.append(passed == edits and rebuilds == expected)
        detail = (
            f"  {project} {workload} ×{clients}: {passed}/{edits}, max {worst:g} ms"
        )
        if expected:
            detail += f", rebuilds {rebuilds}/{expected}"
        details.append(detail)
    if required:
        raise ValueError("incomplete edit matrix")
    return [bar(label, cells), *details]


def depth_progress(rows):
    """Report graph agreement on the recorded inputs, never language parity."""
    peers = {"release": {}, "development": {}}
    for row in rows:
        peer = row["reference"]
        route = (row["language"], row["extension"])
        if peer not in peers or route in peers[peer] or not all(route):
            raise ValueError("unexpected route or peer")
        n = int(row["inputs"])
        diagnostics = int(row["bg_diagnostics"])
        deltas = [
            int(row[f"{kind}_{side}_only"])
            for side in ("bg", "ref")
            for kind in ("files", "declarations", "calls", "contains", "other")
        ]
        if n < 1 or not 0 <= diagnostics <= n or min(deltas) < 0:
            raise ValueError("invalid depth counts")
        if int(row["files_shared"]) != n or deltas[0] or deltas[5]:
            raise ValueError("path coverage mismatch")
        peers[peer][route] = (n, diagnostics, any(deltas))
    base, dev = peers.values()
    if (
        len(base) != 62
        or base.keys() != dev.keys()
        or any(base[key][:2] != dev[key][:2] for key in base)
        or sum(v[0] for v in base.values()) != 211
    ):
        raise ValueError("incomplete or inconsistent depth matrix")
    languages = {language for language, _ in base}
    if len(languages) != 35:
        raise ValueError("unexpected language count")
    result = []
    for peer, data in peers.items():
        differing = {lang for (lang, _), v in data.items() if v[2]}
        result.append(
            bar(f"  vs {peer}", [name not in differing for name in languages])
        )
    result.append(
        f"  Bloodgraph files with diagnostics: {sum(v[1] for v in base.values())}/211"
    )
    return result


def load_progress(rows, *, maximum=False):
    """Report one eight-reader stress cell, never pool it with the matrix."""
    expected = [
        (str(i), action) for i in range(10) for action in ("add", "rename", "remove")
    ]
    rows = list(rows)
    if [(r["cycle"], r["action"]) for r in rows] != expected:
        raise ValueError("incomplete or reordered load trial")
    timings = []
    coverage = []
    # In a maximum-load *failure* even both children can exit mid-edit.
    # Record the missed coverage, never count it as a valid overlap.
    counts = ("0", "1", "2") if maximum else ("1", "2")
    groups = {}
    for row in rows:
        covered = not maximum or row["builds"] == row["indexes"] == "2"
        if (
            row["overlap"] != str(covered)
            or row["indexes"] not in counts
            or row["builds"] not in counts
            or row["correct"] != "True"
            or row["alive"] != "True"
            or row["rebuild"] != ("True" if row["cycle"] == "0" else "")
        ):
            raise ValueError("invalid load coverage or correctness")
        wall = float(row["wall_ms"])
        phases = [float(row[k]) for k in ("write_ms", "live_ms", "dependency_ms")]
        if (
            not all(math.isfinite(v) and v > 0 for v in phases)
            or not math.isclose(sum(phases), wall, abs_tol=1e-6)
            or not 0 < float(row["reader_min_ms"]) <= float(row["reader_max_ms"]) <= phases[1]
        ):
            raise ValueError("inconsistent reader timings")
        if not math.isfinite(wall) or wall <= 0 or row["passed"] != str(wall < 2000):
            raise ValueError("inconsistent deadline evidence")
        timings.append(wall)
        coverage.append(covered)
        key = (row["builds"], row["indexes"])
        groups.setdefault(key, []).append(wall < 2000)
    overlap = ", ".join(
        f"{builds}×{indexes}: {sum(ok)}/{len(ok)}"
        for (builds, indexes), ok in sorted(groups.items())
    )
    lines = [
        bar("Maximum load deadlines" if maximum else "Controlled load", [t < 2000 for t in timings]),
        f"  Microsoft TS dense ×8 only, max {max(timings):.3f} ms, rebuilds 3/3",
        "  Timely by builds × index jobs: " + overlap,
    ]
    if maximum:
        lines.append(bar("  Full 2×2 overlap", coverage))
        lines.append(bar("  Timely with full overlap", [
            ok and t < 2000 for ok, t in zip(coverage, timings, strict=True)
        ]))
    return lines


def recorded_edits(root):
    doc = (root / "PROGRESS.md").read_text()
    matches = re.findall(
        r"\[Recorded edit matrix\]\(benchmarks/edits-([0-9a-f]{7,40}|v[0-9]+-(?:replay|staged|retained|leaf))\.csv\)",
        doc,
    )
    if len(matches) != 1:
        raise ValueError("expected one recorded edit revision")
    revision = matches[0]

    def matrix(label, revision, bar_name):
        with (root / f"benchmarks/edits-{revision}.csv").open(newline="") as stream:
            return [
                f"{label} ({revision}, not live qualification):",
                *edit_progress(csv.DictReader(stream), bar_name),
            ]

    lines = matrix("Recorded edit controls", revision, "M5 edit workloads")
    stress = re.findall(
        r"\[Recorded stress matrix\]\(benchmarks/edits-([a-z0-9-]+)\.csv\)", doc
    )
    if "[Recorded stress matrix]" in doc and len(stress) != 1:
        raise ValueError("expected one recorded stress comparison")
    if stress:
        if stress[0] == revision:
            raise ValueError("stress and baseline must be separate reports")
        lines.extend(matrix("Concurrent development", stress[0], "Stress workloads"))
    maximum = re.findall(
        r"\[Maximum load\]\(benchmarks/stress-([a-z0-9-]+)\.csv\)", doc
    )
    if len(set(maximum)) != doc.count("[Maximum load]"):
        raise ValueError("invalid or duplicate maximum-load report")
    for revision in maximum:
        with (root / f"benchmarks/stress-{revision}.csv").open(newline="") as stream:
            lines.append(f"Maximum load ({revision}, not live qualification):")
            lines.extend(load_progress(csv.DictReader(stream), maximum=True))
    trials = re.findall(
        r"\[Controlled load\]\(benchmarks/stress-([a-z0-9-]+)\.csv\)", doc
    )
    if len(set(trials)) != doc.count("[Controlled load]"):
        raise ValueError("invalid or duplicate controlled load report")
    for revision in trials:
        with (root / f"benchmarks/stress-{revision}.csv").open(newline="") as stream:
            lines.append(f"Build and index overlap ({revision}, not live qualification):")
            lines.extend(load_progress(csv.DictReader(stream)))
    return lines


def display(rows, milestones, queue):
    if set(rows) != set(range(1, 26)):
        raise ValueError("unexpected M1 issue list")
    print(bar("Release gates M1–M6", milestones))
    print(*queue, sep="\n")
    print(bar("Bloodgraph M1", list(rows.values())))
    for name, ids in GROUPS.items():
        print(bar(name, [rows[n] for n in ids if n in rows]))
    summary = Path(__file__).resolve().parents[1] / "benchmarks/development.csv"
    try:
        with summary.open(newline="") as stream:
            for line in development(list(csv.DictReader(stream))):
                print(line)
    except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
        print(f"M2 replay unavailable: {error}")
    for prefix, split in (
        ("m2", "development"),
        ("m2", "holdout"),
        ("m2-second", "development"),
        ("m2-second", "holdout"),
    ):
        report = summary.with_name(f"{prefix}-{split}.csv")
        if not report.exists():
            continue
        try:
            with report.open(newline="") as stream:
                for line in compatibility(list(csv.DictReader(stream)), split):
                    print(line)
        except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
            print(f"M2 matched {split} unavailable: {error}")
    try:
        # Never silently fall back to an older passing version.
        files = [
            (int(m[1]), p)
            for p in summary.parent.glob("members-v*.csv")
            if (m := re.fullmatch(r"members-v(\d+)\.csv", p.name))
        ]
        version, report = max(files)
        with report.open(newline="") as stream:
            lines = method_progress(csv.DictReader(stream))
        print(f"Recorded method controls (index v{version}, not live qualification):")
        print(*lines, sep="\n")
    except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
        print(f"M5 method comparison unavailable: {error}")
    try:
        version, report = max(
            (int(m[1]), p)
            for p in summary.parent.glob("preservation-v*.csv")
            if (m := re.fullmatch(r"preservation-v(\d+)\.csv", p.name))
        )
        with report.open(newline="") as stream:
            lines = preservation_progress(csv.DictReader(stream))
        print(f"Recorded site identity comparison (v{version} vs previous pair):")
        print(*lines, sep="\n")
    except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
        print(f"Site preservation unavailable: {error}")
    try:
        version, report = max(
            (int(m[1]), p)
            for p in summary.parent.glob("depth-v*.csv")
            if (m := re.fullmatch(r"depth-v(\d+)\.csv", p.name))
        )
        with report.open(newline="") as stream:
            lines = depth_progress(csv.DictReader(stream))
        print(
            f"Language groups with identical graph sets (v{version}, not depth parity):"
        )
        print(*lines, sep="\n")
    except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
        print(f"Depth matrix unavailable: {error}")
    try:
        print(*recorded_edits(summary.parent.parent), sep="\n")
    except (OSError, KeyError, ValueError, TypeError, csv.Error) as error:
        print(f"M5 edits unavailable: {error}")
    print(
        "Tracker counts, not effort or parity. Owner approval and publication are separate.",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--watch",
        action="store_true",
        help="refresh every 15 minutes until interrupted",
    )
    args = parser.parse_args()
    while True:
        started = time.monotonic()
        print(datetime.now().astimezone().isoformat(timespec="seconds"), flush=True)
        try:
            display(issues(), *release())
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
            print(f"GitHub status unavailable: {error}", flush=True)
            if not args.watch:
                raise SystemExit(1)
        if not args.watch:
            break
        time.sleep(max(0, 900 - (time.monotonic() - started)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
