"""A timing win cannot hide a missing client, failed answer or changed build."""

import unittest
from sdk_diagnostic import ENGINES, PINS, score


def sample():
    yield {"meta": {"builds": {k: {"revision": v} for k, v in PINS.items()}}}
    queries = [dict(name=f"f{i}", path=f"f{i}.ts") for i in range(8)]
    for case in ("ts~ts", "ts~rs"):
        for engine in ENGINES:
            yield dict(case=case, engine=engine, info={"files": 1000}, queries=queries,
                       graph={"exact": True})
        for n in (1, 8):
            for pair in range(4):
                for engine in ENGINES[::-1] if pair % 2 else ENGINES:
                    key = dict(case=case, clients=n, engine=engine, pair=pair)
                    yield dict(key, event="probe", stage="warm", warm=[{"ok": True}] * n)
                    cost = {"bloodgraph": 50, "release": 101, "development": 100}[engine]
                    yield dict(key, event="samples", responses=[
                        dict(queries[i % 8], round=i // n, client=i % n, ok=True, us=cost)
                        for i in range(128)])
        yield {"case": case, "complete": True}
    yield {"verified": True}


class Diagnostic(unittest.TestCase):
    def test_strongest_per_percentile(self):
        rows = list(sample())
        self.assertEqual([r["status"] for r in score(rows)], ["GREEN"] * 12)
        for row in rows:
            if row.get("engine") == "development" and "responses" in row:
                for hit in row["responses"]:
                    hit["us"] = 80
        self.assertEqual([r["status"] for r in score(rows)], ["YELLOW"] * 12)

    def test_fail_closed(self):
        for field, value in (("ok", False), ("us", -1), ("path", "another.ts"), ("client", 1)):
            rows = list(sample())
            rows[5]["responses"][0][field] = value
            with self.assertRaises(ValueError):
                score(rows)
        rows = list(sample())
        for i in (1, 4, 5, -1):
            partial = list(rows)
            partial.pop(i)
            with self.assertRaises((ValueError, KeyError)):
                score(partial)
        rows[0]["meta"]["builds"]["release"]["revision"] = "other"
        with self.assertRaises(ValueError):
            score(rows)


if __name__ == "__main__":
    unittest.main()
