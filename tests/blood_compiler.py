"""Compare top-level Blood declarations with the compiler in a disposable root."""

import json
import shutil
import sqlite3
import subprocess as sp
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "dist/bloodgraph"


class Compiler(unittest.TestCase):
    def test_declarations(self):
        fixture = ROOT / "tests/fixtures/blood"
        with TemporaryDirectory() as tmp:
            src = Path(tmp)
            shutil.copyfile(fixture / "package.blood", src / "package.blood")
            shutil.copytree(fixture / "src", src / "src")
            sp.run(["blood", "check"], cwd=src, check=True)
            data = json.loads(
                sp.check_output(
                    ["blood", "map", "--json", "--sig", "example.*"], cwd=src
                )
            )
            expected = [
                (x["file"], x["name"], "function" if x["kind"] == "fn" else x["kind"])
                for x in data["sigs"]
            ]
            self.assertIn(
                ("src/generic.blood", "example.Weight_for_Parcel", "impl"), expected
            )
            report = json.loads(sp.check_output([APP, "index"], cwd=src))
            self.assertEqual(report["incomplete"], 0)
            with closing(sqlite3.connect(src / ".bloodgraph/index.sqlite")) as db:
                actual = list(
                    db.execute("""
                 SELECT s.path,s.q,s.kind FROM symbols s
                 JOIN edges e ON e.dst=s.id AND e.kind='contains'
                 JOIN symbols parent ON parent.id=e.src AND parent.kind='file'
                """)
                )
            self.assertCountEqual(expected, actual)


if __name__ == "__main__":
    unittest.main(verbosity=2)
