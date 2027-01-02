"""Preserve compiler-backed caller, site and destination identities separately."""
import json
from pathlib import Path
import unittest

from competitive import PINS
from edit_guards import digest


class QualifiedCalls(unittest.TestCase):
    def test_isolated_cpp_and_objcpp(self):
        path = Path(__file__).with_name("cpp-calls-v142.jsonl")
        rows = list(map(json.loads, path.read_text().splitlines()))
        self.assertEqual(len(rows), 10)
        for start, suffix in ((0, "cpp"), (5, "mm")):
            name = "calc." + suffix
            expected = [["first", 10, name, "twice", 3],
                        ["second", 11, name, "twice", 3],
                        ["through", 12, name, "amount", 7]]
            meta = rows[start]
            self.assertEqual(meta["pins"], PINS)
            self.assertEqual(meta["source"], digest(path.parent / "fixtures/qualified141" / name))
            engines = {r["engine"]: r["calls"] for r in rows[start + 1:start + 5]}
            self.assertEqual(engines["baseline"], [])
            for pin in PINS:
                self.assertEqual(engines[pin], expected)
            if suffix == "mm":
                expected.insert(0, ["cost", 21, name, "amount", 7])
            self.assertEqual(meta["expected_calls"], expected)
            self.assertEqual(engines["bloodgraph"], expected)
