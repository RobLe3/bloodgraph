"""Use inert executable markers; never run a test fixture."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from repro import TOOLS, compare, inspect_pair, verify_inputs  # noqa: E402


class BuildComparison(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in TOOLS:
            f = self.root / name
            f.write_bytes(b"synthetic")
            f.chmod(0o700)

    def report(self):
        return inspect_pair(self.root, {"checkout": self.root})

    def test_lifecycle_rejects_replaced_builds_and_duplicate_workers(self):
        clean = self.report()
        worker = self.root / TOOLS[1]
        worker.write_bytes(b"ordinary")
        ordinary = self.report()
        worker.write_bytes(b"previous")
        old = self.report()
        verify_inputs([clean, ordinary, old], clean)
        for pairs in (
            [ordinary, clean, old],
            [clean, ordinary, ordinary],
            [clean, clean, old],
            [clean, ordinary, clean],
        ):
            with self.assertRaises(ValueError):
                verify_inputs(pairs, clean)

    def test_equal_binaries_can_still_contain_local_paths(self):
        before = self.report()
        self.assertTrue(
            all(all(v.values()) for v in compare(before, self.report()).values())
        )
        worker = self.root / TOOLS[1]
        worker.write_bytes(b"synthetic\0" + bytes(self.root))
        after = self.report()
        self.assertNotIn(str(self.root), str(after))
        self.assertFalse(compare(before, after)[TOOLS[1]]["identical"])
        checks = compare(after, self.report())[TOOLS[1]]
        self.assertTrue(checks["identical"])
        self.assertFalse(checks["known_paths_absent"])

    def test_neither_a_missing_component_nor_a_link_is_a_build(self):
        before = self.report()
        with self.assertRaises(ValueError):
            compare(before, {})
        worker = self.root / TOOLS[1]
        worker.unlink()
        with self.assertRaises(ValueError):
            self.report()
        worker.symlink_to(TOOLS[0])
        with self.assertRaises(ValueError):
            self.report()


if __name__ == "__main__":
    unittest.main()
