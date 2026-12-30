"""Client-driven focus handoff in disposable roots; no session credentials or history."""

import argparse
from itertools import count
import sys
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from coexist import BG, client

TOOLS = "explore,search,callers,callees,impact,node,files,status"


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from focus import Focus, Unavailable, resume  # noqa: E402


def request_node(connection, focus, request_id):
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


def schema(send, *, companion=False):
    """Compare every validation keyword after checking two deliberate restrictions."""
    tools = {}
    for tool in send.tools:
        name = tool["name"]
        assert name not in tools
        spec = dict(tool["inputSchema"])
        spec["required"] = sorted(spec.get("required", []))
        fields = {
            k: {key: value for key, value in v.items() if key != "description"}
            for k, v in spec["properties"].items()
        }
        spec["properties"] = fields
        if companion:
            assert spec.pop("additionalProperties") is False
            if name == "codegraph_explore":
                assert fields["maxFiles"].pop("minimum") == 1
                assert fields["maxFiles"].pop("maximum") == 20
        tools[name] = (tool.get("annotations"), spec)
    return tools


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
        ids = count(10)

        def handoff(send, approved=False):
            def call(tool, params):
                return send("tools/call", dict(name=tool, arguments=params), next(ids))

            return resume(
                focus,
                root=root,
                approve=lambda target: approved and target == focus,
                call=call,
            )

        with client(live, root, env) as original:
            first = request_node(original, focus, 3)
            assert "return 4123" in body(first)
            with client(companion, root, local) as secondary:
                actual, expected = schema(secondary, companion=True), schema(original)
                assert len(actual) == 8 and actual == expected, {
                    key: (actual.get(key), expected.get(key))
                    for key in actual.keys() | expected.keys()
                    if actual.get(key) != expected.get(key)
                }
                try:
                    handoff(secondary)
                except PermissionError:
                    pass
                else:
                    raise AssertionError("handoff must be opt-in")
                bad = Focus(other, focus.file, 2, focus.symbol)
                assert request_node(secondary, bad, 4)["isError"]
                assert "return 4123" in handoff(secondary, True)
                assert original("ping", {}, 4) == {}
                source.write_text(initial.replace("4123", "7270"))
                try:
                    handoff(secondary, True)
                except Unavailable:
                    pass
                else:
                    raise AssertionError("stale source was reused")
                sp.run(
                    [BG, "sync"], cwd=root, env=local, check=True, capture_output=True
                )
                assert "return 7270" in handoff(secondary, True)
            # The host retains only a focus, not a previously emitted answer.
            with client(companion, root, local) as reconnected:
                latest = handoff(reconnected, True)
                assert "return 7270" in latest and "4123" not in latest
            # Revert only our synthetic edit and resume on the original connection.
            source.write_text(initial)
            assert original("ping", {}, 5) == {}
            assert "return 4123" in body(request_node(original, focus, 6))
            print(label, "focus, scoped reread, reconnect and rollback passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default="node")
    parser.add_argument("--oracle", type=Path, default=BG.parents[1] / ".build/oracle")
    args = parser.parse_args()
    check(["codegraph"], "release")
    check([args.node, args.oracle.resolve() / "dist/bin/codegraph.js"], "development")
