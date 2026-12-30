"""Freeze or replay development questions on the independent M2 source pool."""

import argparse
from pathlib import Path

from freeze import freeze
from m1 import ROOT
from refresh import SOURCE, SPLIT, MANIFEST, COUNTS, verify
from semantic import development

EXPECTED = {
    "development": "7e000be365aed62a8c737422ed4378082bb62583cd20d4258bcc9eb16b0a74cb",
    "holdout": "911b24be0ecd07d282d4aa314d4ed1e798a09b8f726a70f8ba5e676ba7083cc9",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "development"))
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--paired", action="store_true")
    parser.add_argument("--load", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    parser.set_defaults(source=SOURCE, dest=SPLIT, profile="compat")
    args = parser.parse_args()
    verify(SOURCE)
    if args.action == "freeze":
        freeze(args, MANIFEST, COUNTS)
    else:
        development(args, SPLIT, MANIFEST, COUNTS, EXPECTED["development"])


if __name__ == "__main__":
    main()
