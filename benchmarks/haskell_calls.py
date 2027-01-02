"""Audit direct Haskell calls. Parse archive data without running the projects."""
from collections import Counter

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("nearcase", "Panel.hs", "amber"),
    ("farcase", "Paints.hs", "cobalt"),
    ("twincase", "Paints.hs", "violet"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "Haskell", ("Panel.hs", "Paints.hs", "Archive.hs"),
                               group="extended", decoy="violet")


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "Panel.hs", EXPECTED, {},
            undiscovered=("baseline", "release", "development"))
