"""Use two real MCP connections. Only the temporary project is initialized."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import select
import subprocess as sp
import tempfile

BG = Path(__file__).resolve().parents[1] / "dist/bloodgraph"


@contextmanager
def client(cmd, project, env, *, native=False):
    with sp.Popen(
        cmd, cwd=project, env=env, stdin=sp.PIPE, stdout=sp.PIPE, text=True
    ) as proc:

        def send(method, params, request_id=None, *, raw=False):
            data = {"jsonrpc": "2.0", "method": method, "params": params}
            if request_id is not None:
                data["id"] = request_id
            proc.stdin.write(json.dumps(data) + "\n")
            proc.stdin.flush()
            if request_id is None:
                return
            if not select.select([proc.stdout], [], [], 20)[0]:
                raise TimeoutError(method)
            result = json.loads(proc.stdout.readline())
            assert result["id"] == request_id, result
            if raw:
                return result
            assert "result" in result, result
            return result["result"]

        try:
            hello = send(
                "initialize",
                {
                    "protocolVersion": "2025-11-25" if native else "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "coexist-test", "version": "1"},
                },
                1,
            )
            assert hello["protocolVersion"] == (
                "2025-11-25" if native else "2024-11-05"
            ), hello
            send("notifications/initialized", {})
            available = send("tools/list", {}, 2)
            expected = "bloodgraph_explore" if native else "codegraph_explore"
            assert expected in {t["name"] for t in available["tools"]}
            send.hello = hello
            send.tools = available["tools"]
            yield send
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=10)
            except sp.TimeoutExpired:
                proc.terminate()
                raise


def lookup(send, project, seq):
    result = send(
        "tools/call",
        {
            "name": "codegraph_explore",
            "arguments": {"query": "sharedMarker", "projectPath": str(project)},
        },
        seq,
    )
    assert (
        not result.get("isError") and "sharedMarker" in result["content"][0]["text"]
    ), result


def main():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        home = base / "home"
        home.mkdir()
        proj = base / "workspace"
        proj.mkdir()
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        (proj / "math.ts").write_text("export function sharedMarker() { return 7 }\n")
        sp.run(
            ["codegraph", "init", "-y", "--local-only", "."],
            cwd=proj,
            env=env,
            check=True,
            stdout=sp.DEVNULL,
        )
        with client(
            [
                "codegraph",
                "serve",
                "--mcp",
                "--no-watch",
                "--no-telemetry",
                "--path",
                str(proj),
            ],
            proj,
            env,
        ) as cg:
            lookup(cg, proj, 3)
            sp.run([BG, "index"], cwd=proj, env=env, check=True)
            with client(
                [BG, "serve", "--mcp", "--compat", "codegraph"], proj, env
            ) as bg:
                lookup(bg, proj, 3)
                lookup(cg, proj, 4)
                sp.run([BG, "sync"], cwd=proj, env=env, check=True)
                lookup(bg, proj, 4)
            lookup(cg, proj, 5)
    print("Both clients answered; original session still usable after companion exit.")


if __name__ == "__main__":
    main()
