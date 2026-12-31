"""Small synthetic diagnostic records; no indexer or benchmark is launched."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from competitive import ENGINES, PINS, classify, compare, load, number


class DiagnosticMatrix(unittest.TestCase):
    def setUp(self):
        self.tables = t = defaultdict(dict)
        for e, value in zip(ENGINES, [4, 10, 8]):
            t["inventory"][e,] = dict(result="clean")
            t["performance"][e,] = dict(
                status="clean", cold_n="2", cold_ms=value, sync_n="6", index_bytes=value
            )
            t["languages"][e, "ts", "typescript"] = dict(count=1000)
            for metric in (
                "symbols",
                "calls",
                "references",
                "cross_file",
                "cross_language",
            ):
                t["quality"][e, metric] = dict(expected=5, tp=5, fp=0, fn=0)
            for channel in ("sdk", "mcp"):
                for clients in ("1", "8"):
                    t["attempts_us"][e, channel, clients] = dict(
                        scheduled=16, correct=16, p50=value, p95=12, p99=14
                    )
            t["daemon"][e, "8"] = dict(verified="True", observations="2")

    def get(self, metric, phase="index", clients="", q="p50", case="ts"):
        return next(
            r
            for r in compare(("scan", "1000", case), self.tables)
            if (r["metric"], r["phase"], r["clients"], r["percentile"])
            == (metric, phase, clients, q)
        )

    def test_strongest_and_boundary(self):
        self.assertEqual(self.get("cold_ms")["color"], "GREEN")
        self.assertEqual(self.get("cold_ms")["strongest"], "development")
        self.assertEqual(self.get("cold_ms")["target"], 4)
        self.assertEqual(classify([6, 10, 8], 0.5)[0], "YELLOW")
        self.assertEqual(classify([7, 10, 15], 0.7)[0], "GREEN")
        self.assertEqual(classify([8, 10, 8], 0.5)[0], "GREY")
        self.assertEqual(classify([0, 0, 0], 0.5)[0], "GREEN")
        self.assertEqual(classify([1, None, 10], 0.5)[0], "GREY")
        with self.assertRaises(ValueError):
            number("nan")

    def test_counts_and_undefined_quality(self):
        self.tables["quality"]["bloodgraph", "calls"].update(tp=4, fn=1)
        self.assertEqual(self.get("recall_error", "calls", q="")["color"], "RED")
        self.assertEqual(self.get("index_bytes")["color"], "GREY")
        for e in ENGINES:
            self.tables["quality"][e, "cross_file"].update(tp=0, expected=0)
        self.assertEqual(self.get("recall_error", "cross_file", q="")["color"], "GREY")

    def test_reader_failures_and_evidence(self):
        self.assertEqual(self.get("search_us", "sdk", 1)["color"], "GREEN")
        self.assertEqual(self.get("search_us", "sdk", 1, "p95")["color"], "GREY")
        self.assertEqual(self.get("response_bytes", "sdk", 1)["color"], "GREY")
        self.tables["daemon"]["release", "8"]["verified"] = "False"
        self.assertEqual(self.get("search_us", "mcp", 8)["color"], "GREY")
        self.tables["attempts_us"]["bloodgraph", "sdk", "8"]["correct"] = 14
        r = self.get("search_error", "sdk", 8, "")
        self.assertEqual(
            (r["color"], r["bloodgraph"], r["bloodgraph_n"]), ("RED", 0.125, 16)
        )
        self.assertEqual(self.get("search_us", "sdk", 8)["color"], "GREY")
        self.tables["inventory"]["bloodgraph",]["result"] = "review"
        self.assertEqual(self.get("cold_ms")["color"], "GREY")
        for e in PINS:
            self.tables["inventory"][e,]["result"] = "N/A"
        self.assertEqual(self.get("cold_ms", case="ts~blood")["color"], "N/A")
        self.assertEqual(
            self.get("search_error", "sdk", 8, "", case="ts~blood")["color"], "RED"
        )

    def test_routes_and_missing_inventory(self):
        self.tables["languages"]["release", "ts", "typescript"]["count"] = 999
        self.assertEqual(self.get("cold_ms")["color"], "GREY")
        self.tables.clear()
        rows = list(compare(("full", "1000", "ts"), self.tables))
        self.assertEqual([r["color"] for r in rows], ["GREY"])

    def test_pins_and_archive(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            builds = root / "builds.json"
            builds.write_text(json.dumps({e: dict(revision="wrong") for e in ENGINES}))
            (root / "archive.json").write_text(
                json.dumps({"builds.json": sha256(builds.read_bytes()).hexdigest()})
            )
            with self.assertRaisesRegex(ValueError, "unverified release"):
                load(root)
            builds.write_text("{}")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                load(root)
