"""Delphi package headers are declarations, not calls to constituent units."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_contracts import canonical, cli


class Packages(unittest.TestCase):
    def test_explicit_header_sync_and_damage(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            package = work / "Bundle.dpk"
            package.write_text("package Bundle;\ncontains ExampleUnit;\nend.\n")
            self.assertEqual(cli(work, "index")["incomplete"], 0)
            self.assertEqual(
                [
                    (n["kind"], n["name"], n["first"])
                    for n in cli(work, "node", "Bundle")
                ],
                [("module", "Bundle", 1)],
            )
            self.assertFalse(cli(work, "callees", "Bundle"))
            package.write_text(
                "\n  PACKAGE Tools;\n requires RTL, DB;\n contains UI.Panel, Forms;\n END.\n"
            )
            self.assertEqual(cli(work, "sync")["incomplete"], 0)
            self.assertFalse(cli(work, "node", "Bundle"))
            self.assertEqual(
                [
                    (n["kind"], n["name"], n["first"])
                    for n in cli(work, "node", "Tools")
                ],
                [("module", "Tools", 2)],
            )
            hit = cli(work, "node", "Tools")[0]
            self.assertEqual(hit["column"], 2)
            self.assertEqual(hit["body"], package.read_text().strip())
            result = canonical(work)
            cli(work, "index")
            self.assertEqual(canonical(work), result)
            package.write_text("package Tools; contains A, ; end.")
            self.assertEqual(cli(work, "sync")["incomplete"], 1)
            self.assertFalse(cli(work, "node", "Tools"))
            package.write_text("package Tools; end.")
            self.assertEqual(cli(work, "sync")["incomplete"], 0)
            self.assertEqual(len(cli(work, "node", "Tools")), 1)


if __name__ == "__main__":
    unittest.main()
