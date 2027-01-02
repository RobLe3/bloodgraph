"""Disposable Python graphs, read through CLI, MCP and a live Node SDK."""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from coexist import BG, client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True, type=Path)
    node = parser.parse_args().node.resolve()
    for namespace in (False, True):
        for saved in ("direct", "saved", "rebound"):
            exercise(node, namespace, saved)


def exercise(node, namespace, saved):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "project"
        root.mkdir()
        module = "acme.jobs.lib" if namespace else "lib"
        provider = root.joinpath(*module.split(".")).with_suffix(".py")
        provider.parent.mkdir(parents=True, exist_ok=True)
        body = "    dispatch = push\n    return dispatch()" if saved == "saved" else "    return push()"
        if saved == "rebound":
            body = ("    dispatch = initial\n    keep = dispatch\n"
                    "    dispatch = dynamic\n    return keep()")
        setup = "initial = push\n" if saved == "rebound" else ""
        (root / "app.py").write_text(
            f"from {module} import tick as push\n{setup}def use():\n{body}\n"
            "def dynamic(obj): return getattr(obj, 'tick')()\n"
        )
        provider.write_text("def tick(): return 42\ndef unused(): pass\n")
        env = dict(os.environ, HOME=tmp, PATH="")

        def cli(*args):
            return json.loads(sp.check_output([BG, *args, "--json"], env=env, cwd=root, timeout=15))

        assert cli("index")["incomplete"] == 0
        assert cli("status")["callCoverage"]["exhaustive"] is False
        assert cli("status")["callCoverage"]["unresolvedPythonImportCalls"] == 0
        for op, query, expected in (("callers", "tick", ["use"]), ("callees", "use", ["tick"]),
                                    ("impact", "tick", ["use"]), ("callers", "unused", []),
                                    ("callees", "dynamic", [])):
            assert [r["name"] for r in cli(op, query)] == expected, op
        with client([BG, "serve", "--mcp"], root, env, native=True) as send:
            version = json.loads((BG.parents[1] / "sdk/node/package.json").read_text())["version"]
            assert send.hello["serverInfo"]["version"] == version, send.hello
            def read(seq, name, **args):
                result = send("tools/call", {"name": "bloodgraph_" + name, "arguments": args}, seq)
                assert not result.get("isError"), result
                return result["content"][0]["text"]

            assert "non-use" in json.loads(read(3, "status"))["callCoverage"]["warning"]
            assert "function use" in read(4, "callers", symbol="tick")
            assert "function tick" in read(5, "callees", symbol="use")
            assert read(6, "callers", symbol="unused").strip() == "No matches."
            assert "function use" in read(7, "impact", symbol="tick")
            assert "non-use" in next(t["description"] for t in send("tools/list", {}, 8)["tools"]
                                     if t["name"] == "bloodgraph_callers")
            mode = "namespace" if namespace else "module"
            sp.run([node, "--no-warnings", Path(__file__).with_suffix(".cjs"), mode, saved],
                   cwd=root, env=env, check=True, timeout=20)
            assert "function use" in read(9, "callers", symbol="tick")
            assert read(10, "callees", symbol="dynamic").strip() == "No matches."
            provider.rename(root / "renamed.py")
            assert cli("sync")["callCoverage"]["exhaustive"] is False
            assert json.loads(read(14, "status"))["callCoverage"]["unresolvedPythonImportCalls"] == 1
            assert read(11, "callees", symbol="use").strip() == "No matches."
            assert read(12, "callers", symbol="tick").strip() == "No matches."
            (root / "renamed.py").rename(provider)
            cli("sync")
            assert json.loads(read(15, "status"))["callCoverage"]["unresolvedPythonImportCalls"] == 0
            assert "function use" in read(13, "callers", symbol="tick")
        print(f"Python {mode} (saved={saved}): CLI, MCP and live SDK controls passed")


if __name__ == "__main__":
    main()
