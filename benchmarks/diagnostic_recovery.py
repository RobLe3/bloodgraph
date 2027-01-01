"""Perturb parser diagnostics in disposable copies of the pinned language matrix."""

import argparse
import ast
from hashlib import sha256
from contextlib import closing
import csv
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from graph_equivalence import TABLES, compare_table
from language_depth import corpus, extract_graph
from m1 import ROOT, references
from pilot import invoke


# Repair the delimiters, not missing libraries or unresolved names. Keep the
# non-ASCII input intact. A package-to-program substitution is a route control,
# NOT a repair of a Delphi package.
FIXES = {
    "broken-app.app.src": [("sup, ]", "sup]"), ("stdlib, ,", "stdlib,")],
    "broken-template.cfm": [
        ("format( a ;", "format( a );"),
        ("save( ;", "save( );"),
        ("#trim( role ;", "#trim( role )#"),
        ("SELECT ( FROM WHERE = #", "SELECT 1"),
        ("AND (>", "AND true>"),
        ("broken( >", "broken( )>"),
    ],
    "Example.dpk": [
        ("package Example;\ncontains ExampleUnit;", "program Example;\nbegin")
    ],
}
for ext, old, new in [
    ("R", '" ]', '")'),
    ("cpp", "g(é;", "g(é);"),
    ("cs", 'Grüße("ü😀";', 'Grüße("ü😀");'),
    ("dart", '😀" }', '😀"); }'),
    ("kt", '😀"\n', '😀")\n'),
    ("lua", '😀"\n', '😀"))\n'),
    ("luau", '😀"\n', '😀"))\n'),
    ("php", ". $name;", ". $name);"),
    ("rb", ", name\n", ", name)\n"),
    ("rs", '😀"\n', '😀")\n'),
    ("scala", '😀"\n', '😀")\n'),
    ("swift", '😀"\n', '😀")\n'),
    ("tf", '😀" ]', '😀"'),
    ("vb", '😀"\n', '😀")\n'),
]:
    FIXES["broken-wide." + ext] = [(old, new)]


# Keep these transformations tied to the exact malformed inputs. Work on
# physical lines: broken-wide includes a Unicode line separator in a string.
# Never import the project or run a template interpreter.
PYTHON_REPAIRS = {
    "broken-shapes.py": (
        "52245de705f5587f6d34713af11e21986f95c621770de716281423eeef0fd9fb",
        {
            9: "from . import sibling",
            10: "import a",
            11: "from .models import Thing as Item",
            17: "def missing_colon(x):",
            22: "def first_function():",
            26: "class Bad:",
            37: "    def make():",
            41: "    def name(self):",
            44: "    def weird(self):",
            49: "def decorated(args):",
            57: "    return jsonify(data)",
            61: "    pass",
            67: "    x = 0",
            68: "    other = 1",
            70: "    z: int = 0",
            75: "    total = a + 0",
            76: "    return total * 1",
            85: "async def fetcher(url):",
            89: "if True:",
            91: "elif False:",
            93: "else:",
            96: "for item in items:",
            99: "while x < 0:",
            104: "except ValueError as err:",
            106: "finally:",
            109: "with open(path) as f:",
            112: "value = 5",
            113: "x = 1 if y else 2",
            114: "x = repr(x)",
            115: 'print("py2", x)',
            118: "class Incomplete(Base):",
            120: "        return call_without_arguments()",
            123: "def never_closed(a, b=(1, 2)):",
            125: '    handlers = {"c": on_c}',
            126: "    second = make()",
            127: "    third = obj.method()",
            128: '    s = "never closed"',
            130: "    closed'''",
        },
    ),
    "broken-wide.py": (
        "a5795a7022b77cd0a8c1b89246ab92fb2fd44340ba62411a7a95ad286062badb",
        {
            3: "from . import sibling",
            5: 'NAME_emoji = "x"',
            13: "def kaputt(a, b):",
            21: "        return self.wert * 𝔵 + 1",
            24: "    def emoji():",
            27: "    def weiter(self):",
            33: "    return [grüßen, Größe.berechne]",
            36: 'ﬁnal = grüßen("𝔘𝔫𝔦" + "😀")',
            37: "other = 1",
            38: "𝔘 = ÉTAT_INITIAL + NAME_emoji",
        },
    ),
    "broken-template.py": (
        "9d9044e30b7bf4c519b0b173f21206ecea40742ae726c2a8eb5955febd8a5d3d",
        {
            3: "",
            5: "",
            6: "from sample.users.models import User",
            7: "import sample.config",
            9: 'APP_NAME = "sample"',
            10: "DEBUG = False",
            13: "class SampleConfig(AppConfig):",
            14: '    name = "sample.users"',
            18: "",
            19: "        import sample.users.signals",
            20: "",
            24: "def home(request):",
            25: '    return render(request, "home.html")',
            28: "",
            29: "class Sample(Model):",
            31: "",
            35: "",
            37: "",
        },
    ),
}


def python_repair(name, text):
    digest, edits = PYTHON_REPAIRS[name]
    if sha256(text.encode()).hexdigest() != digest:
        raise ValueError(f"{name}: damaged fixture changed")
    try:
        ast.parse(text, filename=name)
    except SyntaxError:
        pass
    else:
        raise ValueError(f"{name}: expected invalid syntax")
    lines = text.split("\n")
    for line, replacement in edits.items():
        lines[line - 1] = replacement
    repaired = "\n".join(lines)
    ast.parse(repaired, filename=name)
    return repaired


def change(name, text):
    if name in PYTHON_REPAIRS:
        return python_repair(name, text)
    for old, new in FIXES[name]:
        if text.count(old) != 1:
            raise ValueError(f"{name}: expected exactly one {old!r}")
        text = text.replace(old, new)
    return text


def collect(graph, files, kind):
    items = set().union(*(rows for (_, k), rows in graph.items() if k == kind))
    if kind == "files" and items != set(files):
        raise ValueError("coverage changed")
    return items


def compare_sync(base, fresh):
    def open_index(work):
        path = work / ".bloodgraph/index.sqlite"
        wal = Path(str(path) + "-wal")
        if wal.exists() and wal.stat().st_size:
            raise ValueError("uncheckpointed index")
        return closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True))

    with open_index(base) as left, open_index(fresh) as right:
        for name in TABLES:
            compare_table(left, right, name)


def audit(repo, base, commands):
    tree = base / "inputs"
    files = corpus(repo, tree)
    probes = FIXES.keys() | PYTHON_REPAIRS.keys()
    paths = sorted(p for p in files if Path(p).name in probes)
    if len(files) != 211 or sorted(Path(p).name for p in paths) != sorted(probes):
        raise ValueError("diagnostic input inventory changed")
    original = {p: (tree / p).read_bytes() for p in paths}
    modified = {
        p: change(Path(p).name, raw.decode()).encode() for p, raw in original.items()
    }
    stages = {}
    for stage, edits in (("original", {}), ("changed", modified)):
        dest = base / stage
        dest.mkdir()
        for p, data in edits.items():
            (tree / p).write_bytes(data)
        stages[stage] = {}
        for label, command in commands.items():
            graph = extract_graph(label, command, tree, dest, files)
            collect(graph, files, "files")
            stages[stage][label] = (
                collect(graph, files, "diagnostics"),
                collect(graph, files, "declarations"),
            )

    # Start from a separate changed graph. Restore damage, then edit again.
    label = "bloodgraph"
    cmd = commands[label]
    extract_graph(label, cmd, base / "inputs", base, files)
    work = base / label
    for stage, changes in (("original", original), ("changed", modified)):
        for path, data in changes.items():
            (work / path).write_bytes(data)
        invoke(cmd + ["sync"], work, base / "bloodgraph-home")
        compare_sync(work, base / stage / label)

    for label in commands:
        before, nodes = stages["original"][label]
        after, updated = stages["changed"][label]
        if (before | after) - set(paths):
            raise ValueError(f"{label}: review new diagnostic files")
        for p in paths:
            yield dict(
                engine=label,
                path=p,
                change=(
                    "program control"
                    if p.endswith(".dpk")
                    else "template substitution"
                    if p.endswith("broken-template.py")
                    else "syntax edit"
                ),
                warned_before=int(p in before),
                warned_after=int(p in after),
                declarations_before=sum(n[4] == p and n[1] != "file" for n in nodes),
                declarations_after=sum(n[4] == p and n[1] != "file" for n in updated),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    args = parser.parse_args()
    repo = Path(os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")).resolve()
    with TemporaryDirectory() as tmp:
        rows = list(audit(repo, Path(tmp).resolve(), references(args)))
        out = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


if __name__ == "__main__":
    main()
