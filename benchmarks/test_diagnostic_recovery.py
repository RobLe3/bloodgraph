"""Small controls for the syntax-recovery experiment, no project execution."""

import csv
from pathlib import Path
import unittest
from diagnostic_recovery import (
    FIXES,
    PROBES,
    PYTHON_REPAIRS,
    change,
    check_rename,
    collect,
)


class DiagnosticRecovery(unittest.TestCase):
    def test_all_recorded_warning_paths_have_controls(self):
        with Path(__file__).with_name("diagnostics-v137.csv").open() as stream:
            expected = {
                Path(row["path"]).name
                for row in csv.DictReader(stream)
                if "1" in (row["bg_warning"], row["ref_warning"])
            }
        self.assertEqual(len(expected), 26)
        self.assertEqual(expected, FIXES.keys() | PYTHON_REPAIRS.keys() | PROBES.keys())
        for name in expected:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    change(name, "unrelated input")

    def test_sibling_rename_requires_old_name_to_disappear(self):
        path = "kernel/preparse-composition.swift"

        def declaration(name, line):
            return (name, "method", name, name, path, line, line, 0)

        old = declaration("post", 35)
        new = declaration("submit", 35)
        sibling = declaration("validate", 36)
        initial = [old, sibling]
        check_rename(path, initial, [new, sibling])
        for result in (
            initial,
            [new],
            [new, old, sibling],
            [new, sibling, sibling],
            [declaration("submit", 37), sibling],
        ):
            with self.assertRaises(ValueError):
                check_rename(path, initial, result)

    def test_require_exact_one_occurrence(self):
        for name, changes in FIXES.items():
            body = "\n".join(old for old, _ in changes)
            with self.subTest(name=name):
                self.assertEqual(
                    change(name, body), "\n".join(new for _, new in changes)
                )
                with self.assertRaises(ValueError):
                    change(name, "")
                with self.assertRaises(ValueError):
                    change(name, body + body)

    def test_route_coverage_not_just_number_of_files(self):
        files = {"first.rs", "second.rb"}
        result = {
            (("Rust", ".rs"), "files"): {"first.rs"},
            (("Ruby", ".rb"), "files"): {"second.rb"},
            (("Ruby", ".rb"), "diagnostics"): {"second.rb"},
        }
        self.assertEqual(collect(result, files, "files"), files)
        self.assertEqual(collect(result, files, "diagnostics"), {"second.rb"})
        with self.assertRaises(ValueError):
            collect(result, {"first.rs", "third.rb"}, "files")


if __name__ == "__main__":
    unittest.main()
