"""An interrupted CodeGraph initialization is not a transferable index."""

from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from snapshot import export  # noqa: E402


class Export(unittest.TestCase):
    def test_partial_schema_stays_with_its_owner(self):
        for mode in ("WAL", "DELETE"):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                root = Path(tmp) / "work"
                directory = root / ".codegraph"
                directory.mkdir(parents=True)
                db = directory / "codegraph.db"
                dest = Path(tmp) / "snapshot.sqlite"
                lock = directory / "codegraph.lock"
                lock.write_text(str(os.getpid()))
                with closing(sqlite3.connect(db)) as owner:
                    owner.execute("PRAGMA journal_mode=" + mode)
                    owner.executescript(
                        "CREATE TABLE schema_versions(version INTEGER); CREATE TABLE nodes(id TEXT);"
                    )

                    def fingerprints():
                        return {
                            f.name: sha256(f.read_bytes()).digest()
                            for f in directory.iterdir()
                            if not f.name.endswith("-shm")
                        }

                    before = fingerprints()
                    with self.assertRaisesRegex(ValueError, "incomplete"):
                        export(owner, root, "test", dest)
                    self.assertFalse(dest.exists())
                    self.assertEqual(fingerprints(), before)
                    self.assertEqual(
                        owner.execute("SELECT COUNT(*) FROM nodes").fetchone(), (0,)
                    )
                    owner.execute("BEGIN IMMEDIATE")
                    with self.assertRaisesRegex(ValueError, "transaction"):
                        export(owner, root, "test", dest)
                    self.assertTrue(owner.in_transaction)
                    owner.rollback()


if __name__ == "__main__":
    unittest.main()
