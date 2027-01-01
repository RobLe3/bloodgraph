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
