"""Partial workload data must not be presented as a completed accuracy bar."""

import csv
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
from progress import bar, compatibility, development, gates, method_progress  # noqa: E402


class Monitor(unittest.TestCase):
    def test_no_pooling_or_partial_method_reports(self):
        with (root / "benchmarks/members-v40.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        lines = method_progress(rows)
        self.assertTrue(lines[0].endswith("2/5"))
        self.assertEqual(
            [int(line.rsplit(" ", 1)[1]) for line in lines[1:]], [113, 131, 64, 0, 0]
        )
        stronger = [
            dict(r, exact=r["sites"]) if r["engine"] == "release" else r for r in rows
        ]
        self.assertTrue(method_progress(stronger)[0].endswith("1/5"))
        for bad in (rows[:-1], rows + [rows[0]], [dict(rows[0], sites="1"), *rows[1:]]):
            with self.assertRaises(ValueError):
                method_progress(bad)

    def test_gate_scope(self):
        self.assertIn("░", bar("partial", [True] * 99 + [False]))
        self.assertNotIn("░", bar("done", [True] * 100))
        body = "\n".join(f"- [ ] M{i} — next" for i in range(1, 7))
        self.assertEqual(sum(gates(body + "\n- [x] release approval")), 0)
        with self.assertRaises(ValueError):
            gates(body + "\n- [x] M2 duplicate")

    def test_matched_orders_reject_incomplete_or_mixed_runs(self):
        with (root / "benchmarks/matched.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        lines = compatibility(rows, "development")
        self.assertEqual(len(lines), 5)
        for line in lines[1:]:
            self.assertIn("283/300", line)
            self.assertIn("275/300", line)
        for wrong in (
            rows[:-1],
            rows + rows[:1],
            [dict(rows[0], revision="a" * 12)] + rows[1:],
        ):
            with self.assertRaises(ValueError):
                compatibility(wrong, "development")
        with self.assertRaises(ValueError):
            compatibility(rows, "holdout")

    def test_second_pool_cannot_mix_with_original(self):
        with (root / "benchmarks/matched.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        names = {"codegraph": "vite", "typescript": "core", "excalidraw": "router"}
        new = [dict(r, project=names[r["project"]]) for r in rows]
        self.assertIn("second sample", compatibility(new, "development")[0])
        with self.assertRaises(ValueError):
            compatibility(rows[:1] + new[1:], "development")

    def test_paired_coverage(self):
        with (root / "benchmarks/development.csv").open(newline="") as f:
            cells = list(csv.DictReader(f))
        result = development(cells)
        self.assertEqual(len(result), 3)
        for line in result[1:]:
            self.assertTrue(line.endswith("/300"))
        current = [
            r
            for r in cells
            if r["runner"] == cells[-1]["runner"] and r["engine"] == "bloodgraph"
        ]
        for invalid in [
            current[:-1],
            current + [current[-1]],
            current[:-1] + [dict(current[-1], n="0")],
        ]:
            with self.assertRaises(ValueError):
                development(invalid)


if __name__ == "__main__":
    unittest.main()
