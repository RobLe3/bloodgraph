from contextlib import closing
import sqlite3
import unittest

from format59 import provenance


class FormatTransition(unittest.TestCase):
    def test_require_exact_row_multiplicity_and_only_lexical_changes(self):
        with (
            closing(sqlite3.connect(":memory:")) as a,
            closing(sqlite3.connect(":memory:")) as b,
        ):
            for db, v in ((a, 58), (b, 59)):
                db.executescript(f"""
                PRAGMA user_version={v};
                CREATE TABLE edges(path,src,dst,kind,line,derived);
                INSERT INTO edges VALUES('a','s','t','calls',1,1),('a','s','t','calls',1,1);
                """)
            b.executescript(
                "CREATE TABLE project_identity(slot,owner);INSERT INTO project_identity VALUES(1,zeroblob(64));UPDATE edges SET derived=4"
            )
            self.assertEqual(provenance(a, b), 2)
            for change in [
                "DELETE FROM edges WHERE rowid=1",
                "UPDATE edges SET dst='other'",
                "UPDATE edges SET derived=3",
                "UPDATE edges SET kind='implements'",
                "DELETE FROM project_identity",
            ]:
                with self.subTest(change=change):
                    b.execute(change)
                    with self.assertRaises(ValueError):
                        provenance(a, b)
                    b.rollback()
