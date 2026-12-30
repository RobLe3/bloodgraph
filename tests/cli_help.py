"""Help must work with neither a worker nor an indexed project."""

import argparse
import sys
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

APP = Path(__file__).resolve().parents[1] / "dist/bloodgraph"


class Help(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.cwd = base / "work"
        self.cwd.mkdir()
        self.app = shutil.copy2(APP, base / "bloodgraph")
        self.env = dict(os.environ, PATH="", HOME=str(base))

    def invoke(self, *args, ok=True):
        result = sp.run(
            [self.app, *args],
            cwd=self.cwd,
            env=self.env,
            input="",
            capture_output=True,
            text=True,
            timeout=4,
        )
        self.assertEqual(list(self.cwd.iterdir()), [])
        self.assertEqual(result.returncode, 0 if ok else 2, (args, result.stderr))
        self.assertFalse(result.stderr if ok else result.stdout)
        return result.stdout if ok else result.stderr

    def test_global_and_command_forms(self):
        usage = self.invoke("--help")
        self.assertEqual(self.invoke("-h"), usage)
        self.assertEqual(self.invoke("help"), usage)
        self.assertEqual(self.invoke(), usage)
        commands = {
            name
            for group in re.findall(r"^bloodgraph ([a-z|-]+)", usage, re.M)
            for name in group.split("|")
        }
        self.assertTrue(
            {
                "index",
                "sync",
                "serve",
                "query",
                "agent-config",
                "ui",
                "web",
                "import-codegraph",
            }
            <= commands
        )
        for command in sorted(commands):
            with self.subTest(command=command):
                focused = self.invoke(command, "--help")
                self.assertIn(f"bloodgraph {command}", focused)
                self.assertNotEqual(focused, usage)
                self.assertEqual(self.invoke("help", command), focused)
                self.assertEqual(self.invoke(command, "-h"), focused)
        self.assertEqual(
            self.invoke("serve", "--mcp", "--help"), self.invoke("help", "serve")
        )
        self.assertIn("--fresh", self.invoke("serve", "--help"))
        self.assertIn("--quiet", self.invoke("sync", "--help"))
        self.assertIn("--include-code", self.invoke("ui", "--help"))

    def test_reject_unknown_help_without_dispatch(self):
        for args in [("help", "bogus"), ("bogus", "--help"), ("help", "sync", "extra")]:
            self.assertTrue(self.invoke(*args, ok=False))


def live_help(args):
    sys.path.insert(0, str(APP.parents[1] / "benchmarks"))
    from m1 import references

    cases = [
        (["-h"], ""),
        (["sync", "--help"], "sync"),
        (["help", "sync"], "sync"),
        (["index", "-h"], "index"),
        (["serve", "--mcp", "--help"], "serve"),
        (["query", "--help"], "query"),
        (["context", "--help"], "context"),
    ]
    for label, cmd in references(args).items():
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            work = base / "work"
            home = base / "home"
            work.mkdir()
            home.mkdir()
            env = dict(
                os.environ,
                HOME=str(home),
                CODEGRAPH_TELEMETRY="0",
                CODEGRAPH_NO_UPDATE_CHECK="1",
                CODEGRAPH_NO_DAEMON="1",
                NO_COLOR="1",
            )
            program = "bloodgraph" if label == "bloodgraph" else "codegraph"
            for flags, command in cases:
                out = sp.run(
                    [*cmd, *flags],
                    input="",
                    cwd=work,
                    env=env,
                    text=True,
                    capture_output=True,
                    check=True,
                    timeout=10,
                )
                if f"{program} {command}" not in out.stdout or any(work.iterdir()):
                    raise ValueError(f"{label} help failed: {flags}")
            print(label, "7/7 help forms; project directory remained empty")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", help="also run both CodeGraph pins")
    parser.add_argument("--oracle", type=Path, default=APP.parents[1] / ".build/oracle")
    parser.set_defaults(bin_dir=APP.parent, release_dist=None)
    args, remaining = parser.parse_known_args()
    if args.node:
        live_help(args)
    unittest.main(argv=[sys.argv[0], *remaining])
