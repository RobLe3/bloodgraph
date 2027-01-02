"""Audit direct Erlang calls. Parse archive data without running the projects."""
from collections import Counter

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("nearcase", "panel.erl", "amber"),
    ("farcase", "paints.erl", "cobalt"),
    ("twincase", "paints.erl", "violet"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "Erlang", ("panel.erl", "paints.erl", "archive.erl"),
                               group="extended", decoy="violet")


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "panel.erl", EXPECTED, {})
