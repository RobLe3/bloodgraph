"""Controlled MCP checks for all seven language routes, not a timing benchmark."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from language_cells import EXTENSIONS, compile_examples
from m1 import ROOT, references
from semantic import run

# Authored local graph: chain, branching, diamond, fan-in, and an isolated decoy.
# Exclude empty neighborhoods from graph requests: a missing index is not evidence.
OUT = ((), (), (0,), (1, 0), (0, 2, 3), (2, 3), (4,), (0, 5), (6, 7), (0, 8), (9,), ())


def program(ext, group):
    prefix = ("application" if group == "src" else "dependency") + "_" + ext
    source = {
        "rb": f"class {prefix.title().replace('_', '')}\n",
        "blood": "namespace cases\n\n",
    }.get(ext, "")
    filename = f"{group}/case.{ext}"
    names = [f"{prefix}_step_{i:02}" for i in range(len(OUT))]
    labels = ["cases." + x if ext == "blood" else x for x in names]
    scope = dict.fromkeys(labels, filename)
    cases = []
    for i, name in enumerate(names):
        args = [("self." if ext == "rb" else "") + names[j] + "()" for j in OUT[i]]
        expr = " + ".join(args) or str(i + 1)
        indent = ""
        if ext == "rb":
            indent = "  "
            body = f"def {name}\n    {expr}\n  end"
        elif ext in ("rs", "blood"):
            ty = "u32" if ext == "rs" else "u64"
            body = f"pub fn {name}() -> {ty} {{ {expr} }}"
        else:
            if ext in ("jsx", "tsx") and i == 10:
                expr = "<section>{" + expr + "}</section>"
            body = f"export function {name}() {{ return {expr}; }}"
        info = dict(
            name=name,
            file=filename,
            line=source.count("\n") + 1,
            col=len(indent),
            offset=len(source) + len(indent),
            length=len(body),
            hash=sha256(body.encode()).hexdigest(),
        )
        source += indent + body + "\n"
        for task in ("query", "node"):
            cases.append(dict(info, task=task))
        for task, targets in (
            ("callees", OUT[i]),
            ("callers", [j for j, children in enumerate(OUT) if i in children]),
        ):
            if targets:
                cases.append(
                    dict(info, task=task, targets=sorted(labels[t] for t in targets))
                )
    if ext == "rb":
        source += "end\n"
    return source, scope, cases


def summarize(label, cases, answers):
    by_key = {(a["name"], a["task"]): a for a in answers}
    if len(by_key) != len(answers) or len(answers) != len(cases):
        raise ValueError("incomplete or duplicate reply set")
    cells = defaultdict(list)
    for case in cases:
        row = by_key.pop((case["name"], case["task"]))
        task = case["task"]
        key = (Path(case["file"]).suffix[1:], case["file"].split("/")[0], task)
        cells[key].append(row)
    for (language, group, task), rows in sorted(cells.items()):
        graph = task in ("callers", "callees")
        yield dict(
            engine=label,
            language=language,
            group=group,
            task=task,
            questions=len(rows),
            correct=sum(
                r["located_source"] if task == "node" else r["exact"] for r in rows
            ),
            errors=sum(r["error"] for r in rows),
            hits=sum(r["hits"] for r in rows) if graph else "",
            missed=sum(len(r["missed"]) for r in rows) if graph else "",
            extra=sum(len(r["extra"]) for r in rows) if graph else "",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    args.oracle = args.oracle.resolve()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        tree = base / "sample"
        scope = {}
        cases = []
        for group in ("src", "vendor"):
            (tree / group).mkdir(parents=True)
            for ext in EXTENSIONS:
                text, local, questions = program(ext, group)
                (tree / group / f"case.{ext}").write_text(text)
                if set(local) & scope.keys():
                    raise ValueError("fixture name collision")
                scope.update(local)
                cases.extend(questions)
        compile_examples(tree, base, args)
        report = []
        for label, cmd in references(args).items():
            active = [
                c
                for c in cases
                if label == "bloodgraph" or not c["file"].endswith(".blood")
            ]
            answers = [
                r
                for _, _, r in run(
                    label,
                    cmd,
                    "sample",
                    base,
                    dict(scope=scope, cases=active),
                    [1],
                    1,
                    "compat",
                    record_reply=lambda **_: None,
                )
            ]
            report.extend(summarize(label, active, answers))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(report[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(report)


if __name__ == "__main__":
    main()
