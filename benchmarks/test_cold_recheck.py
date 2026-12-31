import unittest
from pathlib import Path
from unittest.mock import patch

from cold_recheck import replay


class FrozenRecheck(unittest.TestCase):
    before = ("app", "1" * 40, 5, "old")
    after = ("app", "2" * 40, 7, "new")

    @staticmethod
    def measure(command, *args):
        return dict(
            calls=5 if command == ["old"] else 7,
            incomplete=0,
            unexpected=0,
            missing=0,
            definition_misses=0,
            cpu_ms=2,
            wall_ms=2,
            sampled_rss=2,
            index_bytes=2,
        )

    @patch("cold_recheck.check_inputs", return_value={"app": {}})
    def test_reverse_every_pair_and_keep_different_call_counts(self, _):
        with patch("cold_recheck.measure", self.measure):
            cells = list(replay(self.before, self.after, Path(".")))
        self.assertEqual(len(cells), 20)
        self.assertEqual([r[4] for r in cells], [5, 7, 7, 5] * 5)
        self.assertEqual([r[2] for r in cells], [0, 1] * 10)

    @patch("cold_recheck.check_inputs", return_value={"app": {}})
    def test_reject_different_inputs_or_changed_coverage(self, _):
        for other in (self.before, ("other", *self.after[1:])):
            with self.assertRaises(ValueError):
                list(replay(self.before, other, Path(".")))
        for key in (
            "incomplete",
            "missing",
            "definition_misses",
            "unexpected",
            "calls",
        ):
            record = self.measure(["old"])
            record[key] += 1
            with (
                self.subTest(key=key),
                patch("cold_recheck.measure", return_value=record),
                self.assertRaises(ValueError),
            ):
                list(replay(self.before, self.after, Path(".")))
