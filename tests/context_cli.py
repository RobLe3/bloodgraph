"""Task context contract with real local indexes; never use an existing session."""

import argparse
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
from coexist import BG


def check(cmd, label):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        work = base / "sample"
        home = base / "home"
        work.mkdir()
        home.mkdir()
        native = label == "bloodgraph"
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        if native:
            env["PATH"] = ""

        def run(*args, fail=False):
            p = sp.run(
                cmd + list(args),
                cwd=work,
                env=env,
                text=True,
                capture_output=True,
                timeout=60,
            )
            assert bool(p.returncode) == fail, (
                label,
                args,
                p.stderr[:300],
                p.stdout[:300],
            )
            return p.stdout

        api = work / "api.ts"
        api.write_text('export function renderPage(){return "page 🐝"}\n')
        (work / "app.ts").write_text(
            "import { renderPage } from './api';\nexport function updateView(){return renderPage()}\n"
        )
        run(*(["index"] if native else ["init", "--local-only", "-y", "."]))
        raw = run(
            "context",
            "--path",
            ".",
            "--format",
            "json",
            "--max-nodes",
            "8",
            "updateView",
        )
        context = json.loads(raw)
        assert context["query"] == "updateView"
        assert set(context) == {
            "query",
            "summary",
            "entryPoints",
            "nodes",
            "edges",
            "relatedFiles",
            "codeBlocks",
            "stats",
        }
        assert "updateView" in {x["name"] for x in context["entryPoints"]}
        by_id = {x["id"]: x["name"] for x in context["nodes"]}
        assert ("updateView", "renderPage") in {
            (by_id[e["source"]], by_id[e["target"]])
            for e in context["edges"]
            if e["kind"] == "calls"
        }, (label, by_id, context["edges"])
        assert context["stats"]["nodeCount"] == len(by_id) <= 8
        assert context["stats"]["edgeCount"] == len(context["edges"])
        assert context["stats"]["codeBlockCount"] == len(context["codeBlocks"]) > 0
        assert context["stats"]["totalCodeSize"] == sum(
            len(b["content"].encode("utf-16-le")) // 2 for b in context["codeBlocks"]
        )
        assert {"app.ts", "api.ts"} <= set(context["relatedFiles"])
        rendered = run("context", "updateView")
        assert "updateView" in rendered
        if native:
            assert context["summary"] in rendered
            assert "page 🐝" in rendered
            assert "updateView -> renderPage" in rendered
            structure = run("context", "updateView", "--no-code")
            assert "updateView -> renderPage" in structure
            assert "### Code" not in structure and "page 🐝" not in structure
        minimal = json.loads(
            run("context", "updateView", "-n", "1", "-f", "json", "--no-code")
        )
        assert minimal["codeBlocks"] == [] and minimal["stats"]["nodeCount"] == 1
        for flag, value in [("-f", "xml"), ("-n", "0")]:
            run("context", "updateView", flag, value, fail=True)
        if native:
            (work / "decoy.ts").write_text(
                "function explain() {} function renderPage(){return 42}"
            )
            run("sync")
            task = json.loads(run("context", "-f", "json", "explain", "updateView"))
            assert task["query"] == "explain updateView"
            assert {x["name"] for x in task["entryPoints"]} == {"updateView"}
            assert set(task["relatedFiles"]) == {"app.ts", "api.ts"}
            assert any("page 🐝" in b["content"] for b in task["codeBlocks"])
            run("context", "-n", "101", "updateView", fail=True)
            assert (
                json.loads(run("context", "-f", "json", "absentSpecificName"))["nodes"]
                == []
            )
            run("context", "--path", "..", "updateView", fail=True)
            api.write_text("export function renderPage(){return false}")
            run("context", "updateView", fail=True)
            assert "renderPage" in run("context", "updateView", "--no-code")
            api.write_text("export function renderPage(){return '" + "x" * 17000 + "'}")
            run("sync")
            clipped = run("context", "updateView", "-f", "json")
            assert (
                "omitted" in json.loads(clipped)["summary"]
                and len(clipped.encode()) < 65536
            )
            # A large fan-in with valid long identifiers can exceed the wire
            # budget through metadata alone. Keep a coherent graph prefix.
            (work / "wide.ts").write_text(
                "function rootMarker() {return 1}\n"
                + "".join(
                    f"function handler{i}_{'x' * 720}(){{rootMarker()}}\n"
                    for i in range(110)
                )
            )
            run("sync")
            for code in ([], ["--no-code"]):
                for fmt in ("json", "markdown"):
                    raw = run("context", "rootMarker", "-n", "100", "-f", fmt, *code)
                    assert len(raw.encode()) <= 65536
                    assert "omitted" in raw and "rootMarker" in raw
                    if fmt == "markdown":
                        continue
                    data = json.loads(raw)
                    ids = {n["id"] for n in data["nodes"]}
                    assert 1 < len(ids) < 100 and len(ids) == data["stats"]["nodeCount"]
                    assert data["entryPoints"][0]["id"] in ids
                    assert (
                        data["stats"]["edgeCount"] == len(data["edges"]) == len(ids) - 1
                    )
                    assert all(
                        e["source"] in ids and e["target"] in ids for e in data["edges"]
                    )
                    names = {n["name"] for n in data["nodes"]}
                    assert all(b["nodeName"] in names for b in data["codeBlocks"])
                    assert bool(data["codeBlocks"]) == (not code)
        print(label, "task context checks passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--node", help="also run both pinned references")
    args = parser.parse_args()
    if args.node:
        check(["codegraph"], "release")
        check(
            [args.node, BG.parents[1] / ".build/oracle/dist/bin/codegraph.js"],
            "development",
        )
    check([BG], "bloodgraph")
