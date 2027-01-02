"""The path diagnostic must reject partial or incomparable measurements."""

from copy import deepcopy
import unittest

from competitive import PINS
from sdk_paths import CASES, ORDERS, score


class SDKPaths(unittest.TestCase):
    def setUp(self):
        self.events = [
            dict(
                profile=False,
                count=20,
                rounds=12,
                width=24,
                input="046557e4bad5188ac26ecf7dd3151ac894928b1335b713f9b1f4309f67ab940e",
                builds=[{}, *[dict(pin=pin) for pin in PINS.values()]],
            )
        ]
        for case, length in CASES.items():
            for slot in range(3):
                self.events.append(
                    dict(
                        workload=case,
                        slot=slot,
                        route=list(range(length)) if length else None,
                    )
                )
            for trial, order in enumerate(ORDERS * 2):
                for slot in order:
                    self.events.append(
                        dict(
                            label=case,
                            round=trial,
                            slot=slot,
                            times_ns=[[1000, 3000, 2000][slot]] * 20,
                            cpu_us=[30, 40, 35][slot],
                        )
                    )
        self.events.append(dict(verified=True))

    def test_strongest_peer_per_metric(self):
        result = score(self.events)
        self.assertEqual(len(result), 20)
        self.assertEqual(result[0]["diagnostic"], "GREEN")
        self.assertEqual(result[3]["diagnostic"], "YELLOW")
        self.assertEqual(result[3]["best"], "development")

    def test_id_diagnostic_requires_complete_named_sweep_and_batch(self):
        header = dict(self.events[0], idsOnly=True, count=110)
        events = [header]
        names = ["entry", *(f"{layer}{i}" for layer in ("left", "right") for i in range(24)),
                 "finish", "isolated", "a", "b", "c", "d"]
        sites = [[name, "function", "routes.ts", i + 1] for i, name in enumerate(names)]
        for label in ("hot", "sweep", "batch"):
            for slot in range(3):
                events.append(dict(workload=label, slot=slot, sites=sites[:1] if label == "hot" else sites))
            for row in self.events[4:40]:
                events.append(dict(row, label=label, times_ns=[1000] * 110))
        events.append(self.events[-1])
        result = score(events)
        self.assertEqual(len(result), 12)
        self.assertEqual({row["samples"] for row in result}, {1320})
        with self.assertRaises(ValueError):
            score(events[:-40] + events[-1:])
        sites[-1][0] = "not-a-target"
        with self.assertRaises(ValueError):
            score(events)

    def test_search_rejects_reordered_sources_and_substituted_queries(self):
        events = [dict(self.events[0], searchOnly=True, count=110)]
        names = ["entry", *(f"{layer}{i}" for layer in ("left", "right") for i in range(24)),
                 "finish", "isolated", "a", "b", "c", "d"]
        for label, queries in [
            ("exact", ["entry"]), ("alternate", ["entry", "finish"]), ("absent", ["missing"]),
            ("prefix", ["left"]), ("rotate", ["left", "right"]),
        ]:
            for slot in range(3):
                pages = [[[n, "function", "routes.ts", i + 1] for i, n in enumerate(names)
                          if n.startswith(query)] for query in queries]
                events.append(dict(workload=label, slot=slot, queries=queries, sites=pages))
            for row in self.events[4:40]:
                events.append(dict(row, label=label, times_ns=[1000] * 110))
        events.append(self.events[-1])
        self.assertEqual(len(score(events)), 20)
        for key in ["queries", "sites"]:
            changed = deepcopy(events)
            rotated = changed[-38]
            self.assertEqual(rotated["workload"], "rotate")
            if key == "queries":
                rotated[key] = ["left", "left"]
            else:
                rotated[key][1].reverse()
            with self.assertRaises(ValueError):
                score(changed)
        events[0]["idsOnly"] = True
        with self.assertRaises(ValueError):
            score(events)

    def test_refuse_drift(self):
        for index, field, value in [
            (0, "input", "changed"),
            (0, "builds", []),
            (2, "route", [1, 0]),
            (4, "slot", 1),
            (5, "times_ns", [1]),
            (6, "cpu_us", 0),
            (-1, "verified", False),
        ]:
            with self.subTest(field=field):
                events = deepcopy(self.events)
                events[index][field] = value
                with self.assertRaises(ValueError):
                    score(events)
