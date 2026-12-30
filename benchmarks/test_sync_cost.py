"""Both versions returning the same stale graph is not a successful sync."""

from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from sync_cost import read_graph


class SyncCost(unittest.TestCase):
    def test_require_current_marker_and_exact_path(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / ".bloodgraph").mkdir()
            db = sqlite3.connect(root / ".bloodgraph/index.sqlite")
            try:
                db.executescript("""
                    CREATE TABLE symbols(path, name);
                    CREATE TABLE next_roots(root);
                    INSERT INTO next_roots VALUES('app');
                    INSERT INTO symbols VALUES('a.ts', 'bgSyncCostProbe1');
                    INSERT INTO symbols VALUES('b.ts', 'bgSyncCostProbe2');
                    INSERT INTO symbols VALUES('a.ts', 'unrelated');
                """)
            finally:
                db.close()
            with patch("sync_cost.snapshot", return_value={"symbols": 3}) as snap:
                with self.assertRaisesRegex(ValueError, "stale marker"):
                    read_graph(root, "a.ts", "bgSyncCostProbe2")
                snap.assert_not_called()
                self.assertEqual(
                    read_graph(root, "b.ts", "bgSyncCostProbe2"),
                    ({"symbols": 3}, [("app",)]),
                )
                snap.assert_called_once_with(root)


if __name__ == "__main__":
    unittest.main()
