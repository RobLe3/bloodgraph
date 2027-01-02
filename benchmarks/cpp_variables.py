"""Audit top-level C++ variable identities without running the project."""
from pathlib import Path

from cpp_linkage import run
from review_calls import arguments


SOURCE = Path(__file__).resolve().parents[1] / "tests/fixtures/cpp-variables/forms.cpp"


def variables(ast, source):
    found = []
    for decl in ast["inner"]:
        if decl["kind"] != "VarDecl" or decl.get("isImplicit"):
            continue
        name = decl["name"]
        offset = decl["loc"]["offset"]
        if not source.startswith(name.encode(), offset):
            raise ValueError(f"unmatched source location: {name}")
        found.append((source.count(b"\n", 0, offset) + 1, name))
    if len(found) != 8:
        raise ValueError(f"unexpected variable count: {found}")
    return sorted(found)


if __name__ == "__main__":
    run(arguments(__doc__, archive=False), SOURCE, variables, "variables")
