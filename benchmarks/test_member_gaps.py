import unittest
from member_gaps import classify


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
