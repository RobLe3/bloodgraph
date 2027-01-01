"""Audit removed TS calls against lexical declarations, not signatures."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import json
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from cold_scope import POLICY
from language_cells import indexed
from m1 import ROOT, check_inputs


def observe(folder, source, work, files, kinds):
    with indexed("bloodgraph", [str(folder.resolve() / "bloodgraph")],
                 source, work, timeout=180) as (db, _):
        if set(files) != {p for p, in db.execute("SELECT path FROM files")}:
            raise ValueError("different source scope")
        edges = Counter(db.execute(
            "SELECT path,line,src,dst,kind FROM edges WHERE kind IN ('calls','callback_calls')"
        ))
        refs = Counter(db.execute(
            "SELECT path,line,src,name FROM refs WHERE kind IN ('calls','callback_calls')"
        ))
        slots = Counter(db.execute(
            "SELECT path,line,src,name FROM refs WHERE kind IN (?,?)", kinds
        ))
        return edges, refs, slots


def audit(args):
    project = args.project
    kinds = ("parameter_call", "default_parameter_call" if args.patterns else "parameter_call")
    mode = "call-parameter-patterns" if args.patterns else "call-parameters"
    if args.locals:
        kinds = ("local_pattern_call", "local_pattern_call")
        mode = "call-local-patterns"
    manifest = check_inputs(args.source)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        src = base / "source"
        shutil.copytree(args.source / project, src)
        with (src / ".gitignore").open("x") as stream:
            stream.write(POLICY)
        before, calls, old = observe(args.previous, src, base / "before", manifest[project]["files"], kinds)
        after, now, new = observe(args.candidate, src, base / "after", manifest[project]["files"], kinds)
    removed = before - after
    if not removed or after - before or old - new or now - calls or calls - now != new - old:
        raise ValueError("not a pure reclassification of call references")
    lines = defaultdict(set)
    sites = Counter()
    for path, line, owner, _, _ in removed.elements():
        lines[path].add(line)
        sites[path, line, owner] += 1
    observed = json.loads(sp.check_output([
        args.node, ROOT / "benchmarks/import_sites.cjs",
        args.oracle.resolve() / "node_modules/typescript/lib/typescript.js",
        args.source.resolve(), project, mode,
    ], input=json.dumps([(p, sorted(lines[p])) for p in sorted(lines)]),
       text=True, timeout=180))
    compiler = Counter((p, line, decl[1]) for p, line, decl in observed if decl and decl[0] == p)
    needed = Counter()
    matched = Counter()
    for path, line, owner, name in (new - old).elements():
        if line in lines.get(path, ()):
            needed[path, line, name] += 1
            matched[path, line, owner] += 1
    print(json.dumps(dict(project=project, removed=removed.total(), owner_lines=len(sites),
                          lines=sum(map(len, lines.values())), reclassified=needed.total(),
                          supported=(compiler & needed).total(), missing=list((needed - compiler).elements()),
                          unmatched=list((sites - matched).elements()))))
    if sites != matched or needed - compiler:
        raise SystemExit("unconfirmed parameter reclassification")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--project", choices=("typescript", "codegraph", "excalidraw"),
                        default="typescript")
    controls = parser.add_mutually_exclusive_group()
    controls.add_argument("--locals", action="store_true",
                          help="require lexical patterns, loop or catch declarations")
    controls.add_argument("--patterns", action="store_true",
                        help="require binding elements inside formal parameters, including defaults")
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    audit(parser.parse_args())
