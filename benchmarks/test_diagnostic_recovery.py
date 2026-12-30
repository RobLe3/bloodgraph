"""Small controls for the syntax-recovery experiment, no project execution."""

import unittest
from diagnostic_recovery import FIXES, change, collect


class DiagnosticRecovery(unittest.TestCase):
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
