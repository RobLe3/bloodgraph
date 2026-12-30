import unittest

from call_delta import classify, preservation


class ChangedTargets(unittest.TestCase):
    def test_equal_totals_do_not_hide_losses_or_competing_calls(self):
        def site(file, line, name):
            return (file, line, "caller", 1, "api.ts", name, 5)

        first = site("use.ts", 2, "one")
        second = site("use.ts", 3, "two")
        vendor = site("lib.js", 4, "run")
        extra = site("use.ts", 2, "wrong")
        unrelated = site("use.ts", 8, "skip")
        key = {first, second, vendor}
        rows = list(
            preservation(
                "example",
                "members",
                key,
                {first, vendor},
                {first, second, extra, unrelated},
            )
        )
        js, ts = rows
        self.assertEqual(
            (js["caller_extension"], js["lost"], js["gained"]), (".js", 1, 0)
        )
        self.assertEqual((ts["previous"], ts["candidate"]), (1, 1))
        self.assertEqual((ts["lost"], ts["gained"], ts["added_extras"]), (1, 1, 1))
        for bad in [set(), key | {extra}]:
            with self.assertRaises(ValueError):
                list(preservation("example", "members", bad, key, key))

    def test_multiple_calls_and_unknowns_are_not_unique_matches(self):
        target = ["lib.ts", "start", 7]
        sites = {("use.ts", n, "run", 1, *target) for n in range(2, 8)}
        rows = [
            ("use.ts", 2, target),
            ("use.ts", 3, target),
            ("use.ts", 3, None),
            ("use.ts", 4, ["lib.ts", "start", 8]),
            ("use.ts", 5, None),
            ("use.ts", 6, ["other.ts", "start", 7]),
            ("other.ts", 7, target),
        ]
        self.assertEqual(
            classify(sites, rows),
            dict(single=1, among_multiple=1, different=2, unknown=2),
        )
        self.assertFalse(any(classify(set(), rows).values()))


if __name__ == "__main__":
    unittest.main()
