"""Extract the renamed identifiers from the trusted GHC 9.10.3 fixture dump."""
import json
from pathlib import Path
import re
import sys


def variables(dump):
    # HsVar only, not declaration labels, signatures or import declarations.
    pattern = (r"\(HsVar\s+\(NoExtField\)\s+\(L\s+\(EpAnn\s+"
               r"\(EpaSpan \{ ([^}]+) \}\)[^{}]*?\{Name: ([^}]+)\}")
    matches = re.findall(pattern, dump)
    if not matches or len(matches) != dump.count("(HsVar\n"):
        raise ValueError("unexpected renamed AST layout")
    return dict(sorted(matches))


if __name__ == "__main__":
    print(json.dumps(variables(Path(sys.argv[1]).read_text()), indent=2))
