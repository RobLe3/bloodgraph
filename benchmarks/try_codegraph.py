"""Run one isolated Bloodgraph lookup on the pinned public CodeGraph sample."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

from m1 import MANIFEST
from pilot import PIN, ROOT


def snapshot(base):
    manifest = base / "manifest.json"
    if base.is_symlink() or manifest.is_symlink():
        raise ValueError("unexpected manifest link")
    data = manifest.read_bytes()
    if sha256(data).hexdigest() != MANIFEST:
        raise ValueError("unrecognized public manifest")
    sample = json.loads(data)["codegraph"]
    if sample["pin"] != PIN:
        raise ValueError("unexpected CodeGraph revision")
    return sample["files"]


def copy_sources(source, dest, files):
    dest.mkdir()
    if source.is_symlink():
        raise ValueError("source root is a link")
    for name, digest in files.items():
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("unexpected input path")
        item = source
        for part in path.parts:
            item = item / part
            if item.is_symlink():
                raise ValueError("source link")
        if not item.is_file():
            raise ValueError("not a file")
        data = item.read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"source digest mismatch: {name}")
        out = dest / path
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as stream:
            stream.write(data)


def trial(command, symbol):
    base = ROOT / ".build/m1-src"
    files = snapshot(base)
    with TemporaryDirectory(prefix="bg-public-") as tmp:
        work = Path(tmp) / "sample"
        home = Path(tmp) / "home"
        home.mkdir()
        copy_sources(base / "codegraph", work, files)
        (work / ".gitignore").write_text("!vendor/\n")

        def run(*args):
            return sp.check_output(
                [ROOT / "dist/bloodgraph", *args],
                cwd=work,
                env={"HOME": str(home), "TMPDIR": tmp, "PATH": "/usr/bin:/bin"},
                timeout=90,
                text=True,
            )

        report = json.loads(run("index"))
        if report["incomplete"] or report["files"] != len(files):
            raise ValueError("incomplete sample")
        return run(command, symbol)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=["query", "node", "callers", "callees", "impact"]
    )
    parser.add_argument("symbol")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z_$][a-zA-Z_0-9$]*", args.symbol):
        parser.error("use one simple identifier")
    print(trial(args.command, args.symbol), end="")
