"""Read-only terminal progress. No daemon, scheduler installation or repo writes."""

import argparse
from datetime import datetime
import json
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


def issues():
    # gh handles authenticated rate limits and pagination when installed.
    try:
        result = subprocess.run(
            ["gh", "api", "--paginate", "--slurp", API],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        pages = json.loads(result.stdout)
    except (FileNotFoundError, subprocess.CalledProcessError):
        pages = []
        while True:
            with urlopen(f"{API}&page={len(pages) + 1}", timeout=15) as response:
                page = json.load(response)
            pages.append(page)
            if len(page) < 100:
                break
    return {
        i["number"]: i["state"] == "closed" and i.get("state_reason") == "completed"
        for page in pages
        for i in page
        if "pull_request" not in i
    }


def gates(body):
    matches = re.findall(r"^- \[([ xX])\] M([1-6])\b", body, re.M)
    if sorted(n for _, n in matches) != list("123456"):
        raise ValueError("unexpected milestone checklist in #26")
    return [flag.lower() == "x" for flag, _ in matches]


def release():
    url = API.split("?")[0] + "/26"
    try:
        body = subprocess.check_output(
            ["gh", "api", url, "--jq", ".body"],
            text=True,
            timeout=30,
            stderr=subprocess.PIPE,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        with urlopen(url, timeout=15) as response:
            body = json.load(response)["body"]
    return gates(body)


def bar(name, values):
    total = len(values)
    if not total:
        return f"{name:<21} unavailable"
    done = sum(values)
    blocks = round(20 * done / total)
    return f"{name:<21} {'█' * blocks}{'░' * (20 - blocks)} {100 * done / total:5.1f}%  {done}/{total}"


def display(rows, milestones):
    if set(rows) != set(range(1, 26)):
        raise ValueError("unexpected M1 issue list")
    print(bar("Release gates M1–M6", milestones))
    print(bar("Bloodgraph M1", list(rows.values())))
    for name, ids in GROUPS.items():
        print(bar(name, [rows[n] for n in ids if n in rows]))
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
            display(issues(), release())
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
