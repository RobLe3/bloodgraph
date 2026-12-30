"""Rehearse a two-binary layout in temporary directories, not a system installer."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
CURRENT = ROOT / "dist"
PREVIOUS = None
EXE = ".exe" if os.name == "nt" else ""
TOOLS = ("bloodgraph" + EXE, "bloodgraph-worker" + EXE)


class RelocatedBuild(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / "Example project Ω"
        self.home = self.root / "empty home"
        for folder in [self.project, self.home, self.project / ".codegraph"]:
            folder.mkdir()
        self.index = self.project / ".bloodgraph/index.sqlite"
        self.sentinels = {
            self.project / ".codegraph" / "preserve": "original placeholder",
            self.home / "unrelated.json": "{}",
            self.project / "example.ts": "export function localSum(){return 42}",
        }
        for p, text in self.sentinels.items():
            p.write_bytes(text.encode())

    def stage(self, pair, label):
        folder = self.root / label
        folder.mkdir()
        for name in TOOLS:
            src = pair / name
            self.assertTrue(src.is_file() and not src.is_symlink())
            copy = folder / name
            shutil.copy2(src, copy)
            self.assertEqual(
                sha256(copy.read_bytes()).digest(), sha256(src.read_bytes()).digest()
            )
        return folder

    def invoke(self, folder, *args, fail=False):
        env = {
            k: os.environ[k]
            for k in ("SYSTEMROOT", "WINDIR", "TMPDIR", "TEMP", "TMP")
            if k in os.environ
        }
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), PATH=str(folder))
        result = sp.run(
            [folder / TOOLS[0], *args, "--json"],
            env=env,
            cwd=self.project,
            capture_output=True,
            text=True,
            timeout=20,
        )
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def verify(self, folder):
        self.assertEqual(
            self.invoke(folder, "node", "localSum")[0]["body"],
            "export function localSum(){return 42}",
        )

    def check_files(self):
        for p, text in self.sentinels.items():
            self.assertEqual(p.read_bytes(), text.encode())

    def test_move_pair_and_remove_only_owned_files(self):
        origin = self.stage(CURRENT, "install")
        moved = origin.rename(self.root / "moved bin Ω")
        unrelated = moved / "leave me.txt"
        unrelated.write_bytes(b"keep")
        self.assertEqual(self.invoke(moved, "index")["incomplete"], 0)
        self.verify(moved)
        (moved / TOOLS[1]).unlink()
        self.invoke(moved, "status", fail=True)
        (moved / TOOLS[0]).unlink()
        self.assertEqual(list(moved.iterdir()), [unrelated])
        self.assertEqual(unrelated.read_bytes(), b"keep")
        self.assertTrue(self.index.is_file())
        self.check_files()

    def test_index_migration_and_rollback(self):
        if not PREVIOUS:
            self.skipTest("supply --previous with a different supported index version")
        old = self.stage(PREVIOUS, "old pair")
        new = self.stage(CURRENT, "new pair")
        self.invoke(old, "index")
        self.verify(old)
        copy = self.root / "synthetic-backup.sqlite"
        with (
            closing(sqlite3.connect(self.index)) as db,
            closing(sqlite3.connect(copy)) as backup,
        ):
            db.backup(backup)
            version = db.execute("PRAGMA user_version").fetchone()[0]
        self.assertIn("sync", self.invoke(new, "status", fail=True))
        self.invoke(new, "sync")
        self.verify(new)
        self.assertIn("unsupported", self.invoke(old, "status", fail=True))
        with (
            closing(sqlite3.connect(self.index)) as db,
            closing(sqlite3.connect(copy)) as backup,
        ):
            self.assertGreater(db.execute("PRAGMA user_version").fetchone()[0], version)
            backup.backup(db)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], version)
        self.verify(old)
        self.check_files()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", type=Path, default=CURRENT)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    CURRENT = args.current.resolve()
    PREVIOUS = args.previous.resolve() if args.previous else None
    unittest.main(argv=[__file__], verbosity=2)
