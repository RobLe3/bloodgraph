"""Reject lost answers or new endpoint errors in single-pass development runs."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path

from freeze import QUOTAS, TASKS
from load_score import observation
from m1 import ROOT, MANIFEST
import refresh
from score import ENGINES, read, unique


def checked(rows, raw, quotas):
    header = rows[0]
    split = json.loads(raw)
    if (
        header["event"] != "start"
        or header["clients"] != [1]
        or header["rounds"] != 1
        or header["profile"] not in ("compat", "native", "direct")
        or tuple(header["engines"]) not in (ENGINES, ("bloodgraph",))
        or "holdout" in header
        or header["development"] != sha256(raw).hexdigest()
        or header["manifest"] != split["manifest"]
        or set(split["projects"]) != set(quotas)
        or any(r["event"] not in ("answer", "score") for r in rows[1:])
    ):
        raise ValueError("expected a single-pass development replay")
    answers = unique(
        [r for r in rows[1:] if r["event"] == "answer"],
        ("engine", "project", "name", "clients", "repeat"),
    )
    result = {}
    for project, (n, _) in quotas.items():
        cases = split["projects"][project]["cases"]
        if len(cases) != n * len(TASKS) or any(
            sum(c["task"] == task for c in cases) != n for task in TASKS
        ):
            raise ValueError("unexpected task counts")
        for case in cases:
            for engine in header["engines"]:
                key = (engine, project, case["name"], 1, 0)
                if key not in answers:
                    raise ValueError("missing development answer")
                answer = answers.pop(key)
                observation([answer], case)
                if engine == "bloodgraph":
                    if case["task"] in ("callers", "callees"):
                        missed = answer["direct_missed"]
                        extra = answer["direct_extra"]
                        if (
                            not set(missed) <= set(case["targets"])
                            or set(extra) & set(case["targets"])
                            or len(missed) != len(set(missed))
                            or len(extra) != len(set(extra))
                            or answer["direct_exact"]
                            != (not answer["error"] and not missed and not extra)
                        ):
                            raise ValueError("inconsistent direct answer")
                    result[project, case["task"], case["name"]] = answer
    if answers:
        raise ValueError("unexpected development answers")
    return result


def compare(before, after):
    if before.keys() != after.keys():
        raise ValueError("changed question identities")
    for key, old in before.items():
        new = after[key]
        for field in ("exact", "located_source", "direct_exact"):
            if old.get(field) != new.get(field):
                yield key, field, "gain" if new.get(field) else "loss"
        if new["error"]:
            yield key, "error", "loss"
        if key[1] not in ("callers", "callees"):
            continue
        for field in ("missed", "extra", "direct_missed", "direct_extra"):
            earlier, later = set(old[field]), set(new[field])
            if later - earlier:
                yield key, field, "loss"
            if earlier - later:
                yield key, field, "gain"


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    runs = [read(args.previous), read(args.candidate)]
    a, b = [run[0] for run in runs]
    if any(a[k] != b[k] for k in ("manifest", "development", "profile")):
        raise ValueError("different inputs or profiles")
    folder, quotas = {
        MANIFEST: (ROOT / ".build/semantic", QUOTAS),
        refresh.MANIFEST: (refresh.SPLIT, refresh.COUNTS),
    }[a["manifest"]]
    raw = (folder / "development.json").read_bytes()
    if (
        sha256(raw).hexdigest()
        != json.loads((folder / "commitments.json").read_text())["development"]
    ):
        raise ValueError("development fingerprint mismatch")
    old, new = [checked(r, raw, quotas) for r in runs]
    for label, results in (("previous", old), ("candidate", new)):
        print(
            label,
            "exact",
            sum(r["exact"] for r in results.values()),
            "/",
            len(results),
            "located",
            sum(r.get("located_source", False) for r in results.values()),
        )
    changes = list(compare(old, new))
    for (project, task, name), field, direction in changes:
        print(direction, project, task, name, field)
    return any(direction == "loss" for _, _, direction in changes)


if __name__ == "__main__":
    raise SystemExit(main())
