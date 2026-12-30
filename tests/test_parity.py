"""Drift detection must not confuse unchanged documentation with unchanged code."""

import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "parity", Path(__file__).resolve().parents[1] / "scripts/parity.py"
)
parity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parity)


class Drift(unittest.TestCase):
    def test_cli_surface_is_not_a_pass(self):
        got = parity.cli_gap(
            ["index", "query", "ui"], "bloodgraph index|query TERM\nbloodgraph extra\n"
        )
        self.assertEqual(got["not_advertised"], ["ui"])
        self.assertEqual(got["candidate_only"], ["extra"])
        with self.assertRaises(ValueError):
            parity.cli_gap(["ui"], "")

    def test_inventory(self):
        self.assertEqual(parity.changes({"a": ["x"]}, {"a": ["x"]}), {})
        self.assertEqual(
            parity.changes({"cli": ["x"]}, {"cli": ["y"]}),
            {"cli": {"added": ["y"], "removed": ["x"]}},
        )
        with self.assertRaises(ValueError):
            parity.section("## SDK", "CLI Reference")

    def test_source_only_change(self):
        with patch.object(
            parity,
            "api",
            side_effect=[
                {"default_branch": "main"},
                {"sha": "a" * 40},
                {"tag_name": "v1.6.7"},
                {"sha": parity.RELEASE},
                {
                    "status": "ahead",
                    "ahead_by": 1,
                    "behind_by": 0,
                    "files": [{"filename": "src/index.ts"}],
                },
            ],
        ):
            result = parity.upstream()
            self.assertNotEqual(result["head"], parity.BASE)
            self.assertFalse(result["readme_changed"])
            self.assertEqual(result["files"], ["src/index.ts"])


if __name__ == "__main__":
    unittest.main()
