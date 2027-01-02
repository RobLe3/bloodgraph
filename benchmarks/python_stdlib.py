"""Replay the January CPython positive pairs without executing the corpus."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

EXPECTED = "e85934a33d1ab44b306c83558504208dfce86fef0d4ff0cb286e4388ca15c1c3"


def capture(root, binary, files, home):
    identity = {name: sha256((binary / name).read_bytes()).hexdigest()
                for name in ("bloodgraph", "bloodgraph-worker")}
    result = json.loads(subprocess.check_output(
        [binary / "bloodgraph", "index", "--json"], cwd=root,
        env={"HOME": home, "PATH": ""}, timeout=120))
    with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
        version, = db.execute("PRAGMA user_version").fetchone()
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("invalid graph")
        paths = {r[0] for r in db.execute("SELECT path FROM files")}
        if paths != set(files) or result["incomplete"]:
            raise ValueError(f"incomplete coverage: {paths ^ set(files)}, {result}")
        calls = Counter(db.execute("""
            SELECT s.path,e.line,s.name,s.start,d.path,d.name,d.start
            FROM edges e JOIN symbols s ON s.id=e.src JOIN symbols d ON d.id=e.dst
            WHERE e.kind IN ('calls','callback_calls')"""))
    return calls, dict(format=version, binaries=identity, index=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("expected", "stdlib", "previous", "candidate", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--without-ssl", action="store_true",
                        help="diagnostic 683-file subset only; never full qualification")
    args = parser.parse_args()
    data = args.expected.read_bytes()
    if sha256(data).hexdigest() != EXPECTED:
        raise ValueError("unexpected reviewer manifest")
    manifest = json.loads(data)
    files = manifest["files"]
    if args.without_ssl:
        del files["ssl.py"]
    all_pairs = set(map(tuple, manifest["pairs"]))
    truth = {p for p in all_pairs if p[0] in files and p[3] in files}
    report = dict(manifest=EXPECTED, files=files, excluded=sorted(all_pairs - truth))
    args.out.mkdir(parents=True, exist_ok=False)
    for label, binary in (("previous", args.previous), ("candidate", args.candidate)):
        with TemporaryDirectory() as home:
            root = Path(home) / "copy"
            for name, digest in files.items():
                source = (args.stdlib / name).read_bytes()
                if sha256(source).hexdigest() != digest:
                    raise ValueError(f"source mismatch: {name}")
                dest = root / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(source)
            for name in (".gitignore", ".cbmignore"):
                (root / name).write_text("!vendor/\n!venv/\n")
            calls, info = capture(root, binary.resolve(), files, home)
        hits = truth & {(r[0], *r[2:]) for r in calls}
        report[label] = dict(info, missed=sorted(truth - hits))
        (args.out / (label + ".json")).write_text(json.dumps(sorted(calls.elements())))
        for external in (False, True):
            group = {p for p in truth if (p[0] != p[3]) == external}
            print(label, "imported" if external else "local", len(group & hits), "/", len(group))
        if label == "previous":
            baseline, before = hits, calls
    report.update(lost=sorted(baseline - hits), gained=sorted(hits - baseline),
                  removed_rows=sorted((before - calls).elements()),
                  added_rows=sorted((calls - before).elements()))
    (args.out / "comparison.json").write_text(json.dumps(report, indent=2))
    print("Selected pairs:", len(report["lost"]), "lost,", len(report["gained"]), "gained.")
    if report["lost"]:
        raise SystemExit("lost baseline pairs; inspect comparison.json")
    if hits != truth or report["excluded"]:
        raise SystemExit("incomplete positive control; not qualified")


if __name__ == "__main__":
    main()
