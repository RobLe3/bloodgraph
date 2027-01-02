"""Bloodgraph external benchmark. No installs, downloads or actions on existing indexes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import sqlite3
import subprocess as sp
import sys
import tempfile
import zipfile


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def unpack(src, dest):
    # Check the companion SHA-256 before launching the kit. Internal
    # hashes detect damage, not the authenticity of the outer archive.
    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        if len(set(names)) != len(names):
            raise ValueError("duplicate kit member")
        for name in names:
            if name.startswith("/") or "\\" in name or set(name.split("/")) & {"", ".", ".."}:
                raise ValueError("unexpected path in kit")
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))


def verify(root):
    manifest = root / "manifest.json"
    files = json.loads(manifest.read_bytes())
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*")
              if p.is_file() or p.is_symlink()}
    if manifest.is_symlink() or actual != set(files) | {"manifest.json"}:
        raise ValueError("unexpected or missing kit files; extract to an empty directory")
    for name, expected in files.items():
        p = root / name
        if not p.resolve().is_relative_to(root) or p.is_symlink() or sha(p) != expected:
            raise ValueError(f"kit file mismatch: {name}")
    print(f"Verified {len(files)} files. Manifest: {sha(manifest)}", flush=True)
    return sha(manifest)


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("verify", help="check kit and run scorer tests")
    for mode, help_text in [
        ("constructors", "C++17 constructor body and shadowing controls with clang++"),
        ("quick", "40 projects in each of two layouts, Python controls and edit guards"),
        ("sdk", "Node SDK initialization and live reader correctness"),
        ("depth", "language matrix, endpoint differences and dispatch against two pins"),
        ("prepare", "freeze three source snapshots for paired measurements"),
        ("paired", "paired cold indexes, MCP lookups and explicit edits"),
        ("fresh", "nine standard Bloodgraph freshness cells, 270 edits"),
    ]:
        sub = modes.add_parser(mode, help=help_text)
        sub.add_argument("--out", type=Path, required=True, help="new directory, never overwritten")
        if mode != "prepare":
            sub.add_argument("--bin-dir", type=Path, required=True, help="directory with both executables")
        if mode == "sdk":
            sub.add_argument("--macos-workspace", action="store_true",
                             help="require the optional local macOS SDK helper in every reader")
        if mode == "quick":
            sub.add_argument("--format", type=int, required=True)
            sub.add_argument("--previous", type=Path, help="prior result.json for case-by-case checks")
            sub.add_argument("--strict", action="store_true", help="fail on any incomplete coverage")
        elif mode not in ("fresh", "constructors"):
            sub.add_argument("--node", type=Path, required=True, help="Node 24 executable")
        if mode in ("prepare", "depth", "paired"):
            sub.add_argument("--builds", type=Path, required=True, help="contains release/ and development/")
        if mode == "prepare":
            sub.add_argument("--inputs", type=Path, required=True)
        if mode in ("paired", "fresh"):
            sub.add_argument("--source", type=Path, required=True, help="prepared snapshot directory")
        if mode == "paired":
            group = sub.add_mutually_exclusive_group(required=True)
            group.add_argument("--smoke", action="store_true", help="one trial, one client, no edits")
            group.add_argument("--full", action="store_true", help="long run, 10 trials and 30 warm rounds")
    return parser.parse_args()


def run(args, root, work):
    manifest = verify(root)
    scripts = root / "benchmarks"
    env = dict(PATH=os.environ["PATH"], HOME=str(work), TMPDIR=str(work), LC_ALL="C",
               GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0", CODEGRAPH_NO_DOWNLOAD="1",
               CODEGRAPH_NO_UPDATE_CHECK="1", CODEGRAPH_TELEMETRY="0", CODEGRAPH_NO_DAEMON="1")
    py = [sys.executable, "-B", "-E", "-s"]
    if args.mode == "verify":
        sp.run([*py, "-m", "unittest", "test_m1", "test_edit_score"], cwd=scripts, env=env, check=True)
        return
    out = args.out.absolute()
    try:
        out.mkdir(parents=True)
    except FileExistsError:
        raise SystemExit(f"choose a new --out directory: {out}") from None
    mode = args.mode
    metadata = dict(mode=mode, manifest=manifest, machine=platform.machine(),
                    system=platform.system(), kernel=platform.release(),
                    python=platform.python_version(), sqlite=sqlite3.sqlite_version)
    sys.path.insert(0, str(scripts))

    def record():
        (out / "run.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")

    def command(name, argv):
        print(f"Writing {name}", flush=True)
        with (out / name).open("xb") as stdout, (out / (name + ".log")).open("xb") as stderr:
            result = sp.run(argv, cwd=work, env=env, stdout=stdout, stderr=stderr)
        if result.returncode:
            raise SystemExit(f"{name} exited {result.returncode}; inspect {out} (including {name}.log)")

    if hasattr(args, "bin_dir"):
        bins = args.bin_dir.resolve(strict=True)
        def pair():
            return {n: sha(bins / n) for n in ("bloodgraph", "bloodgraph-worker")}
        metadata["binaries"] = pair()
    if hasattr(args, "node"):
        node = args.node.resolve(strict=True)
        metadata["node"] = sp.check_output([node, "-v"], env=env, text=True, cwd=work).strip()
        if not metadata["node"].startswith("v24."):
            raise ValueError("use Node 24")
        env["PATH"] = str(node.parent) + os.pathsep + env["PATH"]
    if hasattr(args, "builds"):
        from competitive import PINS
        refs = args.builds.resolve()
        metadata["pins"] = PINS
        metadata["commands"] = {}
        for label, rev in PINS.items():
            repo = refs / label
            if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, env=env, text=True).strip() != rev:
                raise ValueError(f"wrong {label} pin; expected {rev}")
            sp.run(["git", "diff", "--quiet", "HEAD", "--"], cwd=repo, env=env, check=True)
            metadata["commands"][label] = sha(repo / "dist/bin/codegraph.js")
        dev, release = refs / "development", refs / "release/dist"
        # Never select an existing installation on PATH.
        shim = work / "codegraph"
        shim.write_text("#!/bin/sh\nexec " + shlex.join([str(node), str(release / "bin/codegraph.js")]) + ' "$@"\n')
        shim.chmod(0o700)
        env.update(PATH=str(work) + os.pathsep + env["PATH"], CODEGRAPH_SRC=str(dev))
        common = ["--node", node, "--oracle", dev, "--release-dist", release]
        if mode != "prepare":
            common.extend(["--bin-dir", bins])
    record()
    if mode == "constructors":
        metadata["compiler"] = sp.check_output(
            ["clang++", "--version"], env=env, cwd=work, text=True, timeout=10
        ).splitlines()[0]
        record()
        command("constructors.jsonl", [*py, scripts / "cpp_constructors.py", "--bin-dir", bins])
    elif mode == "quick":
        from quickcheck import audit, compare
        result = out / "result.json"
        command("quick.txt", [sys.executable, "-I", "-B", root / "Bloodgraph-Quickcheck.zip",
                "--bg", bins / "bloodgraph", "--format", str(args.format),
                "--jobs", "1", "--guard", "--both", "--out", result])
        report = json.loads(result.read_bytes())
        summary = (compare(json.loads(args.previous.read_bytes()), report)
                   if args.previous else audit(report)[2])
        if report["format"] != args.format or report["assignments"]["sha256"] != metadata["binaries"]:
            raise ValueError("wrong binary pair or format")
        (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        print((out / "quick.txt").read_text())
        if args.strict and not summary["complete"]:
            raise SystemExit("strict coverage failed; results retained")
    elif mode == "sdk":
        if bins.name != "dist":
            raise ValueError("SDK check requires the candidate checkout's dist directory")
        metadata["sdk"] = sha(bins.parent / "sdk/node/index.js")
        if args.macos_workspace:
            if platform.system() != "Darwin":
                raise ValueError("the SDK workspace helper requires macOS")
            helper = bins.parent / "sdk/node/dist/workspace.node"
            metadata["workspace"] = sha(helper)
            env["BLOODGRAPH_SDK_MACOS"] = "1"
        record()
        for name, flags in [("open", []), ("live", ["--live"])]:
            command(name + ".jsonl", [node, scripts / "sdk-open.cjs", bins.parent, *flags])
        if args.macos_workspace and sha(helper) != metadata["workspace"]:
            raise ValueError("workspace helper changed during SDK trial")
    elif mode == "prepare":
        from m1 import MANIFEST, check_inputs
        command("prepare.txt", [*py, scripts / "prepare.py", "--codegraph", dev,
                "--inputs", args.inputs.resolve(), "--node", node, "--oracle", dev, "--dest", out / "source"])
        check_inputs(out / "source")
        metadata["inputs"] = MANIFEST
    elif mode == "depth":
        for name, script, flags in [
            ("links", "language_links", ["--diagnose"]), ("dispatch", "dispatch_sites", ["--diagnose"]),
            ("matrix", "language_depth", []), ("differences", "language_depth", ["--differences"]),
            ("cross-sites", "language_depth", ["--cross-sites"]),
        ]:
            command(name + ".csv", [*py, scripts / (script + ".py"), *common, *flags])
        command("mixed-sites.jsonl", [*py, scripts / "mixed_sites.py", *common])
    elif mode == "fresh":
        from m1 import MANIFEST, check_inputs
        source = args.source.resolve()
        check_inputs(source)
        metadata["inputs"] = MANIFEST
        record()
        command("fresh.csv", [*py, scripts / "edit_matrix.py", "--bin-dir", bins,
                "--source", source, "--evidence", out / "logs"])
    elif mode == "paired":
        from m1 import MANIFEST, check_inputs
        from timing_guard import exclusive
        import psutil
        if psutil.__version__ != "7.2.2":
            raise ValueError("paired measurements require psutil==7.2.2")
        source = args.source.resolve()
        check_inputs(source)
        if bins.name != "dist" or not (bins.parent / ".git").exists():
            raise ValueError("paired runs require dist in a candidate Git checkout")
        metadata.update(inputs=MANIFEST, smoke=args.smoke, psutil=psutil.__version__)
        record()
        options = ["--trials", "1", "--rounds", "1", "--clients", "1"] if args.smoke else []
        with exclusive(source.parent):
            command("lookup.jsonl", [*py, scripts / "m1.py", *common, "--candidate-root", bins.parent,
                                     "--source", source, *options])
            score = [*py, scripts / "score.py", out / "lookup.jsonl", "--source", source]
            if args.full:
                command("edits.jsonl", [*py, scripts / "edits.py", *common])
                score.extend(["--edits", out / "edits.jsonl"])
            command("summary.json", score)
    if "binaries" in metadata and metadata["binaries"] != pair():
        raise ValueError("candidate changed during run")
    metadata["execution_finished"] = True
    record()
    print(f"Results: {out}. Execution is not a release pass.")


if __name__ == "__main__":
    args = arguments()
    with tempfile.TemporaryDirectory(prefix="bg-benchmark-") as tmp:
        work = Path(tmp).resolve()
        src = Path(sys.argv[0]).resolve()
        if src.is_file() and zipfile.is_zipfile(src):
            root = work / "kit"
            unpack(src, root)
        else:
            root = Path(__file__).resolve().parent
        run(args, root, work)
