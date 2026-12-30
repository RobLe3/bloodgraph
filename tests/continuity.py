"""Client-driven focus handoff in disposable roots; no session credentials or history."""

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from coexist import BG, client

TOOLS = "explore,search,callers,callees,impact,node,files,status"


@dataclass(frozen=True)
class Focus:
    project: Path
    file: str
    line: int
    symbol: str


def resume(connection, focus, request_id, *, approved=False):
    """The host explicitly approves a new read, not a transfer of server state."""
    if not approved:
        raise PermissionError("No handoff approved")
    args = {
        "projectPath": str(focus.project),
        "symbol": focus.symbol,
        "file": focus.file,
        "line": focus.line,
        "includeCode": True,
    }
    return connection(
        "tools/call", {"name": "codegraph_node", "arguments": args}, request_id
    )


def schema(send):
    return {
        t["name"]: (
            sorted(t["inputSchema"].get("required", [])),
            {
                k: (v["type"], v.get("default"), v.get("enum"))
                for k, v in t["inputSchema"]["properties"].items()
            },
        )
        for t in send.tools
    }


def body(reply):
    assert not reply.get("isError"), reply
    return reply["content"][0]["text"]


def check(cmd, label):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root = base / "work"
        home = base / "home"
        other = base / "different"
        for directory in [root, home, other]:
            directory.mkdir()
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_MCP_TOOLS=TOOLS,
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        local = dict(env, PATH="")
        focus = Focus(root, "app.ts", 2, "currentFocus")
        initial = (
            "// synthetic fixture\nexport function currentFocus() { return 4123 }\n"
        )
        source = root / focus.file
        source.write_text(initial)
        (other / focus.file).write_text(initial.replace("4123", "9881"))
        for args in [cmd + ["init", "--local-only", "-y", "."], [BG, "index"]]:
            sp.run(args, cwd=root, env=env, check=True, capture_output=True, timeout=60)
        live = cmd + [
            "serve",
            "--mcp",
            "--no-watch",
            "--no-telemetry",
            "--path",
            str(root),
        ]
        companion = [BG, "serve", "--mcp", "--compat", "codegraph"]
        with client(live, root, env) as original:
            first = resume(original, focus, 3, approved=True)
            assert "return 4123" in body(first)
            with client(companion, root, local) as secondary:
                actual, expected = schema(secondary), schema(original)
                assert actual.keys() == expected.keys()
                assert actual["codegraph_node"] == expected["codegraph_node"]
                assert actual["codegraph_explore"] == expected["codegraph_explore"]
                for name in sorted(expected):
                    missing = sorted(expected[name][1].keys() - actual[name][1].keys())
                    if missing:
                        print(label, name, "missing options:", ", ".join(missing))
                try:
                    resume(secondary, focus, 3)
                except PermissionError:
                    pass
                else:
                    raise AssertionError("handoff must be opt-in")
                bad = Focus(other, focus.file, 2, focus.symbol)
                assert resume(secondary, bad, 4, approved=True)["isError"]
                assert "return 4123" in body(resume(secondary, focus, 5, approved=True))
                assert original("ping", {}, 4) == {}
                source.write_text(initial.replace("4123", "7270"))
                assert resume(secondary, focus, 6, approved=True)["isError"]
                sp.run(
                    [BG, "sync"], cwd=root, env=local, check=True, capture_output=True
                )
                assert "return 7270" in body(resume(secondary, focus, 7, approved=True))
            # The host retains only a focus, not a previously emitted answer.
            with client(companion, root, local) as reconnected:
                latest = body(resume(reconnected, focus, 3, approved=True))
                assert "return 7270" in latest and "4123" not in latest
            # Revert only our synthetic edit and resume on the original connection.
            source.write_text(initial)
            assert original("ping", {}, 5) == {}
            assert "return 4123" in body(resume(original, focus, 6, approved=True))
            print(label, "focus, scoped reread, reconnect and rollback passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default="node")
    parser.add_argument("--oracle", type=Path, default=BG.parents[1] / ".build/oracle")
    args = parser.parse_args()
    check(["codegraph"], "release")
    check([args.node, args.oracle.resolve() / "dist/bin/codegraph.js"], "development")
