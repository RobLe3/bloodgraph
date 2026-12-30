"""Prepare the second M2 source pool from Git blobs, without running any engines."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp

from m1 import ROOT, check_inputs, hashes

BASE = ROOT / ".build/round2"
SOURCE = BASE / "src"
SPLIT = BASE / "semantic"
MANIFEST = "47c72f50490ee02f73853b3fcf99a19a804c122a45e632f1815ff57ca96c4f14"
# Each local repository is a clone without a worktree. No package scripts run.
PINS = {
    "vite": ("vitejs/vite", "744c1c3c6a98234674b51a081467c4c17e16337f"),
    "core": ("vuejs/core", "c1031d139e39c0fded91ce4a8bb71c7d2b07c5ae"),
    "router": ("TanStack/router", "32e6d1dec41625a368fd2f477da6b97c7a04b0aa"),
    "ky": ("sindresorhus/ky", "1feef4d0774c3704a5bf1e36f3c9f4e10367b72a"),
}
COUNTS = {"vite": (30, 10), "core": (30, 10), "router": (15, 5)}


def verify(source):
    raw = (source / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != MANIFEST:
        raise ValueError("unexpected round two manifest")
    manifest = json.loads(raw)
    for project in COUNTS:
        target = source / project
        if (
            target.is_symlink()
            or any(p.is_symlink() for p in target.rglob("*"))
            or hashes(target) != manifest[project]["files"]
        ):
            raise ValueError("changed round two sources")


def eligible(repo, path):
    parts = path.parts
    if not parts or ".." in parts or path.is_absolute():
        return False
    if repo == "ky":
        if parts[0] != "source":
            return False
    elif len(parts) < 4 or parts[0] != "packages" or parts[2] != "src":
        return False
    if repo == "vite" and parts[1] != "vite":
        return False
    return (
        path.suffix in {".ts", ".js", ".tsx", ".jsx"}
        and not path.name.endswith(".d.ts")
        and not {"test", "spec", "bench"}.intersection(path.name.split(".")[1:-1])
        and not any(
            p.startswith((".", "__"))
            or p
            in {"test", "tests", "fixtures", "playground", "vendor", "node_modules"}
            for p in parts
        )
    )


def blobs(repo, folder):
    pin = PINS[repo][1]
    command = ["git", "-C", folder]
    listing = sp.check_output([*command, "ls-tree", "-rz", pin])
    files = []
    for line in listing.split(b"\0"):
        if not line:
            continue
        header, name = line.decode().split("\t", 1)
        mode, kind, oid = header.split()
        path = Path(name)
        if mode in {"100644", "100755"} and kind == "blob" and eligible(repo, path):
            files.append((oid, path))
    output = sp.check_output(
        [*command, "cat-file", "--batch"],
        input=b"".join((oid + "\n").encode() for oid, _ in files),
    )
    offset = 0
    for oid, path in files:
        end = output.index(b"\n", offset)
        key, kind, size = output[offset:end].decode().split()
        if key != oid or kind != "blob":
            raise ValueError("unexpected Git object")
        offset = end + 1
        data = output[offset : offset + int(size)]
        offset += int(size) + 1
        data.decode("utf8")
        yield path, data
    if offset != len(output):
        raise ValueError("invalid Git object stream")


def prepare(repos, dest, old):
    excluded = {h for entry in old.values() for h in entry["files"].values()}
    dest.mkdir(parents=True)
    spec = {}
    for project in COUNTS:
        target = dest / project
        sources = [project, "ky"] if project == "vite" else [project]
        for repo in sources:
            root = target if repo == project else target / "vendor" / repo
            for rel, data in blobs(repo, repos / repo):
                if sha256(data).hexdigest() in excluded:
                    continue
                file = root / rel
                file.parent.mkdir(parents=True, exist_ok=True)
                with file.open("xb") as stream:
                    stream.write(data)
        files = hashes(target)
        print(
            project,
            len(files),
            "files",
            sum(f.startswith("vendor/") for f in files),
            "vendor",
        )
        spec[project] = dict(
            pins={repo: PINS[repo][1] for repo in sources}, files=files, questions=[]
        )
    raw = json.dumps(spec, sort_keys=True, indent=2).encode()
    (dest / "manifest.json").write_bytes(raw)
    print("manifest", sha256(raw).hexdigest())
    verify(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=Path, default=BASE / "repos")
    parser.add_argument("--dest", type=Path, default=BASE / "src")
    parser.add_argument("--previous", type=Path, default=ROOT / ".build/m1-src")
    args = parser.parse_args()
    prepare(args.repos, args.dest, check_inputs(args.previous))
