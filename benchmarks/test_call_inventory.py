from collections import Counter
import io
import json
import sqlite3
import unittest

from call_inventory import checked_scope, compare, inventory


class EndpointAudit(unittest.TestCase):
    def test_extra_metadata_never_excuses_missing_sources(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(
            "CREATE TABLE files(path); INSERT INTO files VALUES('a.ts'),('workspace.yaml');"
        )
        self.assertEqual(
            checked_scope(db, ["a.ts"], ["workspace.yaml"]), ["workspace.yaml"]
        )
        for sources, extra in [(["a.ts"], []), (["a.ts", "b.ts"], ["workspace.yaml"])]:
            with self.assertRaises(ValueError):
                checked_scope(db, sources, extra)

    def test_duplicates_and_callbacks_survive_normalization(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE files(path);
            INSERT INTO files VALUES('a.ts'),('vendor/a.js');
            CREATE TABLE symbols(id,path,name,start,col,kind);
            INSERT INTO symbols VALUES('a','a.ts','f',1,0,'function'),
                ('b','vendor/a.js','g',4,0,'function');
            CREATE TABLE edges(src,dst,line,kind);
            INSERT INTO edges VALUES('a','b',3,'calls'),('a','b',3,'callback_calls'),
                ('a','b',5,'calls'),('b','a',6,'references');
        """)
        left, raw = inventory(db, True, ["a.ts", "vendor/a.js"])
        self.assertEqual(len(raw), 3)
        self.assertIn("callback_calls", {r[3] for r in raw})
        right = Counter({s: 1 for s in left if s[2] == 3})
        ledger = io.StringIO()
        a, b, c = compare("example", "release", left, right, ledger)
        self.assertEqual((a["candidate"], b["candidate"], c["candidate"]), (3, 2, 1))
        self.assertEqual(
            (a["only_candidate"], b["only_candidate"], c["only_candidate"]), (2, 1, 0)
        )
        self.assertEqual(
            {json.loads(s)["target"] for s in ledger.getvalue().splitlines()},
            {"vendor"},
        )
        with self.assertRaises(ValueError):
            inventory(db, True, ["a.ts"])
