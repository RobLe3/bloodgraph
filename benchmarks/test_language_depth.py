"""Non-vacuity and scoring checks, including negative controls."""

import sqlite3
import unittest
from language_depth import routes, group
from language_links import examples, evaluate


class Coverage(unittest.TestCase):
    def test_routes(self):
        doc = """## Supported Languages
| Language | Extension | Status |
|----------|-----------|--------|
| Erlang | `.app.src`, `.app` | Full |
| R | `.R` `.r` | Full |
## Other
| Not a language | `.txt` | Full |
"""
        table = routes(doc)
        self.assertEqual(group("x.app.src", table), ("Erlang", ".app.src"))
        self.assertEqual(group("x.R", table), ("R", ".R"))
        self.assertIsNone(group("x.txt", table))
        with self.assertRaises(ValueError):
            routes(doc.replace("`.R` `.r`", "not stated"))

    def test_positive_decoy_and_missing_endpoint(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE symbols(id,path,name,kind);
        CREATE TABLE edges(src,dst,kind);
        INSERT INTO symbols VALUES(1,'probe.py','entrypy','function'),
          (2,'probe.py','leafpy','function'),(3,'probe.py','unusedpy','function');
        """)
        probe = next(x for x in examples() if x[0] == "py")

        def result():
            return evaluate(db, True, probe)["exact"]

        self.assertFalse(result())
        db.execute("INSERT INTO edges VALUES(1,2,'calls')")
        self.assertTrue(result())
        db.execute("INSERT INTO edges VALUES(1,3,'calls')")
        self.assertFalse(result())
        db.execute("DELETE FROM edges")
        db.execute("DELETE FROM symbols")
        self.assertFalse(result())


if __name__ == "__main__":
    unittest.main()
