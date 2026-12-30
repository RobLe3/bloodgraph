"""Prepare and freeze M1 inputs without invoking a candidate or comparator."""

import argparse
import json
import shutil
import subprocess as sp
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from pilot import PIN, ROOT

PROJECTS = {
    "codegraph": (PIN, "src"),
    "typescript": ("050880ce59e30b356b686bd3144efe24f875ebc8", "src"),
    "excalidraw": ("65d0ecd9010eb5aaba3e504ca7c5bf851e36489e", "packages"),
}
VENDOR = "commander"


def hashes(root):
    return {
        str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def build(dest, codegraph, inputs, oracle, node):
    compiler = oracle / "node_modules/typescript/lib/typescript.js"
    commander = oracle / "node_modules" / VENDOR
    if json.loads((commander / "package.json").read_text())["version"] != "14.0.3":
        raise ValueError("use dependencies from the pinned CodeGraph lockfile")
    manifest = {}
    for project, (pin, folder) in PROJECTS.items():
        repo = codegraph if project == "codegraph" else inputs / project
        target = dest / project
        target.mkdir()
        with TemporaryDirectory() as tmp:
            snapshot = Path(tmp)
            archive = sp.check_output(["git", "-C", repo, "archive", pin, folder])
            sp.run(["tar", "-xf", "-", "-C", snapshot], input=archive, check=True)
            for path in sorted((snapshot / folder).rglob("*")):
                rel = path.relative_to(snapshot)
                if (
                    not path.is_file()
                    or path.is_symlink()
                    or path.suffix not in {".ts", ".tsx", ".js", ".jsx"}
                    or path.name.endswith(
                        (".d.ts", ".test.ts", ".test.tsx", ".spec.ts", ".test.js")
                    )
                    or any(
                        p.startswith(".")
                        or p
                        in {
                            "__tests__",
                            "__fixtures__",
                            "testRunner",
                            "tests",
                            "fixtures",
                        }
                        for p in rel.parts
                    )
                ):
                    continue
                (target / rel).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(path, target / rel)
        if project == "codegraph":
            for js in (commander / "lib").glob("*.js"):
                out = target / "vendor" / VENDOR / js.name
                out.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(js, out)
        questions = json.loads(
            sp.check_output(
                [node, ROOT / "benchmarks/questions.cjs", compiler, target, project]
            )
        )
        manifest[project] = {
            "pin": pin,
            "files": hashes(target),
            "questions": questions,
        }
        print(
            project,
            len(manifest[project]["files"]),
            "files",
            len(questions),
            "questions",
            flush=True,
        )
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, required=True)
    parser.add_argument("--codegraph", type=Path, default=ROOT.parent / "codegraph")
    parser.add_argument("--inputs", type=Path, default=ROOT / ".build/inputs")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--node", default="node")
    args = parser.parse_args()
    args.dest.mkdir(parents=True)
    manifest = build(
        args.dest.resolve(),
        args.codegraph,
        args.inputs,
        args.oracle.resolve(),
        args.node,
    )
    data = json.dumps(manifest, sort_keys=True, indent=2).encode()
    (args.dest / "manifest.json").write_bytes(data)
    print("Manifest SHA-256:", sha256(data).hexdigest())


if __name__ == "__main__":
    main()
