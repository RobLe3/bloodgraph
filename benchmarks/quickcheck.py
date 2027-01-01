"""Audit two complete Quickcheck JSON reports; this never runs a ZIP."""
import argparse
from collections import Counter
import json
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def audit(report):
    """Retain case identities, including which negative controls stayed clear."""
    require(report["regressions_vs_114"] == [], "114 guard did not pass")
    fmt = report["format"]
    edits, assignments = report["regression"], report["assignments"]
    require(edits["format"] == assignments["format"] == fmt, "format mismatch")
    for binary in ("bloodgraph", "bloodgraph-worker"):
        require(edits["sha256"][binary] == assignments["sha256"][binary], "pair changed")
    require(edits["passed"] and edits["sync_matches"] == edits["sync_tests"] == 22,
            "cross-language edits")
    require(assignments["sync_matches_clean"] and assignments["restore_matches_initial"],
            "assignment sync")
    expected, passed = {}, set()

    def record(key, target, correct):
        require(key not in expected, f"duplicate case {key}")
        expected[key] = target
        if correct:
            passed.add(key)

    for scope in report["scope"]:
        require(len(scope["results"]) == 12, "scope sample")
        for r in scope["results"]:
            require(r["exact"] and r["observed"] == [r["expected"]], "scope regression")
            record(("scope", scope["reverse_creation"], r["case"]), r["expected"], True)
    require(len(report["scope"]) == 2, "both file orders required")
    counts = {}
    for row in assignments["states"]:
        state = row["state"]
        want, got = row["expected"], row["observed"]
        require(set(want) == set(got) and len(want) == 16 and
                sum(map(bool, want.values())) == 12, "assignment workload")
        for name, targets in want.items():
            require(not got[name] or targets == got[name], f"unexpected target: {state}/{name}")
            record(("python", state, name), targets, targets == got[name])
        counts[state] = sum(bool(t) and t == got[k] for k, t in want.items())
    require(set(counts) == {"initial", "swapped", "clean", "restored"}, "assignment states")
    layouts = {}
    projects = set()
    for row in report["language"]:
        lang, layout = row["language"], row["variant"]
        require(not row["diagnostics"], f"diagnostics: {lang}")
        require({a["kind"] for a in row["answers"]} ==
                {"local", "unique", "duplicate_name", "noncall"}, f"incomplete: {lang}")
        record(("manifest", layout, lang), row["git"], True)
        projects.add(lang)
        exact = sum(a["status"] == "exact" for a in row["answers"] if a["kind"] != "noncall")
        clear = row["noncall"] == "clear"
        require(exact == row["exact_calls"] and row["all_checks"] == (exact == 3 and clear),
                f"counts do not match cases: {lang}")
        stats = layouts.setdefault(layout, Counter())
        stats["projects"] += row["all_checks"]
        stats["calls"] += row["exact_calls"]
        stats["symbols"] += row["definitions"] == 8
        missing = set(filter(None, row["missing_definitions"].split(" | ")))
        require(8 - len(missing) == row["definitions"], f"definitions: {lang}")
        for a in row["answers"]:
            require(a["status"] in {"exact", "clear", "missing", "unavailable", "unscored"},
                    f"wrong target: {lang}/{a['kind']}")
            status = a["status"]
            require(row[a["kind"]] == status and
                    (a["observed"] == a["expected"] if status == "exact" else not a["observed"]),
                    f"mismatched observation: {lang}/{a['kind']}")
            record(("language", layout, lang, a["kind"], a["caller"]), a["expected"],
                   a["status"] in {"exact", "clear"})
    require(set(layouts) == {"duplicate", "distinct"} and len(projects) == 40
            and len(report["language"]) == 80, "both 40-project layouts required")
    return expected, passed, dict(format=fmt, worker=assignments["sha256"]["bloodgraph-worker"],
                                  layouts=layouts, python=counts, complete=report["complete"])


def compare(old, new):
    before, keep, _ = audit(old)
    after, current, summary = audit(new)
    require(before == after, "case identities, input trees or expectations changed")
    require(not keep - current, f"lost answers: {sorted(keep-current)}")
    previous = {(r["variant"], r["language"]): r for r in old["language"]}
    def missing(row):
        return set(filter(None, row["missing_definitions"].split(" | ")))

    for r in new["language"]:
        base = previous[r["variant"], r["language"]]
        require(missing(r) <= missing(base), f"lost definition: {r['language']}")
    return dict(**summary, recovered=sorted(current - keep))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(json.loads(args.baseline.read_bytes()),
                             json.loads(args.candidate.read_bytes())), sort_keys=True))
