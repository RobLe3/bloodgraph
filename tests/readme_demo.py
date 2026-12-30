"""Check the documented example without running Markdown as a shell script."""

import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Readme(unittest.TestCase):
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
