from unittest import TestCase

from workspace_delta import compare, score


class WorkspaceDelta(TestCase):
    def test_existing_occurrence_consumes_quota_and_swaps_fail(self):
        def sample(target, oracle="same"):
            row = [None, [target]]
            return score([
                dict(file="a", line=3, observed=[row] * 3, added=[row] * 2,
                     calls=[dict(target=[target])] * 2),
                dict(summary=dict(scope="added", declaredMethods=True, added=2,
                                  unconfirmedAdded=1, compiler="ts", compilerHash="pin",
                                  es5=None, evidence=dict(pin="x", metadata={}, oracle=oracle))),
            ])

        a, b = sample("a"), sample("b")
        self.assertEqual(compare(a, a)["candidate"], 1)
        self.assertEqual(compare(a, b)["lost"], 1)
        self.assertEqual(compare(a, b)["new_unconfirmed"], 1)
        with self.assertRaises(ValueError):
            compare(a, sample("a", "other"))
        with self.assertRaises(ValueError):
            score([])
