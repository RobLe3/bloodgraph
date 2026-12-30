"""Read-only CodeGraph drift check. Inventory is never a parity score."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "colbymchenry/codegraph"
BASE = "84428f9836c126e8fff812c0e4bb592d0bc3f13f"
RELEASE = "1dd70eb2f9987e2110f8962557f467f6107a94ae"
SNAPSHOT = ROOT / "docs/codegraph-inventory.json"


def git(repo, *args):
    return sp.check_output(
        ["git", "--no-lazy-fetch", "-C", repo, *args], text=True, timeout=30
    ).strip()


def api(endpoint):
    return json.loads(
        sp.check_output(["gh", "api", "repos/" + UPSTREAM + endpoint], timeout=45)
    )


def section(text, heading):
    start = "## " + heading + "\n"
    if start not in text:
        raise ValueError(f"README section disappeared: {heading}")
    return text.split(start, 1)[1].split("\n## ", 1)[0].split("\n### ", 1)[0]


def names(pattern, text):
    return sorted(set(re.findall(pattern, text, re.M)))


def inventory(repo, rev):
    commit = git(repo, "rev-parse", "--verify", rev + "^{commit}")

    def read(name):
        return git(repo, "show", f"{commit}:{name}")

    raw = sp.check_output(
        ["git", "--no-lazy-fetch", "-C", repo, "show", f"{commit}:README.md"],
        timeout=30,
    )
    doc = raw.decode("utf8")
    cli = read("src/bin/codegraph.ts")
    cli_names = names(r"\.command\(['\"]([a-z-]+)", cli)
    for group in re.findall(r"for \(const direction of \[([^\]]+)\]", cli):
        cli_names += names(r"'([a-z-]+)'", group)
    languages = (
        read("src/types.ts").split("export const LANGUAGES = [", 1)[1].split("]", 1)[0]
    )
    tree = git(repo, "ls-tree", "-r", "--name-only", commit).splitlines()
    result = dict(
        revision=commit,
        readme_sha256=hashlib.sha256(raw).hexdigest(),
        readme_sections=names(r"^## (.+)$", doc),
        readme_languages=names(
            r"^\| ([^|]+?) \| [^\n]*`", section(doc, "Supported Languages")
        ),
        language_ids=names(r"'(\w+)'", languages),
        agents=names(r"^- \*\*(.+?)\*\*", section(doc, "Supported Agents")),
        readme_cli=names(r"^codegraph +([a-z][a-z-]*)", section(doc, "CLI Reference")),
        cli=sorted(set(cli_names)),
        mcp=names(r"name: ['\"](codegraph_\w+)", read("src/mcp/tools.ts")),
        sdk_method_candidates=names(
            r"^  (?:public )?(?:static )?(?:async )?(\w+)\(",
            read("src/index.ts")
            .split("export class CodeGraph {", 1)[1]
            .split("\n}", 1)[0],
        ),
        synthesis=[
            x.split("/")[-1]
            for x in tree
            if x.startswith("src/resolution/") and x.endswith("-synthesizer.ts")
        ],
        test_files=sum(
            p.startswith("__tests__/") and p.endswith(".test.ts") for p in tree
        ),
    )
    for k, v in result.items():
        if not v:
            raise ValueError(f"empty upstream inventory: {k}")
    return result


def changes(before, after):
    out = {}
    for k in sorted(before.keys() | after.keys()):
        old, new = before.get(k), after.get(k)
        if old == new:
            continue
        if isinstance(old, list) and isinstance(new, list):
            out[k] = {
                "added": sorted(set(new) - set(old)),
                "removed": sorted(set(old) - set(new)),
            }
        else:
            out[k] = {"from": old, "to": new}
    return out


def upstream():
    branch = api("")["default_branch"]
    head = api("/commits/" + branch)["sha"]
    release = api("/releases/latest")
    tag = release["tag_name"]
    release_sha = api("/commits/" + tag)["sha"]
    result = dict(branch=branch, head=head, release=tag, release_sha=release_sha)
    if head != BASE:
        diff = api(f"/compare/{BASE}...{head}")
        paths = [p["filename"] for p in diff["files"]]
        result.update(
            status=diff["status"],
            ahead=diff["ahead_by"],
            behind=diff["behind_by"],
            files=paths,
            possibly_truncated=len(paths) >= 300,
            readme_changed="README.md" in paths,
        )
    return result


def cli_gap(reference, help_text):
    commands = set()
    for entry in re.findall(r"^bloodgraph ([a-z|-]+)(?:\s|$)", help_text, re.M):
        commands.update(entry.split("|"))
    if not commands or "" in commands:
        raise ValueError("unrecognized Bloodgraph command list")
    return {
        "not_advertised": sorted(set(reference) - commands),
        "also_advertised": sorted(set(reference) & commands),
        "candidate_only": sorted(commands - set(reference)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=ROOT.parent / "codegraph")
    parser.add_argument(
        "--inventory", action="store_true", help="print only the pinned surface"
    )
    parser.add_argument(
        "--online",
        action="store_true",
        help="check GitHub main and latest release without fetching into Git",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="fail on unreviewed drift; not a release approval",
    )
    parser.add_argument(
        "--candidate",
        action="store_true",
        help="also inspect the locally built, trusted Bloodgraph --help",
    )
    args = parser.parse_args()
    base = inventory(args.repo, BASE)
    if args.inventory:
        print(json.dumps(base, indent=2, ensure_ascii=False))
        return
    saved = json.loads(SNAPSHOT.read_text())
    review = saved["review"]
    delta = changes(saved["development"], base)
    local = changes(base, inventory(args.repo, "HEAD"))
    release = changes(inventory(args.repo, RELEASE), base)
    result = dict(
        pinned_inventory_drift=delta,
        local_from_pin=local,
        release_to_development=release,
    )
    if args.candidate:
        help_text = sp.check_output(
            [ROOT / "dist/bloodgraph", "--help"], text=True, timeout=10
        )
        result["cli_names_only"] = cli_gap(base["cli"], help_text)
    drift = bool(delta or local)
    if args.online:
        latest = upstream()
        result["github"] = latest
        drift |= (
            latest["head"] != review["head"]
            or latest["release_sha"] != review["release_sha"]
            or latest["release"] != review["release"]
        )
    result["unreviewed_drift"] = drift
    result["parity"] = "not assessed by inventory"
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.strict and drift:
        sys.exit(1)


if __name__ == "__main__":
    main()
