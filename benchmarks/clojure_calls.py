"""Audit direct Clojure calls. Parse archive data without running the projects."""
from collections import Counter

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("nearcase", "panel.clj", "amber"),
    ("farcase", "paints.clj", "cobalt"),
    ("twincase", "paints.clj", "violet"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "Clojure", ("panel.clj", "paints.clj", "archive.clj"),
                               group="extended", decoy="violet")


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "panel.clj", EXPECTED, {},
            undiscovered=("baseline", "release", "development"))
