"""Non-sensitive controls for the compiler-derived development scorer."""

import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from freeze import select
from semantic import assess, located_source, relations, source, request_for


class Semantic(unittest.TestCase):
    def test_matched_requests_and_separate_direct_diagnostic(self):
        for task in ("query", "node", "callers", "callees"):
            case = dict(task=task, name="item")
            tool, args = request_for(case, "root", True, "compat")
            self.assertEqual((tool, args), request_for(case, "root", False, "compat"))
            self.assertNotIn("directOnly", args)
            if task == "node":
                self.assertTrue(args["includeCode"])
            else:
                self.assertEqual(args["limit"], 10 if task == "query" else 20)
            with self.assertRaises(ValueError):
                request_for(case, "root", False, "direct")
            self.assertNotIn("directOnly", request_for(case, "root", True, "native")[1])
            self.assertEqual(
                "directOnly" in request_for(case, "root", True, "direct")[1],
                task in ("callers", "callees"),
            )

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

    def test_callback_annotation_preserves_inclusive_scoring(self):
        scope = {"read": "a.ts", "load": "b.ts"}
        case = dict(task="callers", file="lib.ts", name="work", targets=["read"])
        text = "a.ts:2:0  function read\nb.ts:4:1  method[callback] Cache::load"
        reply = {"content": [{"type": "text", "text": text}]}
        result = assess(case, reply, None, True, scope)
        self.assertFalse(result["exact"])
        self.assertEqual(result["extra"], ["load"])
        self.assertTrue(result["direct_exact"])
        self.assertEqual(result["callback_only"], ["load"])
        case["targets"].append("load")
        result = assess(case, reply, None, True, scope)
        self.assertTrue(result["exact"])
        self.assertFalse(result["direct_exact"])
        self.assertEqual(result["direct_missed"], ["load"])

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

    def test_numbered_source_matches_only_at_location(self):
        case = dict(file="lib.ts", line=10, col=2)
        needle = "fn() {\n    return 'λ'\n  }"
        listing = "**Location:** lib.ts:10\n\n\x60\x60\x60typescript\n10\t  fn() {\n11\t    return 'λ'\n12\t  }\n\x60\x60\x60"
        self.assertTrue(located_source(case, listing, needle, False))
        for corrupted in (
            listing.replace("11", "13"),
            listing.replace("lib.ts", "bad.ts"),
            listing.replace("    return", "   return"),
            listing.replace("λ", "x"),
        ):
            self.assertFalse(located_source(case, corrupted, needle, False))
        self.assertTrue(
            located_source(
                case, "lib.ts:10:2  method Book::fn\n" + needle, needle, True
            )
        )
        self.assertFalse(
            located_source(
                case, "lib.ts:11:2  method Book::fn\n" + needle, needle, True
            )
        )
