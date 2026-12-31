import io
import json
import unittest

from stress import coverage, record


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

    def test_maximum_load_rejects_replaced_or_missing_second_child(self):
        before = {"cargo": {0, 1}, "index": {0, 1}}
        self.assertTrue(coverage(before, before, 2))
        for kind in before:
            for live in ({1}, {1, 2}):
                after = dict(before, **{kind: live})
                self.assertTrue(coverage(before, after))
                self.assertFalse(coverage(before, after, 2))

    def test_partial_run_preserves_reader_delays_and_distinct_loads(self):
        raw = io.StringIO()
        edit = dict(event="edit", client_ms=list(range(1, 9)), passed=False)
        before = {"cargo": {0, 1}, "index": {0}}
        after = {"cargo": {1}, "index": {1}}
        record(raw, edit, (before, after))
        result = json.loads(raw.getvalue())
        self.assertEqual(result["client_ms"], edit["client_ms"])
        self.assertEqual(result["loads"][0]["cargo"], [0, 1])
        self.assertNotEqual(*[part["index"] for part in result["loads"]])
        self.assertNotIn("accepted", result)
        self.assertNotIn("loads", edit)
        with self.assertRaises(ValueError):
            record(raw, dict(event="edit", client_ms=[float("nan")]))
