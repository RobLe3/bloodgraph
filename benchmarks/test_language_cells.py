"""Small scorer controls; no source checkout or reference executable required."""

from contextlib import closing
import sqlite3
import unittest

from language_cells import score, fixture


class Cells(unittest.TestCase):
    def test_require_complete_locations_and_reject_cross_file_edges(self):
        item = fixture("ts", "src")
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
              CREATE TABLE symbols(id PRIMARY KEY,path,name,start);
              CREATE TABLE edges(src,dst,kind);
            """)

            def result():
                return score(db, True, "src", "ts", item)

            self.assertEqual(result()["exact"], 0)
            for i, (name, ln) in enumerate(item[1].items()):
                db.execute(
                    "INSERT INTO symbols VALUES(?,?,?,?)", (i, "src/case.ts", name, ln)
                )
            self.assertEqual(result()["declarations"], 3)
            self.assertEqual(result()["exact"], 0)
            db.execute("INSERT INTO edges VALUES(1,0,'calls')")
            self.assertEqual(result()["exact"], 1)
            db.execute("INSERT INTO symbols VALUES(3,'vendor/case.ts','app_ts_leaf',1)")
            db.execute("INSERT INTO edges VALUES(1,3,'calls')")
            self.assertEqual(result()["extra"], 1)
            self.assertEqual(result()["exact"], 0)
            db.execute("DELETE FROM edges WHERE dst=3")
            db.execute("UPDATE symbols SET start=99 WHERE id=2")
            self.assertEqual(result()["declarations"], 2)
            self.assertEqual(result()["exact"], 0)
