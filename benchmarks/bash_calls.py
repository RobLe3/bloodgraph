"""Check complete Bash call multisets. Parse reviewer inputs without execution."""
from collections import Counter
import subprocess as sp

from review_calls import arguments, compare, script_fixtures

EXPECTED = Counter([
    ("ask_local", "entry.sh", "base_rate"),
    ("ask_unique", "tariff.sh", "extra_rate"),
    ("ask_shared", "tariff.sh", "zone_rate"),
])


def fixtures(archive):
    yield from script_fixtures(archive, "Bash", ("entry.sh", "tariff.sh", "other.sh"))


def verify(tree, evidence):
    evidence.mkdir()
    for path in sorted(tree.glob("*.sh")):
        result = sp.run(["/bin/bash", "--noprofile", "--norc", "-n"], input=path.read_bytes(),
                        env={"PATH": "", "HOME": str(evidence)}, cwd=evidence, capture_output=True,
                        timeout=5, check=True)
        (evidence / (path.name + ".syntax")).write_bytes(result.stderr)


if __name__ == "__main__":
    version = sp.check_output(["/bin/bash", "--version"], env={}, text=True).splitlines()[0]
    compare(arguments(__doc__), fixtures, verify, "entry.sh", EXPECTED, {"bash": version},
            undiscovered=("baseline", "release", "development"))
