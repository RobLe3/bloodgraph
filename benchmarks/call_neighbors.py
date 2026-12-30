"""Check scoped and aggregate MCP endpoints; report self-edges separately."""

import argparse
import os
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

from m1 import ROOT, references, session

WRAPPER = "driver.ts:2"
SELF = "driver.ts:3"
PROBE = "driver.ts:4"
METHOD = "impl.ts:1"
CASES = (
    ("callees", "save", "", [METHOD]),
    ("callers", "save", "", [WRAPPER, PROBE]),
    ("callees", "save", "driver.ts", [METHOD]),
    ("callers", "save", "impl.ts", [WRAPPER]),
    ("callees", "save", "impl.ts", []),
    ("callees", "probe", "", [WRAPPER]),
    ("callers", "recurse", "", [SELF]),
    ("callees", "recurse", "", [SELF]),
    ("callers", "branch", "", ["driver.ts:5", "driver.ts:6"]),
    ("callees", "branch", "", [PROBE, "driver.ts:5"]),
)


def endpoints(text, bg, op, symbol):
    if bg and text == "No matches.":
        return []
    if not bg and text.split("\n", 1)[0] == f'No {op} found for "{symbol}"':
        return []
    # The reference headings also contain declaration locations. Only
    # actual list items represent neighbors. Preserve duplicate endpoints.
    pattern = r"^([^:\n]+:\d+):\d+  " if bg else r"^- \w+ \(\w+\) - ([^:\n]+:\d+)\b"
    hits = re.findall(pattern, text, re.M)
    if bg:
        # Count the declaration annotations too. They occupy no external
        # result slot, but omitting one must fail this reference check.
        hits.extend(re.findall(r"^Self-call: ([^:\n]+:\d+):\d+  ", text, re.M))
    if not hits:
        raise ValueError(f"unrecognized response: {text!r}")
    return sorted(hits)


def compare(label, cmd):
    bg = label == "bloodgraph"
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        home, root = base / "home", base / "work"
        home.mkdir()
        root.mkdir()
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_NO_UPDATE_CHECK="1",
            CODEGRAPH_MCP_TOOLS="search,callers,callees",
        )
        (root / "driver.ts").write_text(
            "import {Writer} from './impl';\n"
            "export function save(){ Writer.save() }\n"
            "function recurse(){ recurse() }\n"
            "function probe(){save()}\n"
            "function branch(){ branch(); probe() }\n"
            "function visit(){ branch() }\n"
        )
        (root / "impl.ts").write_text("export class Writer { static save(){} }\n")
        init = ["index"] if bg else ["init", "-y", "--local-only", "."]
        sp.run(
            cmd + init, cwd=root, env=env, check=True, capture_output=True, timeout=60
        )
        with session(cmd, root, env, bg, raw=True, compat=bg) as rpc:
            for op, symbol, scope, expected in CASES:
                options = {"symbol": symbol}
                if scope:
                    options["file"] = scope
                reply = rpc(
                    "tools/call", {"name": "codegraph_" + op, "arguments": options}
                )
                if reply.get("isError"):
                    raise ValueError(reply)
                observed = endpoints(reply["content"][0]["text"], bg, op, symbol)
                match = observed == expected
                print(
                    label,
                    op,
                    symbol,
                    scope or "*",
                    "match" if match else "difference",
                    observed,
                )
                yield match


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.set_defaults(release_dist=None)
    args = parser.parse_args()
    outcomes = [
        result
        for name, cmd in references(args).items()
        for result in compare(name, cmd)
    ]
    raise SystemExit(not all(outcomes))
