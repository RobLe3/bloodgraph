"""Audit directed calls for C# and VB.NET. Do not run project code."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import zipfile

from edit_guards import ARCHIVE, ROOT, digest
from review_calls import arguments, compare, static_fixtures


def module(name, entries):
    result = [f"Public Module {name}"]
    for fn, value in entries:
        args = "ByVal amber As Integer" if fn == "quietcase" else ""
        result += [f"    Public Function {fn}({args}) As Integer",
                   f"        Return {value}", "    End Function"]
    return "\n".join(result + ["End Module", ""])


def vb_fixtures(archive):
    if digest(archive) != ARCHIVE:
        raise ValueError("unrecognized archive")
    with zipfile.ZipFile(archive) as z:
        code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_extended.py"))
        rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    data = [module(*map(ast.literal_eval, node.args)) for node in ast.walk(code)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "vb"]
    for variant in ("duplicate", "distinct"):
        files = dict(zip(("Panel.vb", "Paints.vb", "Archive.vb"), data, strict=True))
        if variant == "distinct":
            files["Archive.vb"] = files["Archive.vb"].replace("violet", "violetx")
        row, = [r for r in rows if r["language"] == "Visual Basic .NET" and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


if __name__ == "__main__":
    args = arguments(__doc__)
    out = args.evidence
    for language, fixtures, entry, expected in [
        ("cs", lambda archive: static_fixtures(archive, "C#"), "Counter.cs", [
            ("mintHere", "Counter.cs", "localStone"),
            ("mintFresh", "Quarry.cs", "freshStone"),
            ("mintNamed", "Quarry.cs", "commonStone"),
        ]),
        ("vb", vb_fixtures, "Panel.vb", [
            ("nearcase", "Panel.vb", "amber"),
            ("farcase", "Paints.vb", "cobalt"),
            ("twincase", "Paints.vb", "violet"),
        ]),
    ]:
        args.evidence = out.with_name(out.name + "-" + language)
        compare(args, fixtures, lambda tree, evidence: None, entry, Counter(expected),
                {"language": language})
