import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from library_probes import ANCHORS, EXTENSIONS, PINS, anchor
from semantic import source


class Library(unittest.TestCase):
    def test_manifest(self):
        names = set()
        counts = Counter()
        for filename, items in ANCHORS.items():
            f = Path(filename)
            self.assertIn(f.parts[0], {Path(p).name for p in PINS})
            self.assertNotIn("..", f.parts)
            for item in items.split():
                line, name = item.split(":")
                self.assertGreater(int(line), 0)
                self.assertNotIn(name, names)
                names.add(name)
                counts[f.suffix[1:]] += 1
        self.assertEqual(counts, dict.fromkeys(EXTENSIONS, 10))

    def test_anchors_and_unicode(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            text = "// 🌎\n@inline(always)\npub fn run() -> u8 { 0 }\n"
            f = "x.blood"
            (root / f).write_text(text)
            item = anchor(text, f, 3, "run")
            self.assertEqual(item["line"], 2)
            self.assertEqual(
                source(item, root), "@inline(always)\npub fn run() -> u8 { 0 }"
            )
            for line, name in [(3, "ru"), (1, "run"), (4, "run")]:
                with self.assertRaises(ValueError):
                    anchor(text, f, line, name)
