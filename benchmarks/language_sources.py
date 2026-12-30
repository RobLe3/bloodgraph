"""Verify pinned compiler and specification texts for offline review. Never execute."""

from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
import argparse
import re

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".build/language-study"


def check(line, fetch):
    repo, revision, rel, digest = line.split("\t")
    if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9-]+", repo) or not re.fullmatch(
        "[0-9a-f]{40}", revision
    ):
        raise ValueError("invalid project or revision")
    if not re.fullmatch(r"[a-zA-Z0-9_./-]+", rel) or any(
        p in {"", ".", ".."} for p in rel.split("/")
    ):
        raise ValueError("invalid source path")
    path = CACHE / repo.split("/")[1] / rel
    if not path.resolve().is_relative_to(CACHE.resolve()):
        raise ValueError("source outside cache")
    exists = path.is_file()
    if exists:
        data = path.read_bytes()
    elif fetch:
        url = f"https://raw.githubusercontent.com/{repo}/{revision}/{rel}"
        with urlopen(url, timeout=30) as response:
            data = response.read(12 * 1024 * 1024)
    else:
        raise ValueError(f"{repo}/{rel} missing: run with --fetch")
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"{repo}/{rel}: source mismatch")
    if not exists:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)
    return len(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    entries = Path(__file__).with_name("language-sources.tsv").read_text().splitlines()
    if not entries or len(entries) != len(set(entries)):
        raise ValueError("empty or duplicate source list")
    total = sum(check(row, args.fetch) for row in entries)
    print(f"{len(entries)} pinned texts verified ({total} bytes)")
