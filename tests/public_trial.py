"""Check the documented isolated CLI examples on the pinned public sample."""

from pathlib import Path
import subprocess as sp
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "benchmarks/try_codegraph.py"


class PublicExamples(unittest.TestCase):
    def test_public_source_and_direct_calls(self):
        actions = ["query", "node", "callers", "callees", "impact"]
        commands = [f"python3 -B {SCRIPT} {action} isSourceFile" for action in actions]
        guide = (ROOT / "docs/DAILY.md").read_text().split("```sh\n", 1)[1]
        self.assertEqual(guide.split("```", 1)[0].splitlines(), commands)

        # Always run the known argument vectors, not Markdown text.
        def ask(action):
            return sp.check_output(
                [sys.executable, "-B", SCRIPT, action, "isSourceFile"],
                cwd=ROOT,
                timeout=100,
                text=True,
            ).splitlines()

        self.assertEqual(
            ask("query"), ["src/extraction/grammars.ts:251:7  function isSourceFile"]
        )
        node = ask("node")
        self.assertEqual(
            node[0], "src/extraction/grammars.ts:251:0  function isSourceFile"
        )
        source = ROOT / ".build/m1-src/codegraph/src/extraction/grammars.ts"
        # node includes the exported declaration, not just its name.
        self.assertEqual(node[1:], source.read_text().splitlines()[250:259])

        def names(items):
            return [line.rsplit(" ", 1)[-1] for line in items]

        callers = [
            "scanDirectory",
            "ExtractionOrchestrator::sync::isSource",
            "FileWatcher::handleChange",
            "ExtractionOrchestrator::getChangedFiles",
            "getGitChangedFiles::isSource",
        ]
        self.assertCountEqual(names(ask("callers")), callers)
        self.assertCountEqual(
            names(ask("callees")),
            ["isErlangAppFile", "isShopifyLiquidJson", "isPlayRoutesFile"],
        )
        self.assertIn("FileWatcher::handleChange", names(ask("impact")))


if __name__ == "__main__":
    unittest.main()
