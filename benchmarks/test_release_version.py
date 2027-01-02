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

    def test_preview_requires_one_consistent_prerelease(self):
        label = "0.1.0-alpha.2"
        actual = dict.fromkeys(versions(ROOT), label)
        check(label, actual, preview=True)
        for name in actual:
            with self.subTest(component=name), self.assertRaises(ValueError):
                check(label, {**actual, name: "0.1.0-alpha.1"}, preview=True)
        for bad in ("148", "v0.1.0-alpha.2", "0.1.0", "0.01.0-alpha.2",
                    "0.1.0-alpha.02", "0.1.0-alpha", "0.1.0-alpha.2+local"):
            with self.subTest(label=bad), self.assertRaises(ValueError):
                check(bad, dict.fromkeys(actual, bad), preview=True)
