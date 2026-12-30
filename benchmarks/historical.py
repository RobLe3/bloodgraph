"""Private, descriptive quality comparison. Never ranks unmatched executions."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean

from load_score import analyze
from m1 import ROOT
from score import read
from targets import build, read_report

# Similar task families, not equivalent answer sets.
MAP = {
    "callers": "callers",
    "callees": "callees",
    "query": "find-name",
    "node": "source",
}


def quality(rows):
    by_name = defaultdict(list)
    for row in rows:
        by_name[row["name"]].append(row)
    recall, precision = [], []
    exact = unstable = failures = 0
    for group in by_name.values():
        if sorted(r["repeat"] for r in group) != list(range(30)):
            raise ValueError("unmatched repetitions")
        exact += all(x["exact"] for x in group)
        failures += any(x["error"] for x in group)
        unstable += (
            len(
                {
                    (
                        r["error"],
                        r["hits"],
                        json.dumps(r["extra"]),
                        json.dumps(r["missed"]),
                    )
                    for r in group
                }
            )
            > 1
        )
        # Equal weight per question. If the returned set varies, keep
        # the lowest measured score rather than picking a favorable reply.
        recall.append(
            min(
                0 if r["error"] else r["hits"] / (r["hits"] + len(r["missed"]))
                for r in group
            )
        )
        defined = [
            r["hits"] / (r["hits"] + len(r["extra"]))
            for r in group
            if not r["error"] and (r["hits"] or r["extra"])
        ]
        if len(defined) == len(group):
            precision.append(min(defined))
    if not recall:
        raise ValueError("empty group")
    return dict(
        questions=len(by_name),
        exact=exact,
        failed=failures,
        unstable=unstable,
        recall=mean(recall),
        precision=mean(precision) if precision else None,
        precision_n=len(precision),
    )


def threshold(refs, n):
    # Apply the error reduction to the unrounded rate, then round up ONCE.
    sizes = {r["questions"] for r in refs.values()}
    if len(sizes) != 1 or n <= 0 or min(sizes) <= 0:
        raise ValueError("inconsistent sample")
    total = sizes.pop()
    best = max(r["exact"] for r in refs.values())
    if not 0 <= best <= total:
        raise ValueError("invalid count")
    return ((total + best) * n + 2 * total - 1) // (2 * total)


def pct(value):
    return "undefined" if value is None else f"{100 * value:.2f}%"


def report(historical, rows, files):
    data = build(historical)["results"]
    if set(historical["tools"]) != {"cbm", "veins", "veins2"}:
        raise ValueError("unexpected tool set")
    tools = ["cbm", "veins", "veins2"]
    revision = rows[0]["revision"][:7]
    observed = [
        r
        for r in rows
        if r["event"] == "answer"
        and r["engine"] == "bloodgraph"
        and r["project"] == "typescript"
    ]
    cases = [x for x in historical["cases"] if x["set"] == "typescript"]
    full = historical["subjects"]["typescript"]["files"]
    out = [
        "# Historical quality guide · local only",
        "",
        "**Not a head-to-head ranking.** The report and local run differ in questions, source scope, oracle and output limits. No external binaries were rerun. No cross-host speed ratios are valid.",
        "",
        "## As reported, all tasks",
        "",
        "Embedded warm-question records only. A failed question is never exact. Recall is a question mean. Precision excludes undefined answers; its denominator is shown.",
        "",
        "| Tool | Exact | Failures | Recall | Precision (n) |",
        "|---|---:|---:|---:|---:|",
    ]
    for tool in tools:
        v = data["overall"]["reference"][tool]
        out.append(
            f"| {tool} | {v['exact']}/{v['questions']} | {v['failed']} | {pct(v['recall'])} | {pct(v.get('precision'))} ({v['precision_n']}) |"
        )
    out += [
        "",
        "## TypeScript task families",
        "",
        f"The report describes {full:,} files. Local build {revision} uses {len(files):,} manifest files. {sum(c['file'] in files for c in cases)}/{len(cases)} report questions name a path in that manifest. A shared path does not establish matching contents or answer keys.",
        "",
        "Counts below are exact questions. Local results must pass all 30 repeats. The local target halves the best reported error rate for that task and rounds up at the local sample size. It is a planning line, not a significance test.",
        "",
        "| Family | CBM | Veins | Veins 2 | Local 1 client | Local 8 clients | Local target |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    graph = []
    for group in sorted({c["group"] for c in cases}):
        cell = data["cell/typescript/" + group]
        refs = cell["reference"]
        scores = [f"{refs[t]['exact']}/{refs[t]['questions']}" for t in tools]
        if group in MAP.values():
            for clients in [1, 8]:
                q = quality(
                    r
                    for r in observed
                    if r["clients"] == clients and MAP[r["task"]] == group
                )
                n = q["questions"]
                scores.append(f"{q['exact']}/{n}")
                if group in ("callers", "callees"):
                    g = cell["target"]
                    graph.append(
                        f"| {group} | {clients} | {pct(q['recall'])} | {pct(g['recall'])} | {pct(q['precision'])} ({q['precision_n']}) | {pct(g['precision'])} | {q['failed']} | {q['unstable']} |"
                    )
            scores.append(f"{threshold(refs, n)}/{n}")
        else:
            scores.extend(["unmeasured"] * 3)
        out.append("| " + group + " | " + " | ".join(scores) + " |")
    out += [
        "",
        "## Graph diagnostic",
        "",
        "| Family | Clients | Recall | Target | Precision (n) | Target | Failures | Variable |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        *graph,
        "",
        "Local graph sets use eligible in-partition name/file pairs and the first page. Variable means disagreement across attempts; use the lowest question-level recall and precision, excluding precision unless defined on every attempt. Lookup is first location. Source checks raw declaration inclusion. No partial callback filtering is applied.",
        "",
        "The report used its own full-answer limits, five timed repetitions and different tools. Collect larger stratified local suites for reach, path, outline, text, high fan-in, vendor coverage and the remaining languages. Keep explicit refresh, freshness leases, warm RPC and one-shot costs separate. Missing cells cannot establish leadership.",
    ]
    return "\n".join(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    base = ROOT / ".build/semantic"
    raw = (base / "development.json").read_bytes()
    if (
        sha256(raw).hexdigest()
        != json.loads((base / "commitments.json").read_text())["development"]
    ):
        raise ValueError("development fingerprint mismatch")
    rows = read(args.run)
    analyze(rows, raw)
    manifest = ROOT / ".build/m1-src/manifest.json"
    if sha256(manifest.read_bytes()).hexdigest() != rows[0]["manifest"]:
        raise ValueError("manifest mismatch")
    files = json.loads(manifest.read_bytes())["typescript"]["files"]
    print(report(read_report(args.html), rows, files))
