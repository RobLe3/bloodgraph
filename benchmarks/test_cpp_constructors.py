"""Check compiler-backed identities, not counts alone."""

import json
from hashlib import sha256
from pathlib import Path
import unittest

from cpp_constructors import FIXTURES, expected

ROOT = Path(__file__).parent


class Constructors(unittest.TestCase):
    def test_scoped_calls_preserve_duplicates_and_do_not_target_prototypes(self):
        positive, negative = (
            json.loads(line)
            for line in (ROOT / "cpp-local-v147.jsonl").read_text().splitlines()
        )
        for result in (positive, negative):
            source = (FIXTURES / (result["fixture"] + ".cpp")).read_bytes()
            self.assertEqual(sha256(source).hexdigest(), result["source_sha256"])
            self.assertEqual(result["actual"], result["expected"])
        self.assertEqual(negative["actual"], [])
        self.assertEqual(
            positive["actual"],
            sorted(
                [
                    ["other::collect", 35, "other::Scale::Scale", 32],
                    ["store::collect", 21, "store::Cell::Cell", 14],
                    *[
                        ["store::collect", site, "store::Scale::Scale", target]
                        for site, target in (
                            (18, 9),
                            (18, 10),
                            (18, 7),
                            (18, 6),
                            (19, 9),
                            (19, 9),
                            (20, 10),
                            (22, 10),
                            (23, 9),
                        )
                    ],
                ]
            ),
        )

    def test_reviewer_expectations(self):
        records = [
            json.loads(line)
            for line in (ROOT / "cpp-review-v147.jsonl").read_text().splitlines()
        ]
        self.assertEqual(
            [(r["fixture"], len(r["sites"])) for r in records],
            [("one", 3), ("two", 6), ("mixed", 10), ("local", 11)],
        )
        for record in records:
            self.assertEqual(sorted(record["sites"]), sorted(record["destinations"]))

    def test_reject_ambiguous_compiler_body(self):
        node = dict(
            kind="CXXConstructorDecl",
            name="A",
            type={"qualType": "void ()"},
            loc={"offset": 0},
            inner=[{"kind": "CompoundStmt"}],
        )
        with self.assertRaisesRegex(ValueError, "duplicate body"):
            expected(b"struct A {};", {"inner": [node, node]})
