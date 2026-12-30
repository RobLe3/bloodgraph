from contextlib import closing
import sqlite3
import unittest

from graph_equivalence import compare_table


class StoredRows(unittest.TestCase):
    def test_duplicates_order_and_schema(self):
        with (
            closing(sqlite3.connect(":memory:")) as a,
            closing(sqlite3.connect(":memory:")) as b,
        ):
            items = [(1, None), (1, None), (2, "calls")] * 1025
            for db, rows in ((a, items), (b, reversed(items))):
                db.execute("create table edges(line integer,kind text)")
                db.executemany("insert into edges values(?,?)", rows)
            self.assertEqual(compare_table(a, b, "edges"), len(items))
            b.execute("delete from edges where rowid=1")
            with self.assertRaises(ValueError):
                compare_table(a, b, "edges")
            b.execute("insert into edges values(2,'callback_calls')")
            with self.assertRaises(ValueError):
                compare_table(a, b, "edges")
            a.execute("alter table edges add column src text")
            for table in ("edges", "symbols", "unknown"):
                with self.assertRaises(ValueError):
                    compare_table(a, b, table)


if __name__ == "__main__":
    unittest.main()
