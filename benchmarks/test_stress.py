import unittest

from stress import coverage


class Overlap(unittest.TestCase):
    def test_require_the_same_live_build_and_index_throughout_each_edit(self):
        before = {"cargo": {11, 12}, "index": {21}}
        self.assertTrue(coverage(before, {"cargo": {12}, "index": {21, 22}}))
        for after in (
            {"cargo": set(), "index": {21}},
            {"cargo": {13}, "index": {21}},
            {"cargo": {11}, "index": {22}},
        ):
            self.assertFalse(coverage(before, after))
