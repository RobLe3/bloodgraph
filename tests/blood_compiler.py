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
    def test_namespace_rebinding(self):
        # The same written path first names an absolute declaration, then a
        # namespace-relative one. Compare compiler callers on every revision.
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copyfile(
                ROOT / "tests/fixtures/blood/package.blood", root / "package.blood"
            )
            src = root / "src"
            src.mkdir()
            (src / "entry.blood").write_text(
                "namespace example\npub fn main() -> u8 { other.client.run() }\n"
                "pub fn value() -> u8 { 0 }\n"
                "namespace other.client\npub fn run() -> u8 { example.value() }\n"
            )
            local = src / "local.blood"

            def compare(command):
                sp.run(["blood", "check"], cwd=root, check=True)
                names = ["example.value", "other.client.run"]
                if local.exists():
                    names.append("other.client.example.value")
                graph = json.loads(
                    sp.check_output(
                        [
                            "blood",
                            "show",
                            "--json",
                            "--callers",
                            "--kind",
                            "calls",
                            *names,
                        ],
                        cwd=root,
                    )
                )
                expected = sorted(
                    (caller["name"], item["target"])
                    for item in graph["items"]
                    for caller in item["callers"]
                )
                self.assertEqual(len(expected), 2)
                sp.run([APP, command], cwd=root, check=True, capture_output=True)
                with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
                    actual = db.execute("""SELECT a.q,b.q FROM edges e
                        JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
                        WHERE e.kind='calls' ORDER BY a.q,b.q""").fetchall()
                self.assertEqual(actual, expected)
                return actual

            baseline = compare("index")
            local.write_text(
                "namespace other.client.example\npub fn value() -> u8 { 1 }\n"
            )
            self.assertNotEqual(compare("sync"), baseline)
            local.unlink()
            self.assertEqual(compare("sync"), baseline)
            self.assertEqual(compare("index"), baseline)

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
                 WHERE s.kind!='test'
                """)
                )
                # The compiler includes the attribute in the source span.
                # Its signature and visibility still describe the declaration.
                public = {
                    x["name"]
                    for x in data["sigs"]
                    if x["kind"] == "fn" and x["visibility"] == "pub"
                }
                self.assertIn("example.total", public)
                self.assertEqual(
                    public,
                    {
                        q
                        for (q,) in db.execute(
                            "SELECT q FROM symbols WHERE kind='function' AND exported=1"
                        )
                    },
                )
                total = next(x for x in data["sigs"] if x["name"] == "example.total")
                sig = db.execute(
                    "SELECT sig FROM symbols WHERE q='example.total'"
                ).fetchone()[0]
                self.assertEqual(
                    sig.split("{", 1)[0].strip(),
                    total["sig"]
                    .replace("example.total", "total")
                    .split("{", 1)[0]
                    .strip(),
                )
                names = [x["name"] for x in data["sigs"] if x["kind"] == "fn"]
                graph = json.loads(
                    sp.check_output(
                        [
                            "blood",
                            "show",
                            "--json",
                            "--callers",
                            "--kind",
                            "calls",
                            *names,
                        ],
                        cwd=src,
                    )
                )
                self.assertEqual({x["target"] for x in graph["items"]}, set(names))
                for item in graph["items"]:
                    self.assertEqual(item["edges"], "calls")
                    self.assertEqual(item["mode"], "direct")
                    self.assertEqual(item["count"], len(item["callers"]))
                    observed = db.execute(
                        """
                      SELECT a.q,a.path,a.start FROM edges e JOIN symbols a ON a.id=e.src
                      JOIN symbols b ON b.id=e.dst WHERE b.q=? AND e.kind='calls'""",
                        (item["target"],),
                    ).fetchall()
                    self.assertCountEqual(
                        observed,
                        [(x["name"], x["file"], x["line"]) for x in item["callers"]],
                        item["target"],
                    )
                contracts = json.loads(
                    sp.check_output(
                        [
                            "blood",
                            "show",
                            "--json",
                            "--callers",
                            "--kind",
                            "all",
                            "example.Counter",
                            "example.Counter.Fixed",
                            "example.InvalidSize",
                        ],
                        cwd=src,
                    )
                )
                self.assertEqual(len(contracts["items"]), 3)
                for item in contracts["items"]:
                    edges = db.execute(
                        """
                      SELECT a.q FROM edges e JOIN symbols a ON a.id=e.src
                      JOIN symbols b ON b.id=e.dst WHERE b.q=? AND e.kind IN
                        ('provides','default_layer','fails','needs','implements')""",
                        (item["target"],),
                    ).fetchall()
                    self.assertCountEqual(
                        [row[0] for row in edges],
                        [x["name"] for x in item["callers"]],
                        item["target"],
                    )
            self.assertCountEqual(expected, actual)


if __name__ == "__main__":
    unittest.main(verbosity=2)
