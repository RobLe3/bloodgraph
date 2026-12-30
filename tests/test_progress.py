"""Partial workload data must not be presented as a completed accuracy bar."""

import csv
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
from progress import development, gates  # noqa: E402


class Monitor(unittest.TestCase):
    def test_gate_scope(self):
        body = "\n".join(f"- [ ] M{i} — next" for i in range(1, 7))
        self.assertEqual(sum(gates(body + "\n- [x] release approval")), 0)
        with self.assertRaises(ValueError):
            gates(body + "\n- [x] M2 duplicate")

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
