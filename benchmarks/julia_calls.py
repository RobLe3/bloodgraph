"""Audit direct Julia calls. Parse archive data without running the projects."""
from collections import Counter

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("nearcase", "Panel.jl", "amber"),
    ("farcase", "Paints.jl", "cobalt"),
    ("twincase", "Paints.jl", "violet"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "Julia", ("Panel.jl", "Paints.jl", "Archive.jl"),
                               group="extended", decoy="violet")


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "Panel.jl", EXPECTED, {},
            undiscovered=("baseline", "release", "development"))
