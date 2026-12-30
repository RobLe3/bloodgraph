"""Catch a stale SDK or installation guide before building the native pair."""

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class IndexFormat(unittest.TestCase):
    def test_worker_and_optional_sdk_agree(self):
        def version(file, pattern):
            matches = re.findall(pattern, (ROOT / file).read_text(), re.M)
            self.assertEqual(len(matches), 1, file)
            return int(matches[0])

        worker = version("native/src/main.rs", r"^const INDEX_VERSION: i32 = (\d+);$")
        self.assertGreater(worker, 0)
        self.assertEqual(
            worker, version("sdk/node/index.js", r"^const format = (\d+);$")
        )
        for guide in ("README.md", "sdk/node/README.md"):
            self.assertEqual(worker, version(guide, r"\(format (\d+)\)"), guide)

    def test_reader_guides_link_to_existing_files(self):
        for guide in ("README.md", "GOAL.md", "ROADMAP.md", "sdk/node/README.md",
                      "docs/SUPPORT.md", "docs/SNAPSHOTS.md", "docs/PARITY.md"):
            path = ROOT / guide
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                target = link.partition("#")[0]
                if target and "://" not in target:
                    with self.subTest(guide=guide, link=link):
                        self.assertTrue((path.parent / target).exists())


if __name__ == "__main__":
    unittest.main()
