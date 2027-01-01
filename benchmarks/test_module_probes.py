"""The module gate requires the exact target once, in the right file."""

import unittest
from module_probes import score, literal_fixtures


class ModuleProbes(unittest.TestCase):
    def test_decoy_duplicate_and_missing_fail(self):
        files = ("entry.c", "provider.c", "variant.c")
        hit = (("entry.c", "choose_named"), ("provider.c", "named_sum"))
        decoy = (hit[0], ("variant.c", "named_sum"))
        for rows, expected in (([], False), ([hit], True), ([decoy], False),
                               ([hit, hit], False), ([hit, decoy], False)):
            self.assertEqual(list(score(files, rows))[-1]["exact"], expected)

    def test_reject_modified_packet(self):
        with self.assertRaisesRegex(ValueError, "unexpected reviewer script"):
            list(literal_fixtures(b"not the reviewer handoff"))
