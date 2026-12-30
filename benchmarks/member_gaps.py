"""Classify failures without changing the members control, key or score."""

from argparse import ArgumentParser, Namespace
from collections import Counter, defaultdict
from contextlib import closing
import csv
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from call_scope import POLICY, facts, oracle
from m1 import ROOT, PROJECTS, check_inputs


def classify(expected, actual, refs, anchors):
    seen = defaultdict(set)
    for row in actual:
        seen[row[:2]].add(row)
    for row in expected:
        file, line, owner, start, dest, target, first = row
        hits = seen[file, line]
        if hits == {row}:
            continue
        if row in hits:
            yield file, "additional_pair"
        elif any(x[2] == owner and x[4:6] == (dest, target) for x in hits):
            yield file, "same_names_and_files_different_lines"
        elif hits:
            yield file, "other_endpoint"
        elif (file, owner, start) not in anchors or (
            dest,
            target,
            first,
        ) not in anchors:
            yield file, "absent_declaration_anchor"
        else:
            names = refs.get((file, line), set())
            if not names:
                yield file, "no_call_reference"
            elif len(names) != 1:
                yield file, "multiple_reference_names"
            else:
                name = next(iter(names))
                if name.startswith("<local "):
                    category = "local_binding"
                elif name.startswith("this."):
                    category = "this_member"
                elif name.startswith("super."):
                    category = "super_member"
                elif "." not in name:
                    category = "bare_name"
                elif name.count(".") > 1:
                    category = "receiver_chain"
                else:
                    category = "simple_receiver"
                yield file, category


def by_declaration(key, actual, labels):
    if set(labels) != key:
        raise ValueError("classification changed compiler control")
    extras = {r[:2] for r in actual - key}
    return Counter(
        (Path(r[0]).suffix, labels[r])
        for r in key
        if r not in actual or r[:2] in extras
    )


def diagnose(db, files, key, labels=None):
    nodes, _, actual = facts(db, True, files, owners=True)
    if labels is not None:
        return by_declaration(key, actual, labels)
    anchors = {n[:3] for n in nodes.values()}
    refs = defaultdict(set)
    for file, line, name in db.execute(
        "SELECT path,line,name FROM refs WHERE kind IN ('calls','callback_calls')"
    ):
        refs[file, line].add(name)
    return Counter(
        (Path(file).suffix, category)
        for file, category in classify(key, actual, refs, anchors)
    )


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--by-declaration", action="store_true")
    parser.set_defaults(control="members")
    args = parser.parse_args()
    manifest = check_inputs(args.source)
    result = []
    for project in PROJECTS:
        key = oracle(args, project)
        if len(key) != len({r[:2] for r in key}):
            raise ValueError("ambiguous compiler key")
        labels = None
        if args.by_declaration:
            annotated = oracle(
                Namespace(**(vars(args) | {"control": "receiver-types"})), project
            )
            if len(annotated) != len(key):
                raise ValueError("inconsistent compiler control")
            labels = {r[:-1]: r[-1] for r in annotated}
        with TemporaryDirectory() as tmp:
            work = Path(tmp).resolve() / "project"
            shutil.copytree(args.source / project, work)
            with (work / ".gitignore").open("x") as f:
                f.write(POLICY)
            sp.run(
                [args.bin_dir.resolve() / "bloodgraph", "index", "--json"],
                check=True,
                cwd=work,
                stdout=sp.PIPE,
                timeout=600,
            )
            uri = (work / ".bloodgraph/index.sqlite").as_uri() + "?immutable=1"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                if db.execute("SELECT count(*) FROM files WHERE error!=''").fetchone()[
                    0
                ]:
                    raise ValueError("incomplete index")
                counts = diagnose(db, manifest[project]["files"], key, labels)
                for (ext, category), n in sorted(counts.items()):
                    result.append((project, ext, category, n))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["project", "caller_extension", "category", "nonexact"])
    writer.writerows(result)


if __name__ == "__main__":
    main()
