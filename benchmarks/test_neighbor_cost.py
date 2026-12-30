import unittest

from neighbor_cost import check_text


class NeighborCost(unittest.TestCase):
    def test_exact_and_annotated_modes(self):
        note = "Self-call: sample.ts:2:0  function read"
        caller = "other.ts:3:0  function run"
        self.assertFalse(check_text(caller, caller, identical=True))
        self.assertTrue(check_text(note, note, identical=True))
        self.assertTrue(check_text("No matches.", note))
        self.assertTrue(check_text(caller, note + "\n" + caller))
        for before, after in [
            (note, "No matches."),
            (caller, note),
            (caller, note + "\n" + caller + "\n[1 matches omitted]"),
            (caller, ""),
        ]:
            with self.assertRaises(ValueError):
                check_text(before, after)
        with self.assertRaises(ValueError):
            check_text(caller, note + "\n" + caller, identical=True)


if __name__ == "__main__":
    unittest.main()
