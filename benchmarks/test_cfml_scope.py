from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cfml_scope import ROOT, cases, indexed, observations


class PrefixedTags(unittest.TestCase):
    def test_tag_expressions_do_not_steal_enclosing_or_following_method(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            source = base / "source"
            source.mkdir()
            samples = list(cases(source))
            with indexed(
                "bloodgraph", [ROOT / "dist/bloodgraph"], source, base / "native"
            ) as (db, native):
                for _, _, path, methods, calls in samples:
                    with self.subTest(path=path):
                        self.assertEqual(
                            observations(db, native, path), (methods, calls)
                        )
