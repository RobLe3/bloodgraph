"""Perturb parser diagnostics in disposable copies of the pinned language matrix."""

import argparse
import ast
from collections import Counter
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


# Physical line numbers and digests belong to the development pin. Keep
# unrelated declarations and line positions intact. These are parser
# perturbations, not a claim that the projects compile or are runnable.
PROBES = {
    "broken-shapes.R": (
        "0470fcb2b30388128e76c1a901c570db2a9d8b01fce9770bb938ff853810edd7",
        "syntax edit",
        {
            4: 'require("stats")',
            5: 'requireNamespace(quietly = TRUE, "jsonlite")',
            6: 'source("helpers.R")',
            7: 'library(help = "stats")',
            9: "MAX_ITEMS <- 10",
            10: "threshold = compute(1)",
            12: "lookup(3) ->> cache_value",
            19: "",
            30: "",
            38: "",
            46: "  x <- NULL",
            50: "",
            56: "",
            64: "",
            69: "orphan <- function() never_named()",
            70: "final_value <- finish(4)",
        },
    ),
    "broken-shapes.tf": (
        "f111e626e431e3e785bba644878f4aeb9285a8a67b32eff68f7e52b4ea335041",
        "syntax edit",
        {
            13: '  alias = "backup"',
            20: '  tags = { Name = local.name, Owner = "", Team = var.team }',
            24: "  provider = aws.east",
            28: 'resource "aws_s3_bucket" "another" {',
            30: '  acl = "private"',
            35: "  owners = [var.owner, var.alt]",
            44: "    aws = aws.east",
            50: "  name = module.vpc.outputs.name",
            55: "  ids = aws_subnet.private[*].id",
            57: "  plain = var.zones[0]",
            58: "  total = local.name",
            62: "  value = module.vpc.vpc_id",
            66: "  from = module.old.aws_s3_bucket.old",
            72: "    condition = data.http.h.status_code == 200",
            82: "echo ${var.region}",
            87: 'resource "aws_eip" "lb" {',
            89: '  domain = "vpc"',
        },
    ),
    "broken-shapes.sol": (
        "9460f3f87862c19145cd1eafdc9d6c10c893dcd64e79bf7d66116e80b18dba8d",
        "syntax edit with modern constructs",
        {
            7: 'import {Helper} from "./Helper.sol";',
            19: "    return helper(a);",
            30: "            let x := tload(0)",
            36: "contract Token is Base, IERC20 {",
            37: "    event Moved(uint amount);",
            38: "    error Denied(address who);",
            39: "    struct Pair { uint a; uint b; }",
            40: "    enum Phase { Open, Closed }",
            43: "    uint constant LIMIT = 1;",
            45: "    constructor(uint supply) Base(supply) onlyOwner {",
            50: "    function transfer(address to, uint amount) public whenNotPaused() onlyOwner returns (bool) {",
            51: "        emit Moved(amount);",
            52: "        if (amount > LIMIT) revert Denied(to);",
            54: '        to.call{value: amount}("");',
            55: "        Pair(0, 0);",
            60: "    function check(uint a) public view returns (uint) {",
            62: "        return this.total() + super.limit();",
            65: "    modifier whenNotPaused() { _; }",
            67: "    fallback() external payable { emit FileEvent(msg.sender); }",
            68: "    receive() external payable {}",
            72: "    function add(uint a, uint b) internal pure returns (uint) { return a + b; }",
            73: "    function sub(uint a, uint b) internal pure returns (uint) { unchecked { return a - b; } }",
            76: "interface IERC20 {",
            77: "    function transfer(address to, uint amount) external returns (bool);",
            83: "        g(1, 2); } }",
        },
    ),
    "broken-wide.sol": (
        "4432efba05a4d0347fb60aa0749423e3b7a950433ac059b76a0a210e2455e5f4",
        "identifier and delimiter edit",
        {
            7: "contract Cafe {",
            9: "    uint public size;",
            11: "    event Notiz(string text);",
            13: "    function count(uint a) public returns (uint) {",
            14: '        emit Notiz(unicode"über 😀 alles");',
            24: "        (helper)(1);",
            25: "        (helper)(2);",
            26: "        a.b();",
            27: "        a.c();",
            28: '        g(unicode"😀", unicode"漢");',
            32: "        return k(1);",
        },
    ),
    # Preserve the unsupported syntax while editing an independent sibling.
    # A lingering warning here is expected and cannot count as a repair.
    "preparse-composition.swift": (
        "008ffa7178f4a2390509cff188088ecf741434fa1273e5ce8216df70706027a0",
        "sibling rename",
        {35: "        func submit() -> Bool { validate() }"},
    ),
    "preparse-pascal.pas": (
        "4995d9e2f101ff8ef81b326ec64a06d87a36b9b7a130379bace61c774ea2d956",
        "sibling rename",
        {33: "    TotalCount: Integer;"},
    ),
}


def change(name, text):
    if name in PROBES:
        digest, _, edits = PROBES[name]
        if sha256(text.encode()).hexdigest() != digest:
            raise ValueError(f"{name}: diagnostic fixture changed")
        lines = text.split("\n")
        for line, replacement in edits.items():
            lines[line - 1] = replacement
        return "\n".join(lines)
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
        coverage = "SELECT slot, unresolved FROM python_coverage ORDER BY slot"
        if left.execute(coverage).fetchall() != right.execute(coverage).fetchall():
            raise ValueError("Python coverage differs after recovery")


def check_rename(path, before, after):
    pair = {
        "preparse-pascal.pas": ("Count", "TotalCount"),
        "preparse-composition.swift": ("post", "submit"),
    }.get(Path(path).name)
    if not pair:
        return
    old, new = pair

    def sites(nodes):
        return Counter(
            (kind, name, line)
            for _, kind, name, _, file, line, *_ in nodes
            if file == path and kind != "file"
        )

    original, edited = sites(before), sites(after)
    targets = [key for key in original if key[1] == old]
    if len(targets) != 1 or any(key[1] == new for key in original):
        raise ValueError(f"{path}: missing or ambiguous rename control")
    kind, _, line = targets[0]
    original.subtract({targets[0]: 1})
    original[kind, new, line] += 1
    if edited != original:
        raise ValueError(f"{path}: missing rename, stale declaration or sibling drift")


def audit(repo, base, commands):
    tree = base / "inputs"
    files = corpus(repo, tree)
    probes = FIXES.keys() | PYTHON_REPAIRS.keys() | PROBES.keys()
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
            if label == "bloodgraph":
                check_rename(p, nodes, updated)
            yield dict(
                engine=label,
                path=p,
                change=(
                    PROBES[Path(p).name][1]
                    if Path(p).name in PROBES
                    else "program control"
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
