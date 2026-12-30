"""Cross-check declarations on CodeGraph's upstream parser fixtures."""

from pathlib import Path
import json
import os
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
from pilot import ROOT, PIN, invoke, facts

EXTS = (".ts", ".tsx", ".js", ".jsx", ".rs", ".rb")


def main():
    source = Path(os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")).resolve()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        src = base / "source"
        src.mkdir()
        archive = sp.check_output(
            ["git", "-C", source, "archive", PIN, "__tests__/fixtures/kernel-parity"]
        )
        sp.run(["tar", "-xf", "-", "-C", src], input=archive, check=True)
        for file in src.rglob("*"):
            if file.is_file() and file.suffix not in EXTS:
                file.unlink()
        cg, bg = base / "codegraph", base / "candidate"
        shutil.copytree(src, cg)
        shutil.copytree(src, bg)
        home = base / "home"
        home.mkdir()
        invoke(["codegraph", "init", "--local-only", "-y", "."], cg, home)
        _, summary = invoke([ROOT / "dist/bloodgraph", "index"], bg, home)
        print(summary.strip())
        ref = facts(cg, False, EXTS)
        actual = facts(bg, True, EXTS)
        errors = 0
        for ext in EXTS:
            a, b = actual[ext, "declarations"], ref[ext, "declarations"]
            expected_paths = {str(f.relative_to(src)) for f in src.rglob("*" + ext)}
            missing_paths = expected_paths - {row[4] for row in a}
            print(
                json.dumps(
                    {
                        "extension": ext,
                        "files": len(expected_paths),
                        "shared": len(a & b),
                        "candidate_only": len(a - b),
                        "reference_only": len(b - a),
                        "missing_paths": sorted(missing_paths),
                    }
                )
            )
            if not expected_paths or not a or a != b or missing_paths:
                errors += 1
        if errors:
            raise SystemExit(f"{errors} fixture groups differ or have missing coverage")


if __name__ == "__main__":
    main()
