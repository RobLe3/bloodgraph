"""Cross-check six dispatch labels against compiler output, without running fixtures."""

import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from dispatch_sites import SITES

ROOT = Path(__file__).resolve().parent / "dispatch"


def run(*args):
    return subprocess.check_output(args, text=True, cwd=ROOT, timeout=60)


def line(ext, fragment):
    rows = (ROOT / f"case.{ext}").read_text().splitlines()
    (n,) = (i for i, row in enumerate(rows, 1) if fragment in row)
    return n


def rust(tmp):
    mir = tmp / "probe.mir"
    run("rustc", "-Awarnings", "--emit=mir", "--crate-type=lib", "case.rs", "-o", mir)
    bodies = dict(re.findall(r"^fn (\w+)\(.*?\{(.*?)^\}", mir.read_text(), re.M | re.S))
    targets = {"Item": "impl Item {", "<Item as Sendable>": "impl Sendable for Item {"}
    for name in ("direct", "via_box", "selected", "constrained"):
        (owner,) = re.findall(r" = (.+?)::emit\(", bodies[name])
        if name == "constrained":
            if owner != "<T as Sendable>":
                raise ValueError(f"unexpected generic dispatch: {owner}")
            continue
        yield "rs", line("rs", f"fn {name}("), line("rs", targets[owner])


def java(tmp):
    jdk = Path(os.environ["JAVA_HOME"]) / "bin" if "JAVA_HOME" in os.environ else Path()
    run(jdk / "javac", "-proc:none", "-d", tmp, "case.java")
    code = run(jdk / "javap", "-c", "-classpath", tmp, "Example")
    types = {"I": "int", "Ljava/lang/String;": "String"}
    for method in ("byNumber", "byText"):
        body = code.split(f"int {method}();", 1)[1].split("\n\n", 1)[0]
        (descriptor,) = re.findall(r"// Method choose:\(([^)]*)\)I", body)
        yield "java", line("java", method), line("java", f"choose({types[descriptor]} ")


def go(tmp):
    asm = run(
        "go",
        "tool",
        "compile",
        "-S",
        "-l",
        "-p",
        "probe",
        "-o",
        tmp / "probe.o",
        "case.go",
    )
    call = line("go", "func Paint(")
    (owner,) = re.findall(rf"case\.go:{call}\)\s+CALL\s+probe\.(\w+)\.Color\(SB\)", asm)
    yield "go", call, line("go", f" {owner}) Color(")


def main():
    with TemporaryDirectory() as folder:
        observed = sorted(
            row for check in (rust, go, java) for row in check(Path(folder))
        )
    expected = sorted(
        (ext, site, dst) for ext, _, site, dst in SITES if ext in {"rs", "go", "java"}
    )
    if observed != expected or len(observed) != 6:
        raise ValueError(f"{observed=} != {expected=}")
    for ext, site, dst in observed:
        print(f"case.{ext}:{site} -> {dst}")


if __name__ == "__main__":
    main()
