from contextlib import closing
import sqlite3
import unittest

from storage_cost import usage, changes


class MainFileCost(unittest.TestCase):
    def test_removing_an_index_frees_pages_without_shrinking_the_file(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("PRAGMA auto_vacuum=NONE")
            db.execute("CREATE TABLE edges(name text)")
            db.executemany("INSERT INTO edges VALUES (?)", [("a" * 80,)] * 300)
            db.execute("CREATE INDEX names ON edges(name)")
            try:
                before = usage(db)
            except sqlite3.OperationalError as e:
                if "no such table: dbstat" in str(e):
                    self.skipTest("SQLite built without dbstat")
                raise
            db.execute("DROP INDEX names")
            rows = {r["object"]: r for r in changes("sample", before, usage(db))}
            self.assertLess(rows["names"]["delta"], 0)
            self.assertEqual(rows["names"]["candidate"], 0)
            self.assertEqual(rows["<free>"]["delta"], -rows["names"]["delta"])
            self.assertEqual(sum(r["delta"] for r in rows.values()), 0)


if __name__ == "__main__":
    unittest.main()
