"""Guard against a same-score substitution a total-only comparison misses."""
import unittest
from unittest.mock import patch

from quickcheck import compare


class QuickcheckPreservation(unittest.TestCase):
    def compare_rows(self, previous, current, old="a", new="a"):
        before = {"language": [dict(variant="duplicate", language="test", missing_definitions=old)]}
        after = {"language": [dict(variant="duplicate", language="test", missing_definitions=new)]}
        with patch("quickcheck.audit", side_effect=[previous, current]):
            return compare(before, after)

    def test_equal_counts_cannot_replace_answers_or_symbols(self):
        a = ({"a": 1, "b": 2}, {"a"}, {})
        b = ({"a": 1, "b": 2}, {"b"}, {})
        with self.assertRaisesRegex(ValueError, "lost answers"):
            self.compare_rows(a, b)
        with self.assertRaisesRegex(ValueError, "lost definition"):
            self.compare_rows(a, a, "a", "b")
        with self.assertRaisesRegex(ValueError, "expectations changed"):
            self.compare_rows(a, ({"a": 1, "b": 3}, {"a"}, {}))
        self.assertEqual(self.compare_rows(a, (a[0], {"a", "b"}, {}), "a", "")["recovered"], ["b"])
