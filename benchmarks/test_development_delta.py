"""A higher total must not conceal a lost answer."""

from hashlib import sha256
import json
import unittest

from development_delta import checked, compare
from freeze import TASKS


class DevelopmentDelta(unittest.TestCase):
    def setUp(self):
        cases = [
            dict(
                task=t,
                name=t,
                file="main.ts",
                **({"targets": ["x"]} if t in ("callers", "callees") else {}),
            )
            for t in TASKS
        ]
        self.raw = json.dumps(
            dict(manifest="test", projects={"app": dict(cases=cases)})
        ).encode()
        self.rows = [
            dict(
                event="start",
                clients=[1],
                rounds=1,
                engines=["bloodgraph"],
                profile="compat",
                manifest="test",
                development=sha256(self.raw).hexdigest(),
            )
        ]
        for c in cases:
            row = dict(
                event="answer",
                engine="bloodgraph",
                project="app",
                name=c["name"],
                task=c["task"],
                clients=1,
                repeat=0,
                suffix=".ts",
                vendor=False,
                exact=True,
                error=False,
                hits=1,
                missed=[],
                extra=[],
                wall_ms=1,
                bytes=50,
            )
            if "targets" in c:
                row.update(direct_exact=True, direct_missed=[], direct_extra=[])
            if c["task"] == "node":
                row["located_source"] = True
            self.rows.append(row)

    def verify(self, rows):
        return checked(rows, self.raw, {"app": (1, 0)})

    def test_require_the_whole_development_run(self):
        self.assertEqual(len(self.verify(self.rows)), 4)
        for rows in [self.rows[:-1], self.rows + self.rows[1:2]]:
            with self.assertRaises(ValueError):
                self.verify(rows)
        for bad in [dict(holdout="x"), dict(development="x"), dict(clients=[8])]:
            with self.assertRaises(ValueError):
                self.verify([dict(self.rows[0], **bad), *self.rows[1:]])

    def test_swapped_success_and_changed_partial_answers(self):
        old = self.verify(self.rows)
        new = {k: dict(r) for k, r in old.items()}
        caller = ("app", "callers", "callers")
        callee = ("app", "callees", "callees")
        node = ("app", "node", "node")
        old[caller].update(exact=False, extra=["x1"])
        new[callee].update(exact=False, extra=["x2"])
        new[node]["located_source"] = False
        changes = list(compare(old, new))
        self.assertIn((caller, "exact", "gain"), changes)
        self.assertIn((callee, "exact", "loss"), changes)
        self.assertIn((node, "located_source", "loss"), changes)
        new[caller].update(exact=False, extra=["x3"])
        self.assertIn((caller, "extra", "loss"), list(compare(old, new)))


if __name__ == "__main__":
    unittest.main()
