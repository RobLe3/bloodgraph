"""Use Ruby's parser to check method scope around quoted appends and heredocs."""

import argparse
import csv
import json
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from language_cells import indexed
from m1 import ROOT, references


# Only the authored examples below go to Ripper. Never execute indexed code.
RIPPER = r"""
def visit(node, owner, methods, calls)
  return unless Array === node
  if node.first == :def
    owner = node[1][1]
    methods << [owner, node[1][2][0]]
  elsif [:fcall, :command].include?(node.first)
    calls << [owner, node[1][1], node[1][2][0]]
  end
  node.each { |child| visit(child, owner, methods, calls) }
end

puts JSON.generate(ARGV.map do |path|
  source = File.read(path)
  tree = Ripper.sexp(source) or raise "invalid test source"
  methods, calls = [], []
  visit(tree, nil, methods, calls)
  heredocs = Ripper.lex(source).count { |token| token[1] == :on_heredoc_beg }
  [methods.sort, calls.sort, heredocs]
end)
"""


def corpus(tree):
    cases = {
        "spaced": 'buffer << "rest"',
        "double": 'buffer <<"rest"',
        "single": "buffer <<'rest'",
        "two": 'buffer <<"one"\n    buffer <<"two"',
        "tab": 'buffer\t<<"rest"',
        "interpolation": 'buffer <<"ä#{render()}"',
        "mixed": 'buffer <<"line"\n    puts <<"TEXT"\ndef fiction; hide(); end\nTEXT',
        "heredoc": 'puts <<"MESSAGE"\ndef phantom; nothing(); end\nMESSAGE',
        "indented": "puts <<~'TEXT'\n      def fake; lost(); end\n    TEXT",
    }
    for key, body in cases.items():
        doc = key in ("mixed", "heredoc", "indented")
        for ending, sep in (("lf", "\n"), ("crlf", "\r\n")):
            path = tree / f"{key}_{ending}.rb"
            source = f"""class Journal{key}{ending}
  def collect
    buffer = ""
    {body}
    ship()
  end
  def finish
    flush()
  end
end
"""
            path.write_bytes(source.replace("\n", sep).encode())
            yield path, key, ending, int(doc)


def oracle(cases):
    raw = sp.check_output(
        [
            "ruby",
            "--disable-gems",
            "-rripper",
            "-rjson",
            "-e",
            RIPPER,
            "--",
            *(item[0] for item in cases),
        ],
        timeout=15,
    )
    expected = json.loads(raw)
    for (_, _, _, count), (methods, calls, docs) in zip(cases, expected, strict=True):
        if (
            count != docs
            or {m[0] for m in methods} != {"collect", "finish"}
            or not {"flush", "ship"}.issubset(c[1] for c in calls)
        ):
            raise ValueError("unexpected Ruby parser result")
    return expected


def observations(db, native, path):
    methods, calls = (
        (
            "SELECT name,start FROM symbols WHERE path=? AND kind='method'",
            """SELECT s.name,r.name,r.line FROM refs r LEFT JOIN symbols s ON s.id=r.src
            WHERE r.path=? AND r.kind='calls'""",
        )
        if native
        else (
            "SELECT name,start_line FROM nodes WHERE file_path=? AND kind='method'",
            """SELECT n.name,r.reference_name,r.line FROM unresolved_refs r
            LEFT JOIN nodes n ON n.id=r.from_node_id
            WHERE r.file_path=? AND r.reference_kind='calls'""",
        )
    )
    return tuple(
        [list(r) for r in db.execute(sql + " ORDER BY " + order, [path.name])]
        for sql, order in ((methods, "1,2"), (calls, "1,2,3"))
    )


def run(args):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        src = base / "source"
        src.mkdir()
        cases = list(corpus(src))
        wanted = oracle(cases)
        out = csv.writer(sys.stdout, lineterminator="\n")
        out.writerow(
            ["engine", "form", "ending", "methods", "calls", "diagnostic", "exact"]
        )
        passed = 0
        for engine, cmd in references(args).items():
            with indexed(engine, cmd, src, base / engine, diagnose=True) as (
                db,
                native,
            ):
                errors = dict(
                    db.execute(
                        "SELECT path,error FROM files"
                        if native
                        else "SELECT path,errors FROM files"
                    )
                )
                if set(errors) != {case[0].name for case in cases}:
                    raise ValueError("unexpected indexed files")
                for (path, key, ending, _), (methods, calls, _) in zip(
                    cases, wanted, strict=True
                ):
                    m, c = observations(db, native, path)
                    diagnostic = errors[path.name] not in ("", "[]", None)
                    exact = m == methods and c == calls and not diagnostic
                    passed += int(native and exact)
                    out.writerow(
                        [
                            engine,
                            key,
                            ending,
                            int(m == methods),
                            int(c == calls),
                            int(diagnostic),
                            int(exact),
                        ]
                    )
        if args.strict and (passed != len(cases) or len(cases) != 18):
            sys.exit(f"Ruby scope incomplete: {passed}/18")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--strict", action="store_true", help="require all 18 native controls"
    )
    run(parser.parse_args())
