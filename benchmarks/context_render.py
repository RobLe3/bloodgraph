"""Measure format_context on identical worker-shaped inputs without a live worker."""

import argparse
from hashlib import sha256
from pathlib import Path
import json
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
import time

from context_cost import cpu, emit

MAIN = """namespace bloodgraph

pub fn main() -> u8 needs { std.sys.Env, std.sys.Stdio } fails { std.sys.IoError } {
    let args = std.os.args()
    let bytes = std.sys.Stdio.read_all_bytes(1048576)?
    let raw = bytes.to_str() ?? return 2
    let json = args[0] == "json"
    let count = std.num.parse_u64(args[1]) ?? return 2
    let total: u64 = 0
    for _ in 0..count {
        let text = format_context(raw, "rootMarker", json) ?? return 1
        total += text.len()
        if count == 1 { std.sys.Stdio.write_out(text)? }
    }
    if count > 1 { std.sys.Stdio.write_out("$total")? }
    0
}
"""


def build(root, out):
    out.mkdir()
    for package in ("package.blood", "package.lock"):
        shutil.copyfile(root / package, out / package)
    source = (root / "src/context.blood").read_text()
    head, sep, _ = source.partition("// Do not let common request words")
    if not sep or "priv fn format_context(" not in head:
        raise ValueError("review context source boundary")
    (out / "src").mkdir()
    (out / "src/context.blood").write_text(head)
    (out / "src/main.blood").write_text(MAIN)
    binary = out / "render"
    sp.run(["blood", "build", "--frozen", "--offline", "--release", "-o", binary],
           cwd=out, check=True, stdout=sp.PIPE)
    emit(source=sha256(head.encode()).hexdigest(), binary=sha256(binary.read_bytes()).hexdigest())
    return binary


def fixture(count, pad, code):
    names = ["rootMarker"] + ["caller" + str(i) + "x" * pad for i in range(1, count)]
    nodes = [dict(id=str(i), name=n, kind="function", qualifiedName=n,
                  filePath=f"file{i % 5}.ts", language="typescript",
                  startLine=i+1, endLine=i+1) for i, n in enumerate(names)]
    edges = [dict(source=str(i), target="0", kind="callback_calls" if i % 7 == 0 else "calls",
                  line=i+1) for i in range(1, count)]
    blocks = [dict(filePath=x["filePath"], startLine=x["startLine"], endLine=x["endLine"],
                   nodeName=x["name"], nodeKind=x["kind"], language=x["language"],
                   content="/* 🐝 café */\n" + "// one or two\n" * 10) for x in nodes[:code]]
    return json.dumps(dict(nodes=nodes, edges=edges, blocks=blocks, blockIndices=list(range(code)),
                           seeds=1, more=False), ensure_ascii=False).encode()


def compare(bins, name, raw, fmt, count):
    def run(slot, n):
        return sp.check_output([bins[slot], fmt, str(n)], input=raw, timeout=10)
    ref = run(0, 1)
    if not 0 < len(ref) < 65536 or run(1, 1) != ref:
        raise ValueError("changed bytes or invalid size")
    emit(case=name, fmt=fmt, input=sha256(raw).hexdigest(), result=sha256(ref).hexdigest())
    for i in range(12):
        for slot in ((1, 0) if i % 2 else (0, 1)):
            before = cpu()
            start = time.perf_counter_ns()
            actual = run(slot, count)
            elapsed = time.perf_counter_ns() - start
            used = cpu() - before
            if int(actual) != len(ref) * count:
                raise ValueError("wrong aggregate length")
            emit(case=name, fmt=fmt, slot=slot, round=i, count=count,
                 elapsed_ns=elapsed, cpu_us=round(used * 1e6))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", type=Path, nargs=2)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        bins = [build(root, Path(tmp).resolve() / str(i)) for i, root in enumerate(args.roots)]
        for label, size, padding, blocks, n in [
            ("typical", 60, 0, 45, 32), ("bare", 60, 0, 0, 32), ("wide", 100, 720, 3, 4)
        ]:
            for fmt in ("markdown", "json"):
                compare(bins, label, fixture(size, padding, blocks), fmt, n)
        emit(verified=True)
