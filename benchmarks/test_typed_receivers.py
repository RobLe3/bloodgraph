"""Protect matched input and endpoint identities in the receiver audit."""
import csv
import json
from pathlib import Path
import unittest


def results(version):
    with Path(__file__).with_name(f"typed-receivers-v{version}.csv").open() as source:
        rows = list(csv.DictReader(source))
    by_key = {(r["language"], r["receiver"], r["engine"]): r for r in rows}
    if len(rows) != len(by_key):
        raise ValueError("duplicate receiver control")
    return by_key


class ReceiverAudit(unittest.TestCase):
    def test_package_calls_gain_four_without_changing_inputs_or_reference_answers(self):
        old, new = results(103), results(104)
        self.assertEqual(old.keys(), new.keys())
        self.assertEqual(len(new), 30)
        gains = set()
        for key, row in new.items():
            language, receiver, engine = key
            if engine != "bloodgraph" or old[key]["exact"] == "1":
                self.assertEqual(row, old[key])
                self.assertEqual(row["exact"], "1")
            for field in ("input_sha256", "target"):
                self.assertEqual(row[field], old[key][field])
                self.assertEqual(row[field], new[language, receiver, "release"][field])
            if row["exact"] == "1":
                self.assertEqual(json.loads(row["actual"]),
                                 json.loads(new[language, receiver, "release"]["actual"]))
                if old[key]["exact"] == "0":
                    gains.add((language, receiver))
        self.assertEqual(gains, {(lang, name) for lang in ("go", "java")
                                 for name in ("Alpha", "Beta")})
