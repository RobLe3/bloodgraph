"""Cross-check declarations on CodeGraph's upstream parser fixtures."""

from pathlib import Path
import argparse
import re
import json
import os
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
from pilot import ROOT, PIN, invoke, facts

EXTS = (".ts", ".tsx", ".js", ".jsx", ".rs", ".rb")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all",
        action="store_true",
        help="include every upstream kernel fixture with a documented extension",
    )
    parser.add_argument(
        "--node", help="compare development instead of the release, supplying Node 24"
    )
    args = parser.parse_args()
    source = Path(os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")).resolve()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        src = base / "source"
        src.mkdir()
        archive = sp.check_output(
            ["git", "-C", source, "archive", PIN, "__tests__/fixtures/kernel-parity"]
        )
        sp.run(["tar", "-xf", "-", "-C", src], input=archive, check=True)
        extensions = EXTS
        if args.all:
            doc = sp.check_output(
                ["git", "-C", source, "show", f"{PIN}:README.md"], text=True
            )
            section = (
                doc.split("## Supported Languages\n", 1)[1]
                .split("\n## ", 1)[0]
                .split("\n### ", 1)[0]
            )
            supported = {
                x
                for row in section.splitlines()
                if row.startswith("|")
                for x in re.findall(r"`(\.[a-zA-Z.]+)`", row.split("|")[2])
            }
            extensions = tuple(
                sorted(
                    x
                    for x in supported
                    if any(f.name.endswith(x) for f in src.rglob("*") if f.is_file())
                )
            )
            print(
                json.dumps(
                    {"unrepresented_extensions": sorted(supported - set(extensions))}
                )
            )
        for file in src.rglob("*"):
            if file.is_file() and not file.name.endswith(extensions):
                file.unlink()
        cg, bg = base / "codegraph", base / "candidate"
        shutil.copytree(src, cg)
        shutil.copytree(src, bg)
        home = base / "home"
        home.mkdir()
        ref_cmd = (
            [args.node, ROOT / ".build/oracle/dist/bin/codegraph.js"]
            if args.node
            else ["codegraph"]
        )
        invoke(ref_cmd + ["init", "--local-only", "-y", "."], cg, home)
        _, summary = invoke([ROOT / "dist/bloodgraph", "index"], bg, home)
        print(summary.strip())
        ref = facts(cg, False, extensions)
        actual = facts(bg, True, extensions)
        errors = 0
        for ext in extensions:
            a, b = actual[ext, "declarations"], ref[ext, "declarations"]
            expected_paths = {str(f.relative_to(src)) for f in src.rglob("*" + ext)}
            missing_paths = expected_paths - {row[4] for row in a}
            ref_missing = expected_paths - {row[4] for row in b}
            print(
                json.dumps(
                    {
                        "extension": ext,
                        "files": len(expected_paths),
                        "shared": len(a & b),
                        "candidate_only": len(a - b),
                        "reference_only": len(b - a),
                        "missing_paths": sorted(missing_paths),
                        "reference_missing": sorted(ref_missing),
                    }
                )
            )
            if not expected_paths or not a or a != b or missing_paths or ref_missing:
                errors += 1
        if errors:
            raise SystemExit(f"{errors} fixture groups differ or have missing coverage")


if __name__ == "__main__":
    main()
