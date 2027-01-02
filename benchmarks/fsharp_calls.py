"""Audit direct F# calls. Parse archive data without running the projects."""
from collections import Counter

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("nearcase", "Panel.fs", "amber"),
    ("farcase", "Paints.fs", "cobalt"),
    ("twincase", "Paints.fs", "violet"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "F#", ("Panel.fs", "Paints.fs", "Archive.fs"),
                               group="extended", decoy="violet")


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "Panel.fs", EXPECTED, {},
            undiscovered=("baseline", "release", "development"))
