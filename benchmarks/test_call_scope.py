from contextlib import closing
import sqlite3
import unittest

from call_scope import compare, facts, owned_scores


class CallAudit(unittest.TestCase):
    def test_complete_pairs_keep_abstentions_wrong_owners_and_extras(self):
        def pair(line, caller="a", dest="b"):
            return ("one.ts", line, caller, 1, "two.ts", dest, 4)

        expected = {pair(i) for i in range(2, 6)}
        actual = {
            pair(2),
            pair(3),
            pair(3, dest="extra"),
            pair(4, caller="wrong"),
            pair(9),
        }
        (row,) = owned_scores("project", "engine", expected, actual)
        self.assertEqual((row["sites"], row["exact"], row["no_edge"]), (4, 1, 1))
        self.assertEqual(
            (row["true_positive"], row["false_positive"], row["false_negative"]),
            (2, 2, 2),
        )
        with self.assertRaises(ValueError):
            list(owned_scores("p", "e", expected | {pair(2, "ambiguous")}, actual))
        with self.assertRaises(ValueError):
            list(owned_scores("p", "e", set(), actual))

    def test_duplicates_distinct_owners_and_shared_sites(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE files(path);
                CREATE TABLE symbols(id,path,name,start,col,kind);
                CREATE TABLE edges(src,dst,line,kind);
                INSERT INTO files VALUES('a.ts'),('b.ts');
                INSERT INTO symbols VALUES('a','a.ts','f',1,0,'function'),
                ('b','b.ts','g',4,0,'function'),('c','a.ts','h',3,0,'function');
                INSERT INTO edges VALUES('a','b',2,'calls'),('a','b',2,'calls'),
                ('c','b',3,'callback_calls'),('c','a',5,'contains');
            """)
            paths = ["a.ts", "b.ts"]
            expected = {("a.ts", 2, "b.ts", "g", 4), ("a.ts", 3, "b.ts", "g", 4)}
            left = facts(db, True, paths)
            self.assertEqual(
                facts(db, True, paths, owners=True)[2],
                {
                    ("a.ts", 2, "f", 1, "b.ts", "g", 4),
                    ("a.ts", 3, "h", 3, "b.ts", "g", 4),
                },
            )
            db.execute("DELETE FROM edges WHERE src='c'")
            db.execute("UPDATE edges SET src='c'")
            right = facts(db, True, paths)
            scoped = compare("test", "other", left, right, expected, "namespaces")
            self.assertEqual(scoped["namespace_sites"], 2)
            self.assertNotIn("import_sites", scoped)
            row = compare("test", "other", left, right, expected)
            self.assertEqual(
                (row["native_rows"], row["native_pairs"], row["shared"]), (3, 2, 1)
            )
            self.assertEqual(
                (row["native_hits"], row["reference_hits"], row["only_native_hits"]),
                (2, 1, 1),
            )
            with self.assertRaises(ValueError):
                facts(db, True, paths[:1])
            db.execute("UPDATE symbols SET start=7 WHERE id='b'")
            with self.assertRaises(ValueError):
                compare("test", "other", left, facts(db, True, paths), expected)
            db.execute("DELETE FROM symbols WHERE id='b'")
            with self.assertRaises(ValueError):
                facts(db, True, paths)
