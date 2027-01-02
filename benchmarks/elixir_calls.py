"""Audit Elixir static calls without evaluating the reviewer projects."""
from collections import Counter

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("ask_local", "entry.ex", "base_rate"),
    ("ask_unique", "tariff.ex", "extra_rate"),
    ("ask_shared", "tariff.ex", "zone_rate"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "Elixir", ("entry.ex", "tariff.ex", "other.ex"))


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "entry.ex", EXPECTED, {},
            undiscovered=("baseline", "release", "development"))
