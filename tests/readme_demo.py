"""Check the documented example without running Markdown as a shell script."""

import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Readme(unittest.TestCase):
    def test_preview_version_matches_sdk_and_guide(self):
        version = json.loads((ROOT / "sdk/node/package.json").read_text())["version"]
        self.assertIn(f"**Source preview: `{version}`**", (ROOT / "README.md").read_text())
        with TemporaryDirectory() as work:
            output = sp.check_output(
                [ROOT / "dist/bloodgraph", "--version"], cwd=work,
                env={"PATH": "", "HOME": work}, text=True, timeout=10,
            )
        self.assertEqual(output.strip(), version)

    def test_workspace_examples_return_real_matches(self):
        guide = (ROOT / "README.md").read_text()
        block = (
            guide.split("## Query a workspace", 1)[1]
            .split("```sh", 1)[1]
            .split("```", 1)[0]
        )
        lines = [line.partition("#")[0].strip() for line in block.splitlines()]
        commands = [
            "index",
            "status",
            "status --changes --json",
            "files",
            "query render --json",
            "node render",
            "callers render",
            "sync",
        ]
        self.assertEqual(
            [s for s in lines if s.startswith('"$bg"')],
            ['"$bg" ' + command for command in commands],
        )
        with TemporaryDirectory() as work:
            (Path(work) / "demo.ts").write_text(
                "function render() {}\nexport function preview() { render() }\n"
            )
            # Run only fixed argument vectors, never the text from the guide.
            results = [
                sp.check_output(
                    [ROOT / "dist/bloodgraph", *command.split()],
                    cwd=work,
                    text=True,
                    timeout=15,
                )
                for command in commands
            ]
            index, status, scan, files, query, node, callers, sync = results
            self.assertEqual(json.loads(scan)["pendingChanges"], dict(added=0, modified=0, removed=0))
            self.assertFalse(json.loads(scan)["resolutionChanged"])
            self.assertEqual(json.loads(index)["files"], 1)
            self.assertEqual(json.loads(status)["incomplete"], 0)
            self.assertEqual([row["path"] for row in json.loads(files)], ["demo.ts"])
            self.assertEqual([row["name"] for row in json.loads(query)], ["render"])
            self.assertIn("function render() {}", node)
            self.assertIn("function preview", callers)
            self.assertEqual(json.loads(sync)["changed"], 0)

    def test_import_examples_find_an_affected_test(self):
        guide = (ROOT / "README.md").read_text()
        block = (
            guide.split("## Trace file imports", 1)[1]
            .split("```sh", 1)[1]
            .split("```", 1)[0]
        )
        self.assertEqual(
            block.strip().splitlines(),
            [
                "dist/bloodgraph cycles --json",
                "dist/bloodgraph affected src/utils.ts --depth 5 --json",
                "git diff --name-only | dist/bloodgraph affected --stdin --quiet",
            ],
        )
        with TemporaryDirectory() as work:
            src = Path(work) / "src"
            src.mkdir()
            (src / "utils.ts").write_text("export function render() {}\n")
            (src / "utils.test.ts").write_text(
                "import { render } from './utils'\nrender()\n"
            )

            def bg(*args, changes=None):
                return sp.check_output(
                    [ROOT / "dist/bloodgraph", *args],
                    cwd=work,
                    text=True,
                    input=changes,
                    timeout=15,
                )

            bg("index")
            self.assertEqual(json.loads(bg("cycles", "--json"))["cycles"], [])
            result = json.loads(
                bg("affected", "src/utils.ts", "--depth", "5", "--json")
            )
            self.assertEqual(result["affectedTests"], ["src/utils.test.ts"])
            quiet = bg("affected", "--stdin", "--quiet", changes="src/utils.ts\n")
            self.assertEqual(quiet.splitlines(), result["affectedTests"])

    def test_preview_follows_an_edit_across_fresh_processes(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            home = folder / "home"
            project = folder / "demo"
            home.mkdir()
            project.mkdir()

            def run(*cmd):
                return json.loads(sp.check_output(
                    [ROOT / "dist/bloodgraph", *cmd, "--json"],
                    cwd=project, text=True, timeout=15,
                    env=dict(os.environ, HOME=str(home), PATH=""),
                ))

            source = project / "example.ts"
            source.write_text("function leaf() {}\nfunction before() { leaf() }\n")
            self.assertEqual(run("index")["calls"], 1)
            self.assertEqual([x["name"] for x in run("callers", "leaf")], ["before"])
            source.write_text("function leaf() {}\nfunction after() { leaf() }\n")
            self.assertEqual(run("sync")["changed"], 1)
            self.assertEqual([x["name"] for x in run("callers", "leaf")], ["after"])
            self.assertEqual(run("status")["incomplete"], 0)
            self.assertFalse((project / ".codegraph").exists())

    def test_first_index_and_path(self):
        guide = (ROOT / "README.md").read_text()
        snippet = (
            guide.split("## Build and test", 1)[1]
            .split("```sh", 1)[1]
            .split("```", 1)[0]
        )
        source = ["function render() {}", "export function preview() { render() }"]
        self.assertIn(" ".join(f"'{s}'" for s in source), snippet)
        with TemporaryDirectory() as work:

            def bg(*args):
                self.assertIn('"$bg" ' + " ".join(args) + "\n", snippet)
                return sp.check_output(
                    [ROOT / "dist/bloodgraph", *args], cwd=work, text=True, timeout=15
                )

            (Path(work) / "demo.ts").write_text("\n".join(source) + "\n")
            status = json.loads(bg("index"))
            self.assertEqual(
                (status["files"], status["calls"], status["incomplete"]), (1, 1, 0)
            )
            self.assertIn("function preview", bg("callers", "render"))
            self.assertEqual(
                bg("path", "preview", "render").strip(),
                "preview (demo.ts:2) -> render (demo.ts:1)",
            )


if __name__ == "__main__":
    unittest.main()
