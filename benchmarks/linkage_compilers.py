"""Compare cross-file C and C++ calls with Clang LLVM IR, without linking or running code."""

import argparse
from pathlib import Path
import re

from package_compilers import check, run


def sources(ext):
    files = {
        f"use.{ext}": """extern int rate(int);
extern int minimum(void);
int total(int i) {
    return rate(i) + rate(8) + minimum() + sizeof(rate(2));
}
""",
        f"prices.{ext}": """int rate(int units) { return units * 5; }
int minimum(void) { return 7; }
""",
        f"private.{ext}": """static int rate(int units) { return units; }
int fallback(void) { return rate(4); }
""",
    }
    if ext == "cpp":
        files["use.cpp"] = files["use.cpp"].replace(
            "    return rate(i)",
            "    if constexpr(false) rate(9);\n    return noexcept(rate(1)) + rate(i)",
        )
    return files


def linkage(tmp):
    """Match external object names, keeping repeated instructions and line numbers."""
    ext = next(tmp.glob("use.*")).suffix

    def ir(stem):
        standard = "-std=c++17" if ext == ".cpp" else "-std=c17"
        return run(tmp, "clang", standard, "-O0", "-gline-tables-only", "-S", "-emit-llvm",
                   stem + ext, "-o", "-")

    entry, provider, decoy = map(ir, ("use", "prices", "private"))
    definitions = re.findall(r"^define (?!internal\b).*?@([^(]+)\(", provider, re.M)
    hidden = re.findall(r"^define internal .*?@([^(]+)\(", decoy, re.M)
    if len(definitions) != 2 or len(hidden) != 1 or "rate" not in hidden[0]:
        raise ValueError(f"unexpected linkage: {definitions}, {hidden}")
    calls = re.findall(r"\bcall [^@\n]*@([^(]+)\(.*?\).*?!dbg !(\d+)", entry)
    lines = dict(re.findall(r"!(\d+) = !DILocation\(line: (\d+)", entry))
    targets = {}
    for symbol in definitions:
        name, line = next((name, line) for line, name in enumerate(("rate", "minimum"), 1)
                          if name in symbol)
        targets[symbol] = (name, line)
    expected = {"rate": 2, "minimum": 1}
    if (len(calls) != sum(expected.values()) or
            any(sum(callee == symbol for callee, _ in calls) != expected[name]
                for symbol, (name, _) in targets.items())):
        raise ValueError(f"unexpected calls: {calls}")
    return [("use" + ext, "total", int(lines[loc]), "prices" + ext, *targets[symbol])
            for symbol, loc in calls]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, required=True)
    cli = parser.parse_args().bin_dir.resolve() / "bloodgraph"
    if not all([check(cli, sources(ext), linkage) for ext in ("c", "cpp")]):
        raise SystemExit(1)
