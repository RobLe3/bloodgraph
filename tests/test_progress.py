"""Partial workload data must not be presented as a completed accuracy bar."""

import csv
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
from progress import (  # noqa: E402
    bar,
    blockers,
    compatibility,
    development,
    gates,
    method_progress,
    preservation_progress,
    depth_progress,
    edit_progress,
    recorded_edits,
)


class Monitor(unittest.TestCase):
    def test_production_issue_status_is_not_release_qualification(self):
        def issue(n, priority, state="open", reason=None):
            return dict(
                number=n,
                title=priority + " · test",
                state=state,
                state_reason=reason,
                repository_url="https://api.github.com/repos/RobLe3/bloodgraph",
            )

        rows = [
            issue(27, "P0"),
            issue(28, "P0", "closed", "completed"),
            issue(29, "P1", "closed", "not_planned"),
            issue(30, "unknown"),
        ]
        report = "\n".join(blockers(rows, 4))
        self.assertIn("1/2", report)
        self.assertIn("#27", report)
        self.assertNotIn("#28", report)
        self.assertIn("#29", report)
        self.assertIn("#30", report)
        for incomplete in (
            rows[:-1],
            [*rows[:3], rows[0]],
            [*rows[:3], dict(rows[3], repository_url="elsewhere")],
        ):
            with self.assertRaises(ValueError):
                blockers(incomplete, 4)

    def test_graph_agreement_keeps_peers_and_warnings_separate(self):
        with (root / "benchmarks/depth-v48.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        lines = depth_progress(rows)
        self.assertTrue(all(line.endswith("4/35") for line in lines[:2]))
        self.assertIn("16/211", lines[2])
        for bad in (
            rows[1:],
            rows + [rows[0]],
            [dict(rows[0], files_shared=0), *rows[1:]],
            [dict(rows[0], bg_diagnostics=99), *rows[1:]],
            [dict(rows[0], calls_ref_only=-1), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                depth_progress(bad)

    def test_controlled_load_does_not_replace_the_full_matrix(self):
        from progress import load_progress

        def load(version):
            with (root / f"benchmarks/stress-{version}.csv").open(newline="") as stream:
                return list(csv.DictReader(stream))

        rows = load("v51")
        self.assertTrue(load_progress(rows)[0].endswith("30/30"))
        self.assertTrue(load_progress(load("v50"))[0].endswith("27/30"))
        latest = load_progress(load("v58"))
        self.assertTrue(latest[0].endswith("28/30"))
        self.assertIn("2×2: 5/7", latest[2])
        for bad in (
            rows[1:],
            [rows[1], *rows[1:]],
            [dict(rows[0], wall_ms="nan"), *rows[1:]],
            [dict(rows[0], live_ms="0"), *rows[1:]],
            [dict(rows[0], reader_min_ms="inf"), *rows[1:]],
            [dict(rows[0], reader_max_ms="2001"), *rows[1:]],
            [dict(rows[0], wall_ms="2000"), *rows[1:]],
            [dict(rows[0], passed="False"), *rows[1:]],
            [dict(rows[0], overlap="False"), *rows[1:]],
            [dict(rows[0], indexes="0"), *rows[1:]],
            [dict(rows[0], builds="3"), *rows[1:]],
            [dict(rows[0], rebuild=""), *rows[1:]],
            [dict(rows[0], alive="False"), *rows[1:]],
            [dict(rows[0], correct="False"), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                load_progress(bad)
        self.assertTrue(any("Controlled load" in line for line in recorded_edits(root)))

    def test_maximum_load_accounts_for_incomplete_overlap(self):
        from progress import load_progress

        with (root / "benchmarks/stress-v60-retained.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        report = load_progress(rows, maximum=True)
        self.assertTrue(report[0].endswith("25/30"))
        self.assertTrue(report[3].endswith("29/30"))
        self.assertTrue(report[4].endswith("24/30"))
        missing = next(row for row in rows if row["overlap"] == "False")
        missing["overlap"] = "True"
        with self.assertRaises(ValueError):
            load_progress(rows, maximum=True)
        summary = recorded_edits(root)
        self.assertIn("v146-replay", summary[0])
        for version in (
            "v70-values", "v70-values-repeat", "v70-values-staggered",
            "v146-first", "v146-repeat", "v146-staggered",
        ):
            start = next(i for i, line in enumerate(summary) if f"({version}," in line)
            self.assertTrue(summary[start + 1].endswith("30/30"))
            if not version.endswith("-staggered"):
                self.assertTrue(summary[start + 5].endswith("30/30"))
        self.assertTrue(any("v68-assertions" in line for line in summary[1:]))
        self.assertTrue(any(line.endswith("20/30") for line in summary[1:]))
        self.assertTrue(any("v66-locals" in line for line in summary[1:]))
        self.assertTrue(any("v63-parameters" in line for line in summary[1:]))
        self.assertTrue(any("v61-leaf" in line for line in summary[1:]))
        self.assertTrue(any("v61-instrumented" in line for line in summary))

    def test_edit_summary_fails_closed(self):
        with (root / "benchmarks/edits-9116dbb.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertTrue(edit_progress(rows)[0].endswith("8/9"))
        self.assertTrue(
            edit_progress([dict(rows[0], rebuilds=2), *rows[1:]])[0].endswith("7/9")
        )
        for bad in (
            rows[:-1],
            rows + [rows[0]],
            [rows[0], dict(rows[1], passed=30), *rows[2:]],
            [dict(rows[0], p95_ms="nan"), *rows[1:]],
            [dict(rows[0], p99_ms=2000, max_ms=2000), *rows[1:]],
            [dict(rows[0], edits=29), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                edit_progress(bad)
        reports = recorded_edits(root)
        self.assertIn("M5 edit workloads", reports[1])
        self.assertTrue(any(line.startswith("Stress workloads") for line in reports))

    def test_recorded_exact_counts_do_not_replace_the_identity_gate(self):
        with (root / "benchmarks/preservation-v67.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        current = preservation_progress(rows)
        self.assertIn("45709/45890", current[1])
        self.assertIn("181 non-exact", current[2])
        ms = next(r for r in rows if r["project"] == "typescript" and r["control"] == "members")
        ms.update(candidate="2930", gained="2", lost="1")
        changed = preservation_progress(rows)
        self.assertTrue(changed[0].endswith("7/8"))
        self.assertIn("45710/45890", changed[1])
        self.assertIn("180 non-exact", changed[2])
        self.assertIn("gained 2, lost 1", changed[2])

    def test_site_loss_cannot_hide_behind_a_balanced_total(self):
        with (root / "benchmarks/preservation-v57.csv").open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertTrue(preservation_progress(rows)[0].endswith("8/8"))
        swap = [dict(r) for r in rows]
        swap[2].update(lost="1", gained="1")
        self.assertTrue(preservation_progress(swap)[0].endswith("7/8"))
        extra = [dict(r) for r in rows]
        extra[-1]["added_extras"] = "1"
        self.assertTrue(preservation_progress(extra)[0].endswith("7/8"))
        for bad in (rows[1:], rows + [rows[0]], [dict(rows[0], candidate="1"), *rows[1:]]):
            with self.assertRaises(ValueError):
                preservation_progress(bad)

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
