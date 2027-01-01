"""Check same-package call identities against Go assembly and Java bytecode.

Run with --bin-dir dist. No package manager, user sources or fixture execution.
"""

import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from tempfile import TemporaryDirectory

GO = {
    "use.go": """package probe
func total() int { return rate(1)+rate(2) }
func shadow(rate func(int) int) int { return rate(1) }
func nested() int { rate := func(n int) int {return n}; return rate(1) }
""",
    "rates.go": """package probe
func rate(n int) int { return n+1 }
""",
    "decoy.go": """package probe
type Other struct{}
func (o Other) rate(n int) int {return 5}
""",
}
JAVA = {
    "Checkout.java": """package probe;
class Checkout {
 static int total() { return Rates.rate(1)+Rates.rate(2L)+Rates.rate(3); }
 static int shadow(Other Rates) { return Rates.rate(1); }
}
""",
    "Rates.java": """package probe;
class Rates {
 static int rate(int i) { return i; }
 static int rate(long l) { return 7; }
}
""",
    "Other.java": """package probe;
class Other { int rate(int i) { return 3; } }
""",
}


def run(folder, *cmd):
    return subprocess.check_output(cmd, cwd=folder, text=True, timeout=30)


def assembly(tmp):
    asm = run(tmp, "go", "tool", "compile", "-S", "-l", "-p", "probe",
              "-o", "probe.o", *GO)
    sites = re.findall(r"use.go:(\d+)\)\s+CALL\s+probe\.rate\(SB\)", asm)
    if sites != ["2", "2"]:
        raise ValueError(f"unexpected direct Go calls: {sites}")
    return [("use.go", "total", int(site), "rates.go", "rate", 2) for site in sites]


def bytecode(tmp):
    jdk = Path(os.environ["JAVA_HOME"]) / "bin" if "JAVA_HOME" in os.environ else Path()
    run(tmp, jdk / "javac", "-proc:none", "-d", tmp, *JAVA)
    code = run(tmp, jdk / "javap", "-c", "-classpath", tmp, "probe.Checkout")
    at = code.split("int total();")[1].split("\n\n")[0]
    types = re.findall(r"invokestatic.*// Method probe/Rates.rate:\((.)\)I", at)
    if types != ["I", "J", "I"] or "Method probe/Other.rate:(I)I" not in code:
        raise ValueError(f"unexpected Java targets: {code}")
    return [("Checkout.java", "probe::Checkout::total", 3, "Rates.java", "probe::Rates::rate",
             {"I": 3, "J": 4}[ty]) for ty in types]


def check(binary, sources, oracle):
    with TemporaryDirectory() as folder:
        tmp = Path(folder)
        work = tmp / "copy"
        work.mkdir()
        for name, body in sources.items():
            (tmp / name).write_text(body)
            (work / name).write_text(body)
        expected = Counter(oracle(tmp))
        subprocess.run([binary, "index", "--json"], cwd=work, check=True, timeout=30,
                       env={"HOME": folder, "PATH": ""}, capture_output=True)
        with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
            actual = Counter(db.execute("""
                SELECT a.path,a.q,e.line,b.path,b.q,b.start
                FROM edges e JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
                WHERE e.kind='calls' AND a.path!=b.path
            """))
        missing, extra = expected-actual, actual-expected
        print(json.dumps(dict(oracle=oracle.__name__, expected=list(expected.elements()),
                              missing=list(missing.elements()), extra=list(extra.elements()))))
        return not missing and not extra


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, required=True)
    cli = parser.parse_args().bin_dir.resolve() / "bloodgraph"
    if not all([check(cli, GO, assembly), check(cli, JAVA, bytecode)]):
        raise SystemExit(1)
