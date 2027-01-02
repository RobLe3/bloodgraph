"""Protect exact cross-file identities and both breadth layouts."""
import csv
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import ARCHIVE


class LuaReview(unittest.TestCase):
    def test_returned_table_destinations(self):
        path = Path(__file__).with_name("lua-calls-v121.jsonl")
        rows = list(map(json.loads, path.read_text().splitlines()))
        self.assertEqual(len(rows), 18)
        previous = path.with_name("python-rebindings-v120.jsonl")
        worker = json.loads(previous.read_text().splitlines()[0])["workers"]["bloodgraph"]
        for offset, lang, missing in [
            (0, "lua", [["entry.lua", "ask_shared", "tariff.lua", "zone_rate"],
                        ["entry.lua", "ask_unique", "tariff.lua", "extra_rate"]]),
            (9, "luau", [["panel.luau", "showFee", "rates.luau", "readFee"],
                         ["panel.luau", "showRate", "rates.luau", "readRate"]]),
        ]:
            meta = rows[offset]
            self.assertEqual((meta["archive"], meta["pins"], meta["language"]), (ARCHIVE, PINS, lang))
            self.assertEqual(meta["workers"]["baseline"], worker)
            self.assertEqual(meta["workers"], rows[0]["workers"])
            self.assertRegex(meta["compiler"], r"^[0-9a-f]{64}$")
            expected = []
            for variant in ("duplicate", "distinct"):
                for engine in ("baseline", "bloodgraph", *PINS):
                    lost = [] if engine == "bloodgraph" else missing
                    expected.append(dict(engine=engine, variant=variant, matched=3-len(lost),
                                         missing=lost, extra=[]))
            self.assertCountEqual(rows[offset+1:offset+9], expected)

    def test_only_lua_and_luau_changed(self):
        def read(version):
            with Path(__file__).with_name(f"breadth-v{version}.csv").open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 80)
            return {(r["language"], r["variant"]): r for r in rows}

        expected = read(119)  # Byte-identical to the 120 replay.
        self.assertEqual(len(expected), 80)
        for language in ("Lua", "Luau"):
            for variant in ("duplicate", "distinct"):
                row = expected[language, variant]
                self.assertEqual((row["exact_calls"], row["noncall"]), ("1", "clear"))
                row.update(exact_calls="3", all_checks="1", unique="exact", duplicate_name="exact")
        self.assertEqual(read(121), expected)
