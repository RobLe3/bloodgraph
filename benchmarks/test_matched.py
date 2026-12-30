import unittest

from matched import check_pair, comparison, outcome
from score import ENGINES


class Matched(unittest.TestCase):
    def test_tied_totals_cannot_hide_a_lost_answer(self):
        a, b = [True] * 30, [False] * 30
        result = comparison({"left": a, "right": b}, {"left": b, "right": a})
        self.assertEqual(result, dict(gained=1, lost=1, varying=0))
        result = comparison({"x": a[:-1] + [False]}, {"x": a})
        self.assertEqual(result, dict(gained=0, lost=1, varying=1))
        with self.assertRaises(ValueError):
            comparison({"x": a}, {"y": a})
        self.assertTrue(outcome(dict(task="node", exact=False, located_source=True)))
        self.assertFalse(outcome(dict(task="node", exact=True, located_source=False)))

    def test_order_and_build_checks(self):
        setup = dict(
            profile="compat",
            engines=list(ENGINES),
            reverse=False,
            binaries={"bloodgraph": "test", "bloodgraph-worker": "test"},
            reference_files={"release": "test", "development": "test"},
        )

        def rows(reverse):
            result = [dict(setup, reverse=reverse)]
            for project, order in zip(
                ("codegraph", "typescript", "excalidraw"),
                ("012", "120", "201"),
                strict=True,
            ):
                for i in order[::-1] if reverse else order:
                    result.append(
                        dict(event="answer", project=project, engine=ENGINES[int(i)])
                    )
            return result

        a, b = rows(False), rows(True)
        check_pair(a, b)
        for bad in (a, b[:-1], [b[0]] + a[1:], [dict(b[0], revision="other")] + b[1:]):
            with self.assertRaises(ValueError):
                check_pair(a, bad)
