"""Audit R environment calls without executing the archived R or Python."""
from collections import Counter

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("ask_local", "entry.R", "base_rate"),
    ("ask_unique", "tariff.R", "extra_rate"),
    ("ask_shared", "tariff.R", "zone_rate"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "R", ("entry.R", "tariff.R", "other.R"))


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "entry.R", EXPECTED, {})
