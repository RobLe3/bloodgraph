import unittest
from member_gaps import classify, by_declaration


class GapCategories(unittest.TestCase):
    def test_exact_mixed_displaced_and_missing(self):
        def pair(line, caller=1, dest="send"):
            return ("a.ts", line, "run", caller, "b.ts", dest, 2)

        key = {pair(i) for i in range(3, 10)}
        actual = {pair(3), pair(4), pair(4, 2), pair(5, 2), pair(6, 1, "other")}
        refs = {("a.ts", 7): {"this.send"}, ("a.ts", 8): {"<local job>.send"}}
        anchors = {("a.ts", "run", 1), ("b.ts", "send", 2)}
        self.assertCountEqual(
            [x[1] for x in classify(key, actual, refs, anchors)],
            [
                "additional_pair",
                "same_names_and_files_different_lines",
                "other_endpoint",
                "this_member",
                "local_binding",
                "no_call_reference",
            ],
        )
        self.assertEqual(
            list(classify({pair(7)}, set(), refs, set())),
            [("a.ts", "absent_declaration_anchor")],
        )

    def test_labels_must_not_change_endpoint_keys(self):
        row = ("a.ts", 3, "top", 1, "b.ts", "send", 5)
        extra = (*row[:-1], 6)
        with self.assertRaises(ValueError):
            by_declaration({row}, set(), {extra: "wrong"})
        labels = {row: "method"}
        self.assertEqual(by_declaration({row}, {row}, labels), {})
        for actual in [set(), {row, extra}, {extra}]:
            self.assertEqual(
                by_declaration({row}, actual, labels), {(".ts", "method"): 1}
            )
