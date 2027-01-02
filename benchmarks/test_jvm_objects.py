"""Preserve both JVM layouts and keep unresolved instance calls visible."""
import csv
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE, digest
from jvm_objects import methods
from jvm_scope import ROOT, LANGUAGES, expected


def rows(name):
    return list(map(json.loads, Path(__file__).with_name(name).read_text().splitlines()))


class JvmObjects(unittest.TestCase):
    def test_javap_class_boundary(self):
        listing = ("  public int masked();\n    Code:\n      invokevirtual A.rate\n}\n"
                   "Compiled from \"Other.kt\"\npublic class Other {\n"
                   "  public int quote();\n    Code:\n      invokevirtual B.rate\n}")
        blocks = [b for b in methods(listing) if ".rate" in b]
        self.assertEqual(len(blocks), 2)
        self.assertNotIn("quote", blocks[0])

    def test_review(self):
        actual = rows("jvm-objects-v122.jsonl")
        self.assertEqual(len(actual), 18)
        baseline = rows("lua-calls-v121.jsonl")[0]["workers"]["bloodgraph"]
        for offset, (lang, ext) in zip((0, 9), LANGUAGES.items(), strict=True):
            meta = actual[offset]
            self.assertEqual((meta["archive"], meta["language"], meta["pins"]), (ARCHIVE, lang, PINS))
            self.assertEqual(meta["workers"]["baseline"], baseline)
            self.assertEqual(meta["workers"], actual[0]["workers"])
            self.assertEqual(meta["compilers"], digest(Path(__file__).with_name("jvm-compilers.sha256")))
            want = []
            for layout in ("duplicate", "distinct"):
                missing = [["Counter."+ext, caller, "Quarry."+ext, dest] for caller, dest in
                           (("mintFresh", "freshStone"), ("mintNamed", "commonStone"))]
                for label in ("baseline", "bloodgraph", *PINS):
                    lost = missing if label == "baseline" else []
                    want.append(dict(engine=label, variant=layout, matched=3-len(lost),
                                     missing=lost, extra=[]))
            self.assertCountEqual(actual[offset+1:offset+9], want)

    def test_compiler_controls(self):
        meta, *records = rows("jvm-scope-v122.jsonl")
        self.assertEqual(meta["sources"], {p.name: digest(p) for p in ROOT.glob("*/*")})
        self.assertEqual(meta["pins"], PINS)
        self.assertEqual(meta["workers"], rows("jvm-objects-v122.jsonl")[0]["workers"])
        self.assertCountEqual([(r["engine"], r["language"], r["layout"]) for r in records],
                              [(e, lang, layout) for e in ("baseline", "bloodgraph", *PINS)
                               for lang in LANGUAGES for layout in (lang, "mixed")])
        for r in records:
            ext = LANGUAGES[r["language"]]
            all_calls = sorted(expected(ext).elements())
            lost, extra = r["missing"], r["extra"]
            self.assertEqual(r["matched"]+len(lost), 6)
            self.assertTrue(all(tuple(k) in all_calls for k in lost))
            if r["engine"] in ("baseline", "bloodgraph"):
                self.assertEqual(extra, [])
                self.assertEqual(list(map(tuple, lost)), [k for k in all_calls
                                 if r["engine"] == "baseline" or k[-1] == 7])
            else:
                foreign = ext == "scala" and r["layout"] == "mixed"
                self.assertEqual(r["matched"], 3 if ext == "kt" else 1 if foreign else 2)
                self.assertEqual(len(extra), 4 if foreign else 3)
                self.assertEqual([x for x in extra if not x[2].endswith("."+ext)],
                                 [["Use.scala", "shadow", "Prices.kt", "rate", 7]] if foreign else [])

    def test_breadth(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                data = list(csv.DictReader(f))
            self.assertEqual(len(data), 80)
            return {(r["language"], r["variant"]): r for r in data}
        want = read(121)
        self.assertEqual(len(want), 80)
        for language in LANGUAGES:
            for variant in ("duplicate", "distinct"):
                row = want[language, variant]
                self.assertEqual((row["exact_calls"], row["noncall"]), ("1", "clear"))
                row.update(exact_calls="3", all_checks="1", unique="exact", duplicate_name="exact")
        self.assertEqual(read(122), want)

    def test_scoped_instances(self):
        old, *prior = rows("jvm-scope-v122.jsonl")
        meta, *actual = rows("jvm-scope-v123.jsonl")
        self.assertEqual(meta["pins"], old["pins"])
        self.assertEqual(meta["sources"], old["sources"])
        self.assertEqual(meta["workers"]["baseline"], old["workers"]["bloodgraph"])
        self.assertNotEqual(meta["workers"]["bloodgraph"], meta["workers"]["baseline"])
        want = []
        for row in prior:
            if row["engine"] in PINS:
                want.append(row)
            elif row["engine"] == "bloodgraph":
                want.append(dict(row, engine="baseline"))
                want.append(dict(row, matched=6, missing=[], extra=[]))
        self.assertCountEqual(actual, want)
