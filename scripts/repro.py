"""Rebuild trusted HEAD in two temporary directories. Do not install or publish."""

import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tarfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ("bloodgraph", "bloodgraph-worker")


def inspect_pair(folder, locations):
    result = {}
    for tool in TOOLS:
        path = folder / tool
        if path.is_symlink() or not path.is_file() or not os.access(path, os.X_OK):
            raise ValueError(f"{tool}: expected a regular executable")
        data = path.read_bytes()
        if not data:
            raise ValueError(f"{tool}: empty file")
        result[tool] = dict(
            bytes=len(data),
            sha256=sha256(data).hexdigest(),
            paths={
                label: data.count(os.fsencode(value))
                for label, value in locations.items()
            },
        )
    return result


def compare(first, second):
    if set(first) != set(TOOLS) or set(second) != set(TOOLS):
        raise ValueError("incomplete pair")
    for name in TOOLS:
        keys = first[name]["paths"].keys()
        if not keys or keys != second[name]["paths"].keys():
            raise ValueError("unmatched path checks")
    return {
        name: dict(
            identical=first[name]["sha256"] == second[name]["sha256"],
            known_paths_absent=not any(
                any(report[name]["paths"].values()) for report in (first, second)
            ),
        )
        for name in TOOLS
    }


def rebuild(archive, work, reference):
    work.mkdir()
    with tarfile.open(archive, "r:") as tree:
        tree.extractall(work, filter="data")
    env = os.environ.copy()
    for key in (
        "CARGO_TARGET_DIR",
        "RUSTFLAGS",
        "CARGO_ENCODED_RUSTFLAGS",
        "RUSTC_WRAPPER",
        "RUSTC_WORKSPACE_WRAPPER",
    ):
        env.pop(key, None)
    # Map the more specific paths last. Use separate arguments even for paths with spaces.
    cargo = Path(env.get("CARGO_HOME", Path.home() / ".cargo")).resolve()
    env["CARGO_ENCODED_RUSTFLAGS"] = "\x1f".join(
        f"--remap-path-prefix={src}={dest}"
        for src, dest in (
            (Path.home(), "/build/home"),
            (cargo, "/build/cargo"),
            (work, "/build/source"),
        )
    )
    # The kernel is a path dependency outside native/. Keep the Cargo
    # workspace above both crates so that moving this checkout does not
    # change the dependency identity. Only touch the temporary export.
    with (work / "Cargo.toml").open("x") as workspace:
        workspace.write(
            '[workspace]\nresolver = "2"\nmembers = ["native"]\nexclude = [".build"]\n'
        )
    lock = (work / "native/Cargo.lock").read_bytes()
    with (work / "Cargo.lock").open("xb") as target:
        target.write(lock)
    env["CODEGRAPH_SRC"] = str(reference)
    env["CARGO_TARGET_DIR"] = str(work / "native/target")
    sp.run(["make", "all"], cwd=work, env=env, stdout=sys.stderr, check=True)
    if (work / "Cargo.lock").read_bytes() != lock:
        raise ValueError("lock changed during build")
    result = inspect_pair(
        work / "dist", dict(home=Path.home(), checkout=work, cargo=cargo)
    )
    # Exercise a copied executable pair without registering a client.
    sp.run(
        [sys.executable, work / "tests/distribution.py", "--current", work / "dist"],
        cwd=work,
        check=True,
        stdout=sys.stderr,
    )
    return result


def replay(first, expected, ordinary, previous, reference):
    """Test the remapped pair, not a subsequent ordinary build."""
    current = first / "dist"
    folders = [current, ordinary, previous]
    before = [inspect_pair(p, {}) for p in folders]
    verify_inputs(before, expected)
    lifecycle = sp.run(
        [
            sys.executable,
            ROOT / "tests/distribution.py",
            "--current",
            current,
            "--previous",
            previous,
            "--compatible",
            ordinary,
        ],
        capture_output=True,
        text=True,
    )
    print(lifecycle.stdout, lifecycle.stderr, file=sys.stderr)
    lifecycle.check_returncode()
    if "skipped" in lifecycle.stderr or lifecycle.stderr.count(" ... ok") < 4:
        raise ValueError("incomplete distribution checks")
    graph = sp.check_output(
        [
            sys.executable,
            ROOT / "benchmarks/graph_equivalence.py",
            "--previous",
            ordinary,
            "--candidate",
            current,
            "--repo",
            reference,
        ],
        text=True,
    )
    rows = list(csv.DictReader(graph.splitlines()))
    if sorted(row["project"] for row in rows) != [
        "codegraph",
        "excalidraw",
        "matrix",
        "typescript",
    ]:
        raise ValueError("incomplete graph comparison")
    if before != [inspect_pair(p, {}) for p in folders]:
        raise ValueError("build changed during lifecycle checks")
    return dict(
        lifecycle_tests=lifecycle.stderr.count(" ... ok"),
        graph_tables=rows,
        digests={
            label: {name: pair[name]["sha256"] for name in TOOLS}
            for label, pair in zip(
                ("remapped", "ordinary", "previous"), before, strict=True
            )
        },
    )


def verify_inputs(pairs, expected):
    clean, ordinary, previous = pairs
    for name in TOOLS:
        if clean[name]["sha256"] != expected[name]["sha256"]:
            raise ValueError("rebuilt pair changed before replay")
    if len({pair[TOOLS[1]]["sha256"] for pair in pairs}) != 3:
        raise ValueError("supply three distinct workers")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        type=Path,
        help="check an existing binary directory for local path strings only",
    )
    parser.add_argument(
        "--ordinary", type=Path, help="trusted development pair of the same format"
    )
    parser.add_argument(
        "--previous", type=Path, help="trusted pair requiring migration"
    )
    args = parser.parse_args()
    if bool(args.ordinary) != bool(args.previous) or (args.check and args.previous):
        parser.error("--ordinary and --previous must be used together without --check")
    if args.check:
        result = inspect_pair(
            args.check,
            dict(
                home=Path.home(),
                checkout=ROOT,
                cargo=Path(
                    os.environ.get("CARGO_HOME", Path.home() / ".cargo")
                ).resolve(),
            ),
        )
        print(json.dumps(result, indent=2))
        return int(any(any(v["paths"].values()) for v in result.values()))
    revision = sp.check_output(
        ["git", "rev-parse", "--verify", "HEAD^{commit}"], cwd=ROOT, text=True
    ).strip()
    reference = Path(
        os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")
    ).resolve()
    with TemporaryDirectory(prefix="bloodgraph-repro-") as tmp:
        base = Path(tmp).resolve()
        archive = base / "source.tar"
        sp.run(
            ["git", "archive", "--format=tar", "-o", archive, revision],
            cwd=ROOT,
            check=True,
        )
        a, b = [
            rebuild(archive, base / name, reference)
            for name in ("first", "second-checkout")
        ]
        verdict = compare(a, b)
        report = dict(revision=revision, first=a, second=b, checks=verdict)
        passed = all(all(v.values()) for v in verdict.values())
        if passed and args.previous:
            report["replay"] = replay(
                base / "first",
                a,
                args.ordinary.resolve(),
                args.previous.resolve(),
                reference,
            )
        print(json.dumps(report, indent=2))
        return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
