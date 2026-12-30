"""Non-sensitive controls for the compiler-derived development scorer."""

import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from freeze import select
from semantic import assess, relations, source


class Semantic(unittest.TestCase):
    def test_scopes_are_disjoint_and_targets_stay_local(self):
        names = [f"x{i}" for i in range(12)]
        rows = [
            dict(name=k, file=f"{k}.ts", bytes=50, callers=names, callees=names)
            for k in names
        ]
        a, b = select(rows, "test", (2, 1))
        self.assertEqual(len(a["cases"]), 8)
        self.assertEqual(len(b["cases"]), 4)
        self.assertFalse(set(a["scope"].values()) & set(b["scope"].values()))
        for part in a, b:
            for case in part["cases"]:
                self.assertTrue(set(case.get("targets", [])) <= set(part["scope"]))
        with self.assertRaises(ValueError):
            select(rows, "test", (8, 8))

    def test_scope_and_non_call_labels(self):
        scope = {"read": "a.ts", "write": "b.ts"}
        self.assertEqual(
            relations(
                "a.ts:8:2  method Book::read\nc.ts:3:0  function write", True, scope
            ),
            {"read"},
        )
        self.assertEqual(
            relations(
                "- read (method) - a.ts:8, 10\n- write (function) - b.ts:3 — via callback registration",
                False,
                scope,
            ),
            {"read"},
        )

    def test_surrogate_and_crlf(self):
        raw = "export function example() {\r\n  return 3\r\n}"
        case = dict(
            offset=2,
            length=len(raw),
            hash=sha256(raw.encode()).hexdigest(),
            file="f.ts",
        )
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "f.ts").write_bytes(("😀" + raw).encode())
            self.assertEqual(source(case, root), raw)
            (root / "f.ts").write_bytes(("😀" + raw.replace("3", "4")).encode())
            with self.assertRaises(ValueError):
                source(case, root)

    def test_error_cannot_pass_even_with_matching_text(self):
        case = dict(task="callers", name="work", file="a.ts", targets=["run"])
        reply = dict(
            isError=True, content=[dict(type="text", text="a.ts:1:0  function run")]
        )
        self.assertFalse(assess(case, reply, None, True, {"run": "a.ts"})["exact"])
