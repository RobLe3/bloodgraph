"""Check Java sibling classes and record components against javac and both pins."""
import json
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

from competitive import PINS
from edit_guards import digest
from language_cells import indexed
from review_calls import arguments


FIXTURES = Path(__file__).parent / "fixtures/java143"
# Use the line table to match each invocation offset. Check the
# bytecode descriptor first; a field with the same spelling is never a call.
TAX = {
    "shop/Rate.percent:()I": ("charge", 3, 2),
    "shop/Rate.adjusted:()I": ("charge", 3, 2),
}
OVERLOAD = {
    "wrap:(Ljava/lang/String;)I": ("read", 5, 3),
    "wrap:(I)I": ("read", 5, 4),
    "shop/Other.wrap:(I)I": ("external", 7, 9),
    "shop/Rate.percent:()I": ("charge", 14, 10),
    "shop/Rate.percent:(I)I": ("charge", 14, 11),
    "shop/Rate.levels:()[I": ("charge", 14, 10),
}


def oracle(bytecode, mapping):
    sites = []
    targets = {}
    for descriptor, spec in mapping.items():
        for caller, line, target in ([spec] if isinstance(spec, tuple) else spec):
            key = (descriptor, caller, line)
            if key in targets and targets[key][0] != target:
                raise ValueError(f"ambiguous oracle: {key}")
            targets.setdefault(key, []).append(target)
    for block in re.split(r"^  [\w.$]+ (?=\w+\()", bytecode, flags=re.M)[1:]:
        block = block.partition("\n}")[0]  # the next class restarts bytecode offsets
        caller = block.partition("(")[0]
        lines = [(int(pc), int(line)) for line, pc in re.findall(r"line (\d+): (\d+)", block)]
        for pc, descriptor in re.findall(r"(\d+): invokevirtual .*?// Method (\S+)", block):
            _, line = max((entry for entry in lines if entry[0] <= int(pc)), default=(-1, None))
            expected = targets.get((descriptor, caller, line))
            if not expected:
                raise ValueError(f"unmatched source site: {descriptor} {caller}:{line}")
            name = descriptor.split(":")[0].split(".")[-1]
            sites.append((caller, line, name, expected.pop(), "method"))
    if any(targets.values()):
        raise ValueError("incomplete Java invocation set")
    return sorted(sites)



def cases():
    for case in ("plain", "record", "unrelated"):
        yield FIXTURES / (case + ".java"), ["shop.Tax"], TAX
    yield FIXTURES / "Example.java", ["shop.Converter", "shop.Example"], OVERLOAD


def measure(args, fixtures=cases):
    readers = {"baseline": args.baseline_dir.resolve(), "bloodgraph": args.bin_dir.resolve()}
    commands = {key: [path / "bloodgraph"] for key, path in readers.items()}
    for key, rev in PINS.items():
        repo = (args.builds / key).resolve()
        if sp.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip() != rev:
            raise ValueError("wrong reference")
        commands[key] = [args.node, repo / "dist/bin/codegraph.js"]
    args.evidence.mkdir()
    print(json.dumps(dict(pins=PINS, javac=sp.check_output(["javac", "-version"], text=True).strip(),
                          workers={k: digest(v / "bloodgraph-worker") for k, v in readers.items()})))
    for fixture, classes, mapping in fixtures():
        case = fixture.stem
        with TemporaryDirectory() as work:
            root = Path(work)
            tree = root / "src"
            (tree / "shop").mkdir(parents=True)
            name = classes[-1].replace(".", "/") + ".java"
            src = tree / name
            src.write_bytes(fixture.read_bytes())
            sp.run(["javac", "-g", "-proc:none", "--release", "17", "-d", root / "bin", src],
                   check=True, timeout=30)
            listing = sp.check_output(["javap", "-c", "-l", "-classpath", root / "bin", *classes],
                                      text=True, timeout=30)
            (args.evidence / (case + ".bytecode")).write_text(listing)
            expected = oracle(listing, mapping)
            results = {}
            for key, cmd in commands.items():
                with indexed("bloodgraph" if key in readers else key, cmd, tree, root / key) as (db, bg):
                    if list(db.execute("SELECT path FROM files")) != [(name,)]:
                        raise ValueError("unexpected source coverage")
                    table, start, x, y = ("symbols", "start", "src", "dst") if bg else (
                        "nodes", "start_line", "source", "target")
                    results[key] = sorted(db.execute(
                        f"SELECT a.name,e.line,b.name,b.{start},b.kind FROM edges e "
                        f"JOIN {table} a ON a.id=e.{x} JOIN {table} b ON b.id=e.{y} WHERE e.kind='calls'"))
            print(json.dumps(dict(case=case, sha256=digest(src), expected=expected, calls=results)), flush=True)


if __name__ == "__main__":
    measure(arguments(__doc__, archive=False))
