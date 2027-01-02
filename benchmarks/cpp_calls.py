"""Compare the two isolated C++ call fixtures with Clang and both pinned references."""
from argparse import Namespace
from pathlib import Path

from cpp_linkage import run
from review_calls import arguments


def qualified(ast, source, name):
    """Match callee declaration IDs, never a spelling found elsewhere in the AST."""
    declarations = {}
    sites = []

    def line(offset):
        if not 0 <= offset < len(source):
            raise ValueError("invalid Clang source offset")
        return source.count(b"\n", 0, offset) + 1

    def visit(node, caller=None):
        kind = node.get("kind")
        if kind in ("FunctionDecl", "CXXMethodDecl", "ObjCMethodDecl") and not node.get("isImplicit"):
            caller = node["name"]
            offset = node["loc"]["offset"]
            if kind != "ObjCMethodDecl" and not source.startswith(caller.encode(), offset):
                raise ValueError("unmatched Clang declaration")
            declarations[node["id"]] = caller, line(offset)
        if kind in ("CallExpr", "CXXMemberCallExpr"):
            callee = node["inner"][0]
            while callee["kind"] == "ImplicitCastExpr":
                callee, = callee["inner"]
            if callee["kind"] == "MemberExpr":
                target = callee["referencedMemberDecl"]
            elif callee["kind"] == "DeclRefExpr":
                target = callee["referencedDecl"]["id"]
            else:
                raise ValueError("unrecognized callee expression")
            sites.append((caller, line(node["range"]["begin"]["offset"]), target))
        for child in node.get("inner", []):
            visit(child, caller)

    visit(ast)
    if len(sites) != {"calc.cpp": 3, "calc.mm": 4}[name]:
        raise ValueError("incomplete compiler control")
    return sorted((owner, site, name, *declarations[target]) for owner, site, target in sites)


if __name__ == "__main__":
    args = arguments(__doc__, archive=False)
    args.evidence.mkdir()
    for suffix in ("cpp", "mm"):
        fixture = Path(__file__).parent / "fixtures/qualified141" / ("calc." + suffix)
        options = Namespace(**vars(args))
        options.evidence = args.evidence / suffix
        run(options, fixture, lambda ast, src: qualified(ast, src, fixture.name), "expected_calls")
