"""Recheck the January positive-pair controls, never execute packet code."""

import argparse
import csv
import gzip
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from call_scope import facts
from m1 import ROOT, check_inputs

PACKET = "f320b423f4819e6c684b68a0472be3f2612cfdb82b6b7dfc4bfc5423a0b12b4d"


def digest(data):
    return sha256(data).hexdigest()


def read_kit(path):
    raw = path.read_bytes()
    if digest(raw) != PACKET:
        raise ValueError("unexpected improvement kit")
    with ZipFile(BytesIO(raw)) as z:
        prefix = "Bloodgraph-Improvement-Kit/"
        parts = {p.removeprefix(prefix): z.read(p) for p in z.namelist()}
    manifest = dict(reversed(line.split(None, 1)) for line in
                    parts.pop("SHA256SUMS").decode().splitlines())
    if manifest != {p: digest(data) for p, data in parts.items()}:
        raise ValueError("invalid packet manifest")
    return parts


def index(binary, folder, files):
    with TemporaryDirectory() as home:
        work = Path(home) / "copy"
        work.mkdir()
        for name, checksum in files.items():
            src = folder / name
            if src.is_symlink() or not src.resolve().is_relative_to(folder.resolve()):
                raise ValueError(f"untrusted input {name}")
            data = src.read_bytes()
            if digest(data) != checksum:
                raise ValueError(f"input mismatch: {name}")
            target = work / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (work / ".gitignore").write_text("!vendor/\n!venv/\n")
        result = json.loads(subprocess.check_output(
            [binary, "index", "--json"], cwd=work, env={"HOME": home, "PATH": ""},
            timeout=180))
        if result["incomplete"] or result["files"] != len(files):
            raise ValueError(f"unexpected file coverage: {result}")
        with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("database failed quick_check")
            sites = facts(db, True, files, owners=True)[2]
        return {(p, *endpoints) for p, _, *endpoints in sites}


def identities(rows):
    for row in csv.DictReader(StringIO(rows.decode())):
        yield (row["caller_file"], row["caller"], int(row["caller_definition_line"]),
               row["callee_file"], row["callee"], int(row["callee_definition_line"])), row


def measure(expected, observed):
    return {"hit": len(expected & observed), "total": len(expected),
            "missing": sorted(expected - observed)}


def javascript(data, sources, binary):
    manifest = check_inputs(sources)
    baseline, exclusive, consensus, selected, observed = (set() for _ in range(5))
    for key, row in identities(gzip.decompress(data["js-ts-all.csv.gz"])):
        pair = (row["project"], *key)
        selected.add(pair)
        if row["bg"] == "1":
            baseline.add(pair)
            if row["peers_found"] == "0":
                exclusive.add(pair)
        elif row["peers_found"] == "3":
            consensus.add(pair)
    if list(map(len, (selected, baseline, exclusive, consensus))) != [37624, 37476, 107, 35]:
        raise ValueError("changed JS/TS control")
    for project, spec in manifest.items():
        seen = index(binary, sources / project, spec["files"])
        observed.update((project, *pair) for pair in seen)
    return dict(all=measure(selected, observed), preserved=measure(baseline, observed),
                exclusive=measure(exclusive, observed), consensus=measure(consensus, observed),
                gains=sorted((observed & selected) - baseline))


def python(data, folder, binary):
    ref = json.loads(data["cpython-reference.json"])
    files = ref["files"].copy()
    # Only the known missing source can be excluded. A mismatched source
    # never counts as a match. Missing coverage always fails the full gate.
    if not (folder / "ssl.py").exists():
        del files["ssl.py"]
    selected = set(map(tuple, ref["pairs"]))
    eligible = {p for p in selected if p[0] in files and p[3] in files}
    forms = dict(identities(data["python-imports.csv"]))
    if set(forms) != {p for p in selected if p[0] != p[3]}:
        raise ValueError("unexpected import identities")
    seen = index(binary, folder, files)
    groups = {"local": eligible - forms.keys(), "imported": eligible & forms.keys()}
    for call in ("bare", "module"):
        for path in ("absolute", "relative"):
            groups[call + "_" + path] = {p for p in groups["imported"]
                                         if forms[p]["call_form"] == call
                                         and forms[p]["path_form"] == path}
    return dict(files=len(files), excluded=sorted(selected - eligible),
                unscored=len(seen - selected),
                **{name: measure(group, seen) for name, group in groups.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--stdlib", required=True, type=Path)
    parser.add_argument("--bin-dir", required=True, type=Path)
    args = parser.parse_args()
    data = read_kit(args.kit)
    folder = args.bin_dir.resolve()

    def hashes():
        return {name: digest((folder / name).read_bytes())
                for name in ("bloodgraph", "bloodgraph-worker")}

    build = hashes()
    js = javascript(data, args.source, folder / "bloodgraph")
    py = python(data, args.stdlib, folder / "bloodgraph")
    if hashes() != build:
        raise ValueError("build changed during replay")
    passed = not (js["all"]["missing"] or py["excluded"] or
                  py["local"]["missing"] or py["imported"]["missing"])
    print(json.dumps(dict(packet=PACKET, build=build, javascript=js, python=py,
                          passed=passed), indent=2))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
