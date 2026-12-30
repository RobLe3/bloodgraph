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
        self.assertEqual(worker, version("sdk/node/README.md", r"\(format (\d+)\)"))


if __name__ == "__main__":
    unittest.main()
