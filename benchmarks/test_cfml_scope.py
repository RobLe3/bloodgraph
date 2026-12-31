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


class NestedQueries(unittest.TestCase):
    def test_quoted_sql_operands_keep_both_methods_and_exact_calls(self):
        from cfml_queries import samples

        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            source = base / "source"
            source.mkdir()
            fixtures = list(samples(source))
            self.assertEqual(len(fixtures), 20)
            with indexed(
                "bloodgraph", [ROOT / "dist/bloodgraph"], source, base / "native"
            ) as (db, native):
                for _, _, _, path, methods, calls in fixtures:
                    with self.subTest(path=path):
                        self.assertEqual(
                            observations(db, native, path), (methods, calls)
                        )
