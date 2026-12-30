"""Compare default and explicit MCP tool selection in isolated temp roots."""

import argparse
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile

from coexist import BG, client, lookup


def inspect(cmd, bg):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        home, root = base / "home", base / "workspace"
        home.mkdir()
        root.mkdir()
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        env.pop("CODEGRAPH_MCP_TOOLS", None)
        (root / "math.ts").write_text("export function sharedMarker() { return 7 }\n")
        init = ["index"] if bg else ["init", "-y", "--local-only", "."]
        sp.run(cmd + init, cwd=root, env=env, check=True, stdout=sp.DEVNULL)
        args = (
            ["--compat", "codegraph"]
            if bg
            else ["--no-watch", "--no-telemetry", "--path", str(root)]
        )
        with client(cmd + ["serve", "--mcp", *args], root, env) as send:
            lookup(send, root, 3)
            assert send("ping", {}, 4) == {}
            schemas = {}
            for t in send.tools:
                schema = t["inputSchema"]
                schemas[t["name"]] = {
                    "type": schema["type"],
                    "required": sorted(schema.get("required", [])),
                    "properties": {
                        k: v["type"] for k, v in schema["properties"].items()
                    },
                }
            profile = dict(
                protocol=send.hello["protocolVersion"],
                tools="tools" in send.hello["capabilities"],
                schemas=schemas,
            )
            errors = {}
            for i, (label, params) in enumerate(
                [
                    ("missing", {}),
                    ("unknown", {}),
                    ("bounded", {"query": "sharedMarker", "maxFiles": 1}),
                    ("outOfRange", {"query": "sharedMarker", "maxFiles": 21}),
                    ("crossRoot", {"query": "sharedMarker", "projectPath": str(home)}),
                ],
                5,
            ):
                name = "no_such_tool" if label == "unknown" else "codegraph_explore"
                reply = send(
                    "tools/call", {"name": name, "arguments": params}, i, raw=True
                )
                if "error" in reply:
                    errors[label] = reply["error"]["code"]
                elif reply["result"].get("isError"):
                    errors[label] = "tool error"
                else:
                    errors[label] = "success"
                    if label == "bounded":
                        assert "sharedMarker" in reply["result"]["content"][0]["text"]
            lookup(send, root, 10)
            assert errors["bounded"] == "success"
            assert errors["missing"] != "success" and errors["unknown"] != "success"
            if bg:
                assert (
                    errors["crossRoot"] != "success"
                    and errors["outOfRange"] != "success"
                )

            def accepts(peer, suffix, args, request_id):
                reply = peer(
                    "tools/call",
                    {"name": "codegraph_" + suffix, "arguments": args},
                    request_id,
                    raw=True,
                )
                return "result" in reply and not reply["result"].get("isError")

            node = {"symbol": "sharedMarker", "includeCode": True}
            errors["unlistedNode"] = accepts(send, "node", node, 11)
            assert errors["unlistedNode"] is (not bg)
            if not bg:
                assert errors["outOfRange"] == errors["crossRoot"] == "success"
        # A non-default allowlist must control discovery and direct dispatch.
        env["CODEGRAPH_MCP_TOOLS"] = " explore , codegraph_node, node "
        with client(cmd + ["serve", "--mcp", *args], root, env) as send:
            assert sorted(t["name"] for t in send.tools) == [
                "codegraph_explore",
                "codegraph_node",
            ]
            assert accepts(send, "node", node, 3)
            assert not accepts(send, "callers", {"symbol": "sharedMarker"}, 4)
            lookup(send, root, 5)
        return profile, errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", default="node")
    parser.add_argument("--oracle", type=Path, default=BG.parents[1] / ".build/oracle")
    args = parser.parse_args()
    baseline = None
    for name, cmd in [
        ("release", ["codegraph"]),
        ("development", [args.node, args.oracle.resolve() / "dist/bin/codegraph.js"]),
        ("bloodgraph", [BG]),
    ]:
        profile, errors = inspect(cmd, name == "bloodgraph")
        print(name, json.dumps(profile), json.dumps(errors), flush=True)
        if baseline is None:
            baseline = profile
        assert profile == baseline, profile
