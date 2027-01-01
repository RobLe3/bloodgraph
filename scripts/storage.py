"""Preview or retire old, reproducible Bloodgraph Cargo intermediates only."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import time

ROOT = Path(__file__).resolve().parents[1]
KEEP = 4
HOUR = 3600
TAG = b"Signature: 8a477f597d28d172789f06886806bc55"
ROLES = {
    "bloodgraph-worker": ("bin-bloodgraph-worker", "test-bin-bloodgraph-worker"),
    "codegraph-kernel": ("lib-codegraph_kernel", "run-build-script-build-script-build"),
}


def regular(path):
    try:
        info = path.lstat()
        return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and path.resolve() == path)
    except (OSError, RuntimeError):
        return False


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def retained(root):
    # A worker may be the only copy of a comparison binary. Only retire
    # a cached copy if a separate, manifest-backed worker still matches.
    evidence = root / ".build"
    copies = defaultdict(list)
    if evidence.resolve() != evidence:
        return copies
    for manifest in evidence.glob("*/evidence.json"):
        if not regular(manifest):
            continue
        try:
            records = json.loads(manifest.read_text())
        except (ValueError, OSError):
            continue
        if not isinstance(records, dict):
            continue
        for name, sha in records.items():
            part = Path(name)
            if (not part.is_absolute() and ".." not in part.parts
                    and part.parts[-2:] == ("dist", "bloodgraph-worker")
                    and isinstance(sha, str) and re.fullmatch("[a-f0-9]{64}", sha)):
                copies[sha].append(manifest.parent / part)
    return copies


@contextmanager
def locked(root):
    # Fail closed on unfamiliar Cargo layouts. Never create a lock or
    # follow a redirected target directory.
    import fcntl
    release = root / "native/target/release"
    tag = release.parent / "CACHEDIR.TAG"
    if not regular(tag) or not tag.read_bytes().startswith(TAG) or release.resolve() != release:
        raise ValueError("unrecognized Cargo target")
    with ExitStack() as stack:
        for name in (".cargo-lock", ".cargo-build-lock", ".cargo-artifact-lock"):
            lock = release / name
            if not regular(lock):
                raise ValueError("missing or unsafe Cargo lock")
            f = stack.enter_context(lock.open("r+b"))
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield release


def outputs(folder, role):
    out = folder / "out"
    key = folder.name
    if role == "bin-bloodgraph-worker":
        return [out / "bloodgraph_worker"]
    if role == "test-bin-bloodgraph-worker":
        return [out / ("bloodgraph_worker-" + key)]
    if role == "lib-codegraph_kernel":
        return [out / ("libcodegraph_kernel-" + key + ".rlib")]
    marker = folder / "run/root-output"
    if not regular(marker) or marker.read_text().strip() != str(out):
        return []
    return sorted(p for p in out.iterdir() if re.fullmatch(
        r"libtree-sitter-[a-z0-9_-]+\.a|[a-f0-9]{16}-[a-zA-Z0-9_-]+\.o", p.name))


def candidates(release, cutoff):
    groups = defaultdict(list)
    for package, roles in ROLES.items():
        parent = release / "build" / package
        if parent.resolve() != parent or not parent.is_dir():
            continue
        for folder in parent.iterdir():
            if not re.fullmatch("[a-f0-9]{16}", folder.name) or folder.resolve() != folder:
                continue
            if not all((folder / p).is_dir() and not (folder / p).is_symlink()
                       for p in ("out", "fingerprint")):
                continue
            for role in roles:
                stamp = folder / "fingerprint" / role
                meta = stamp.with_suffix(".json")
                if not regular(stamp) or not regular(meta):
                    continue
                try:
                    record = json.loads(meta.read_text())
                except ValueError:
                    continue
                if not isinstance(record, dict) or not {"rustc", "target", "profile"} <= record.keys():
                    continue
                files = outputs(folder, role)
                if files and all(map(regular, files)):
                    latest = max(p.stat().st_mtime for p in [folder, stamp, meta, *files])
                    groups[role].append((latest, stamp, files))
    for role, entries in groups.items():
        for latest, stamp, files in sorted(entries, reverse=True)[KEEP:]:
            if latest < cutoff:
                yield role, stamp, files


def prune(root, *, apply=False, age=24, verbose=False):
    if age < 1:
        raise ValueError("minimum age is one hour")
    counts, sizes = Counter(), Counter()
    backups = retained(root)
    with locked(root) as release:
        for role, stamp, files in candidates(release, time.time() - age * HOUR):
            if role == "bin-bloodgraph-worker":
                sha = digest(files[0])
                if not any(regular(p) and digest(p) == sha for p in backups.get(sha, ())):
                    continue
            size = sum(p.stat().st_size for p in files)
            if verbose:
                print(stamp.parent.parent.relative_to(root), role, size)
            if apply:
                if not all(map(regular, [stamp, *files])):
                    raise ValueError("cache changed during cleanup")
                # Invalidate first: even an interruption forces regeneration.
                stamp.unlink()
                for path in files:
                    path.unlink()
            counts[role] += 1
            sizes[role] += size
    return counts, sizes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="delete only eligible cached outputs")
    parser.add_argument("--hours", type=int, default=24, help="minimum age in hours (default: 24)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    before = shutil.disk_usage(ROOT).free
    try:
        counts, sizes = prune(ROOT, apply=args.apply, age=args.hours, verbose=args.verbose)
    except (OSError, ValueError, ImportError) as error:
        parser.exit(1, f"Cleanup stopped: {error}\n")
    print("Retired" if args.apply else "Preview only", f"({args.hours}h, keep newest {KEEP} per kind)")
    for role in sorted(counts):
        print(f"{role}: {counts[role]} builds, {sizes[role]/2**30:.2f} GiB")
    print(f"Logical total: {sizes.total()/2**30:.2f} GiB")
    if args.apply:
        print(f"Filesystem free-space change: {(shutil.disk_usage(ROOT).free-before)/2**30:+.2f} GiB")


if __name__ == "__main__":
    main()
