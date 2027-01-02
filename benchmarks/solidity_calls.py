"""Audit directed calls for Solidity without executing the archived helper."""
from collections import Counter

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("nearcase", "Panel.sol", "amber"),
    ("farcase", "Paints.sol", "cobalt"),
    ("twincase", "Paints.sol", "violet"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "Solidity", ("Panel.sol", "Paints.sol", "Archive.sol"),
                               group="extended", decoy="violet")


if __name__ == "__main__":
    compare(arguments(__doc__), fixtures, lambda tree, evidence: None, "Panel.sol", EXPECTED, {})
