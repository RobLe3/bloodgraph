"""Catch a stale SDK or installation guide before building the native pair."""

from functools import lru_cache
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

    def test_reader_guides_link_to_existing_files_and_sections(self):
        # The repository uses relative inline links and plain ATX headings.
        # This is intentionally not a general Markdown renderer.
        @lru_cache(maxsize=None)
        def headings(dest):
            return {
                re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
                for title in re.findall(r"^#{1,6} (.*)$", dest.read_text(), re.M)
            }

        guides = [
            ROOT / f
            for f in (
                "README.md",
                "GOAL.md",
                "ROADMAP.md",
                "PROGRESS.md",
                "sdk/node/README.md",
            )
        ]
        for folder in ("docs", "docs/adr", "benchmarks"):
            guides.extend((ROOT / folder).glob("*.md"))
        for guide in guides:
            for link in re.findall(r"\]\(([^)]+)\)", guide.read_text()):
                if "://" in link or link.startswith("mailto:"):
                    continue
                target, _, section = link.partition("#")
                with self.subTest(guide=guide, link=link):
                    dest = (guide.parent / target).resolve() if target else guide
                    self.assertTrue(dest.is_relative_to(ROOT))
                    self.assertTrue(dest.exists())
                    if section and dest.suffix == ".md":
                        self.assertIn(section, headings(dest))


if __name__ == "__main__":
    unittest.main()
