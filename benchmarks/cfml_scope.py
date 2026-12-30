"""Check which component owns a tag call. Do not equate this with resolving it."""

import argparse
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from language_cells import indexed
from m1 import ROOT, references


BODIES = {
    "static": ("<section>#rowValue()#</section>", ["rowValue"]),
    "void": ("<br>#rowValue()#", ["rowValue"]),
    "flat": ("<ui:#kindValue()# />", ["kindValue"]),
    "adjacent": ("<ui:#kindValue()##styleValue()# />", ["kindValue", "styleValue"]),
    "nested": ("<card-#outerKind(#innerKind()#)# />", ["outerKind", "innerKind"]),
    "pair": (
        "<ui:#outerKind(#innerKind()#)#>#rowValue()#</ui:#outerKind(#innerKind()#)#>",
        ["outerKind", "innerKind", "rowValue"],
    ),
    "quoted": ('<ui:#outerKind("#innerKind()#")# />', ["outerKind", "innerKind"]),
    "literal": ('#printValue("<ui:##notACall()## />")#', ["printValue"]),
    "damaged": (
        '<card-#outerKind(#innerKind()#)#bad# data="#attrValue()#" />',
        ["attrValue"],
    ),
}


def cases(tree):
    for name, (body, calls) in BODIES.items():
        for ending, sep in [("lf", "\n"), ("crlf", "\r\n")]:
            path = name + ending + ".cfc"
            lines = [
                "<cfcomponent>",
                '  <cffunction name="draw">',
                "    <cfset openPanel()>",
                "    <cfoutput>ä🌱 " + body + "</cfoutput>",
                "    <cfset closePanel()>",
                "  </cffunction>",
                '  <cffunction name="flush"><cfset sendPanel()></cffunction>',
                "</cfcomponent>",
            ]
            (tree / path).write_bytes(sep.join(lines).encode())
            methods = [
                ("draw", 2, 2, 6, len(lines[5])),
                ("flush", 7, 2, 7, len(lines[6])),
            ]
            refs = [
                ("draw", "openPanel", 3),
                ("draw", "closePanel", 5),
                ("flush", "sendPanel", 7),
            ]
            refs.extend(("draw", call, 4) for call in calls)
            yield name, ending, path, methods, sorted(refs)


def observations(db, native, path):
    methods, refs = (
        (
            "SELECT name,start,col,end,end_col FROM symbols WHERE path=? AND kind='method'",
            """SELECT s.name,r.name,r.line FROM refs r LEFT JOIN symbols s ON s.id=r.src
            WHERE r.path=? AND r.kind='calls'""",
        )
        if native
        else (
            "SELECT name,start_line,start_column,end_line,end_column FROM nodes WHERE file_path=? AND kind='method'",
            """SELECT n.name,r.reference_name,r.line FROM unresolved_refs r LEFT JOIN nodes n ON n.id=r.from_node_id
            WHERE r.file_path=? AND r.reference_kind='calls'""",
        )
    )
    return tuple(
        db.execute(sql + " ORDER BY 1,2,3", [path]).fetchall()
        for sql in (methods, refs)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        source = base / "source"
        source.mkdir()
        samples = list(cases(source))
        out = csv.writer(sys.stdout, lineterminator="\n")
        out.writerow(["engine", "form", "ending", "methods", "calls", "exact"])
        for engine, cmd in references(args).items():
            with indexed(engine, cmd, source, base / engine) as (db, native):
                for name, ending, path, methods, calls in samples:
                    m, c = observations(db, native, path)
                    out.writerow(
                        [
                            engine,
                            name,
                            ending,
                            int(m == methods),
                            int(c == calls),
                            int(m == methods and c == calls),
                        ]
                    )


if __name__ == "__main__":
    main()
