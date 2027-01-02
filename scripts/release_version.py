"""Read-only stable promotion gate. Does not tag, install, fetch or run binaries."""

from pathlib import Path
import argparse
import json
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def versions(root):
    def one(pattern, file):
        matches = re.findall(pattern, (root / file).read_text(), re.M)
        if len(matches) != 1:
            raise ValueError(f"{file}: expected one product version")
        return matches[0]

    worker = tomllib.loads((root / "native/Cargo.toml").read_text())["package"]
    packages = tomllib.loads((root / "native/Cargo.lock").read_text())["package"]
    locked = [p for p in packages if p["name"] == "bloodgraph-worker"]
    if worker["name"] != "bloodgraph-worker" or len(locked) != 1:
        raise ValueError("expected one locked Bloodgraph worker")
    return {
        "Blood package": one(r'^\s*version: "([^"]+)"$', "package.blood"),
        "CLI source": one(r'^priv const VERSION: str = "([^"]+)"$', "src/main.blood"),
        "worker": worker["version"],
        "worker lock": locked[0]["version"],
        "Node SDK": json.loads((root / "sdk/node/package.json").read_text())["version"],
    }


def check(expected, observed):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", expected):
        raise ValueError("specify a stable X.Y.Z, not a tag, prerelease or index format")
    drift = [f"{k}={v}" for k, v in observed.items() if v != expected]
    if drift:
        raise ValueError(f"not ready for {expected}: " + ", ".join(drift))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stable", help="reject inconsistent/non-stable product versions")
    args = parser.parse_args()
    current = versions(ROOT)
    print(json.dumps(current, sort_keys=True))
    if args.stable is not None:
        try:
            check(args.stable, current)
        except ValueError as exc:
            parser.error(str(exc))
