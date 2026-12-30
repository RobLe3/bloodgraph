import csv
from pathlib import Path
import unittest

from depth_review import check_inventory, review, UNRESOLVED


class EndpointReview(unittest.TestCase):
    def setUp(self):
        with Path(__file__).with_name("depth-reviews.csv").open() as f:
            self.samples = list(csv.DictReader(f))

    def test_decisions_are_per_pin_and_endpoint(self):
        decision = self.samples[0]
        rows = review(self.samples, [decision])
        self.assertEqual(rows[0], decision)
        self.assertTrue(all(r["classification"] == UNRESOLVED for r in rows[1:]))
        self.assertEqual(review(self.samples, self.samples), self.samples)
        for bad in (
            dict(target_line="0"),
            dict(source_id="new"),
            dict(evidence=" "),
            dict(classification="safe"),
        ):
            with self.assertRaises(ValueError):
                review(self.samples, [dict(decision, **bad)])
        with self.assertRaises(ValueError):
            review(self.samples, [decision, decision])
        with self.assertRaises(ValueError):
            review(self.samples + [decision], [])

    def test_reviewed_subset_is_not_the_inventory(self):
        with Path(__file__).with_name("depth-v48.csv").open() as matrix:
            with self.assertRaises(ValueError):
                check_inventory(self.samples, csv.DictReader(matrix))
