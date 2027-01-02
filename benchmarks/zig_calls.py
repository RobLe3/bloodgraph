"""Compare Zig loads with the two reference pins; inspect independent Zig IR."""
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
from contextlib import closing

from edit_guards import digest
from review_calls import arguments, compare, static_fixtures

EXPECTED = Counter([
    ("mintHere", "counter.zig", "localStone"),
    ("mintFresh", "quarry.zig", "freshStone"),
    ("mintNamed", "quarry.zig", "commonStone"),
])
SOURCE = Path(__file__).resolve().parents[1] / "tests/fixtures/zig"
PREFIX = {"main": "main.zig", "billing.price": "billing/price.zig",
          "alt.price": "alt/price.zig", "billing.api": "billing/api.zig"}
EXPORTS = {"basket", "twice", "local", "inlineFee", "viaApi", "saved"}


def endpoint(name):
    if name in EXPORTS:
        return ("main.zig", name)
    unit, _, ident = name.rpartition(".")
    if unit in PREFIX:
        return PREFIX[unit], ident


def oracle(lines):
    calls, seen = Counter(), set()
    owner = None
    for line in lines:
        if line.startswith("define "):
            name = re.search(r"@([\w.]+)\(", line)
            owner = endpoint(name[1]) if name else None
            if owner:
                seen.add(owner)
        elif owner and "call " in line:
            target = re.search(r"@([\w.]+)\(", line)
            if target and endpoint(target[1]):
                calls[(*owner, *endpoint(target[1]))] += 1
        elif line.startswith("}"):
            owner = None
    if not {("main.zig", n) for n in EXPORTS} <= seen or sum(calls.values()) != 9:
        raise ValueError("unexpected Zig IR coverage")
    return calls


def verify(args):
    with gzip.open(args.ir, "rt") as f:
        expected = oracle(f)
    with TemporaryDirectory() as td:
        tmp = Path(td)
        files = []
        for path in sorted(SOURCE.rglob("*.zig")):
            name = path.relative_to(SOURCE)
            out = tmp / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(path.read_bytes())
            files.append(dict(path=str(name), sha256=digest(out)))
        cmd = [args.bin_dir.resolve() / "bloodgraph", "index", "--json"]
        status = json.loads(sp.check_output(cmd, cwd=tmp, env={"PATH": "", "HOME": td}, timeout=15))
        if status["incomplete"]:
            raise ValueError("incomplete Zig fixture")
        with closing(sqlite3.connect(tmp / ".bloodgraph/index.sqlite")) as db:
            actual = Counter(db.execute("""SELECT a.path,a.name,b.path,b.name FROM edges e
                JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst WHERE e.kind='calls'"""))
        if expected != actual:
            raise ValueError((expected - actual, actual - expected))
    return dict(sources=files, compiler_sites=sorted(expected.elements()))


if __name__ == "__main__":
    args = arguments(__doc__, ir=True)
    compare(args, lambda z: static_fixtures(z, "Zig"), lambda tree, evidence: None,
            "counter.zig", EXPECTED, verify(args),
            undiscovered=("baseline", "release", "development"))
