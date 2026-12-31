"""Check which same-named calls are safe to publish, not callback-flow recall."""

import argparse
import csv
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from call_scope import facts
from language_cells import indexed
from m1 import ROOT, references


SOURCE = """function slot() {return 'unrelated'}
function fallback() {return 'default'}
function invoke(slot = fallback) {return slot()}
function capture(slot = fallback) {return [1].map(() => slot())[0]}
function direct() {return slot()}
function nested(slot = fallback) {function inner() {function slot(){return 'near'} return slot()} return inner()}
"""
# Only this constant program is executed. Do not evaluate indexed projects.
VERIFY = """
const assert = require("node:assert/strict")
for (const f of [invoke, capture]) {
  assert.equal(f(), "default")
  assert.equal(f(undefined), "default")
  assert.equal(f(() => "override"), "override")
}
assert.equal(direct(), "unrelated")
assert.equal(nested(), "near")
"""
EXPECTED = {
    "invoke": [],
    "capture": [],
    "direct": [("slot", 1)],
    "inner": [("slot", 6)],
}


def run(args):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        sp.run([args.node, "-e", SOURCE + VERIFY], cwd=base, timeout=10, check=True)
        for suffix in ("ts", "tsx", "js", "jsx"):
            src = base / suffix
            src.mkdir()
            file = "sample." + suffix
            (src / file).write_text(SOURCE)
            for engine, cmd in references(args).items():
                with indexed(engine, cmd, src, base / (engine + suffix)) as (
                    db,
                    native,
                ):
                    nodes, pairs, _ = facts(db, native, [file], owners=True)
                    for name, targets in EXPECTED.items():
                        owners = [k for k, n in nodes.items() if n[1] == name]
                        actual = sorted(
                            nodes[d][1:3] for s, d in pairs.elements() if s in owners
                        )
                        exact = len(owners) == 1 and actual == targets
                        retained = None
                        if native and not targets:
                            # No direct edge is meaningful only if we kept the site.
                            refs = db.execute(
                                "SELECT line FROM refs WHERE src=? AND kind='default_parameter_call' AND name='slot'",
                                [owners[0]] if owners else [None],
                            ).fetchall()
                            retained = int(
                                [r[0] for r in refs] == [3 if name == "invoke" else 4]
                            )
                        yield dict(
                            engine=engine,
                            suffix=suffix,
                            owner=name,
                            declarations=len(owners),
                            targets=";".join(f"{n}:{line}" for n, line in actual),
                            exact=int(exact),
                            retained_site=retained,
                        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    rows = list(run(args))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if args.strict:
        candidate = [r for r in rows if r["engine"] == "bloodgraph"]
        if len(candidate) != 16 or sum(r["exact"] for r in candidate) != 16:
            sys.exit("failed callback scope")
        if sum(r["retained_site"] or 0 for r in candidate) != 8:
            sys.exit("lost conditional call site")
