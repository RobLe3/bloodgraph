"""Promotion must not mistake a schema number or mixed prerelease for stable."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from release_version import ROOT, check, versions


class ReleaseVersion(unittest.TestCase):
    def test_require_every_component(self):
        actual = versions(ROOT)
        self.assertEqual(len(actual), 5)
        for stable in ("0.1.1", "1.0.0"):
            consistent = dict.fromkeys(actual, stable)
            check(stable, consistent)
            for name in actual:
                with self.subTest(component=name), self.assertRaises(ValueError):
                    check(stable, {**consistent, name: stable + "-alpha.1"})

    def test_reject_nonstable_labels(self):
        for label in ("147", "v1.0.0", "1.0.0-rc.1", "1.00.0", "1.0"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                check(label, dict.fromkeys(versions(ROOT), label))
