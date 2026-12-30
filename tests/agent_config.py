"""Test project-pinned editor entries in disposable homes, never an editor profile."""

import argparse
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import tomllib

from coexist import BG, client


def verify(send, work, other, *, native):
    def read(seq, scope):
        return send(
            "tools/call",
            {
                "name": ("bloodgraph_" if native else "codegraph_") + "explore",
                "arguments": {"query": "sharedMarker", "projectPath": str(scope)},
            },
            seq,
        )

    for i, scope in enumerate((work, other, "."), 3):
        result = read(i, scope)
        if scope == other:
            assert result["isError"], result
        else:
            assert not result.get("isError"), result
            assert "right_workspace" in result["content"][0]["text"], result
        assert "wrong_workspace" not in json.dumps(result)


def check_codex(command, base, content, entry):
    profile = base / "disposable"
    profile.mkdir()
    original = '[mcp_servers.neighbor]\ncommand = "unrelated-fixture"\n'
    config = profile / "config.toml"
    config.write_text(original + content)
    result = sp.run(
        [command, "mcp", "get", "bloodgraph", "--json"],
        env=dict(HOME=str(base), CODEX_HOME=str(profile), PATH=os.environ["PATH"]),
        cwd=base,
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    server = json.loads(result.stdout)["transport"]
    for field in ("command", "args"):
        assert server[field] == entry[field], field
    assert config.read_text() == original + content
    config.write_text(original)
    assert tomllib.loads(config.read_text()) == tomllib.loads(original)


def reference(command):
    with TemporaryDirectory() as h:
        base = Path(h).resolve()
        work = base / "work space"
        other = base / "launcher"
        env = dict(
            PATH=os.environ["PATH"],
            HOME=h,
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        for root, marker in ((work, "right_workspace"), (other, "wrong_workspace")):
            root.mkdir()
            (root / "app.ts").write_text(
                f'export function sharedMarker(){{return "{marker}"}}'
            )
            sp.run(
                [*command, "init", "--local-only", "-y", "."],
                cwd=root,
                env=env,
                capture_output=True,
                check=True,
                timeout=60,
            )
        with client(
            [
                *command,
                "serve",
                "--mcp",
                "--no-watch",
                "--no-telemetry",
                "--path",
                work,
            ],
            other,
            env,
        ) as send:
            for i, arguments in enumerate(
                [
                    {"query": "sharedMarker"},
                    {"query": "sharedMarker", "projectPath": str(work)},
                ],
                3,
            ):
                result = send(
                    "tools/call",
                    {"name": "codegraph_explore", "arguments": arguments},
                    i,
                )
                assert not result.get("isError"), result
                assert "right_workspace" in result["content"][0][
                    "text"
                ] and "wrong_workspace" not in json.dumps(result), result


def main(codex):
    with TemporaryDirectory() as h:
        base = Path(h).resolve()
        work = base / 'work "unit" 🐝'
        other = base / "other"
        env = dict(PATH="", HOME=h)
        for folder, marker in ((work, "right_workspace"), (other, "wrong_workspace")):
            folder.mkdir()
            (folder / "item.ts").write_text(
                f'export function sharedMarker(){{return "{marker}"}}'
            )
            sp.run([BG, "index"], cwd=folder, env=env, check=True, capture_output=True)
        sentinels = {}
        for location in [
            ".vscode/mcp.json",
            ".cursor/mcp.json",
            ".mcp.json",
            ".codex/config.toml",
            "AGENTS.md",
            ".codegraph/fixture",
        ]:
            file = work / location
            file.parent.mkdir(exist_ok=True)
            sentinels[file] = b"existing user content"
            file.write_bytes(sentinels[file])
        for kind in ("codex", "vscode", "cursor", "claude"):
            raw = sp.check_output(
                [BG, "agent-config", kind], cwd=work, env=env, text=True
            )
            if kind == "codex":
                entry = tomllib.loads(raw)["mcp_servers"]["bloodgraph"]
                if codex:
                    check_codex(codex, base, raw, entry)
            else:
                key = "servers" if kind == "vscode" else "mcpServers"
                entry = json.loads(raw)[key]["bloodgraph"]
                assert entry["type"] == "stdio"
            assert Path(entry["command"]) == BG
            assert entry["args"] == ["serve", "--mcp", "--path", str(work)]
            with client(
                [entry["command"], *entry["args"]], other, env, native=True
            ) as send:
                verify(send, work, other, native=True)
        with client(
            [BG, "serve", "--mcp", "--compat", "codegraph", "--path", work, "--fresh"],
            other,
            env,
        ) as send:
            verify(send, work, other, native=False)
        wrong = sp.run(
            [BG.with_name("bloodgraph-worker"), "--session", work],
            cwd=other,
            env=env,
            capture_output=True,
            input=b"",
            timeout=10,
        )
        assert wrong.returncode and b"worker root" in wrong.stderr
        for args in [
            ["serve", "--mcp", "--path", "."],
            ["serve", "--mcp", "--path", base],
            ["serve", "--mcp", "--path", work, "--path", other],
            ["serve", "--mcp", "--fresh", "--fresh"],
            ["agent-config", "unknown"],
        ]:
            p = sp.run(
                [BG, *args],
                cwd=work,
                env=env,
                input=b"",
                capture_output=True,
                timeout=10,
            )
            assert p.returncode == 2 and not p.stdout, args
        assert (
            sp.run(
                [BG, "agent-config", "codex"], cwd=base, env=env, capture_output=True
            ).returncode
            == 1
        )
        assert not (base / ".bloodgraph").exists()
        for file, original in sentinels.items():
            assert file.read_bytes() == original
        print(
            "4 project entries, 5 MCP launches and workspace isolation passed; Codex CLI:",
            "checked" if codex else "not exercised",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--codex", type=Path)
    parser.add_argument("--node", type=Path)
    args = parser.parse_args()
    main(args.codex)
    if args.node:
        reference(["codegraph"])
        reference([args.node, BG.parents[1] / ".build/oracle/dist/bin/codegraph.js"])
        print(
            "Both references selected the explicit project from a different indexed cwd."
        )
