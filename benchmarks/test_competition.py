import unittest
from competition import compare, located


class Competition(unittest.TestCase):
    def test_strongest_per_metric_and_separate_historical_sizes(self):
        base = dict(
            questions=10,
            exact=8,
            failed=0,
            unstable=0,
            recall=0.9,
            precision=0.9,
            precision_n=10,
        )
        pair = dict(
            bloodgraph=base,
            release=dict(base, exact=9, precision=0.99),
            development=dict(base, recall=1, precision_n=9),
        )
        old = {"other": dict(base, questions=20, exact=10)}
        result = compare(pair, old)
        self.assertEqual(result["paired_exact_target"], 10)
        self.assertEqual(result["historical_exact_line"], 8)
        self.assertEqual(result["paired_recall"], 1)
        self.assertEqual(result["paired_precision"], 0.995)
        self.assertEqual(result["reference_abstentions"], 1)
        self.assertIsNone(compare(pair, {})["historical_precision"])
        pair["release"]["failed"] = 1
        self.assertEqual(compare(pair, {})["reference_failures"], 1)
        pair["release"]["questions"] = 11
        with self.assertRaises(ValueError):
            compare(pair, old)

    def test_located_result_supersedes_display_format_only_in_diagnostic(self):
        row = dict(task="node", exact=False, located_source=True, hits=0, missed=[True])
        self.assertEqual(located(row)["hits"], 1)
        self.assertFalse(row["exact"])
        self.assertEqual(
            located(dict(row, located_source=False, exact=True))["hits"], 0
        )
