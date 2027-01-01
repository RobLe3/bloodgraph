"""Check static Ruby require and singleton syntax with Ripper, without loading it."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

CONSUMER = """require_relative 'catalog'
def checkout
  Catalog.total(3) + Catalog.total(5)
end
"""
PROVIDER = """module Catalog
  def self.total(value)
    value
  end
end
"""

# Read the selected syntax, not the result of dispatch. Unloaded files
# need not contribute definitions just because they sort first.
PARSER = r"""
trees = ARGV.map { |path| Ripper.sexp(File.read(path)) or abort "parse" }
load, caller = trees[0][1]
abort "loader" unless load[0] == :command && load[1][1] == "require_relative"
file = load[2][1][0][1][1][1] + ".rb"
abort "path" unless File.basename(ARGV[1]) == file
owner = trees[1][1].first
method = owner[2][1].find { |n| n[0] == :defs }
abort "provider" unless owner[0] == :module && method[1][1][1] == "self"
arity = method[4][1][1].size
left, right = caller[3][1].first.values_at(1, 3)
puts JSON.generate([left, right].map do |expr|
  call = expr[1]
  abort "receiver" unless call[0] == :call && call[1][1][1] == owner[1][1][1]
  abort "method" unless call[3][1] == method[3][1] && expr[2][1][1].size == arity
  [caller[1][1], call[3][2][0], file, owner[1][1][1] + "::" + method[3][1], method[3][2][0]]
end)
"""


def check(binary):
    with TemporaryDirectory() as home:
        root = Path(home) / "copy"
        root.mkdir()
        (root / "app.rb").write_text(CONSUMER)
        (root / "catalog.rb").write_text(PROVIDER)
        (root / "aaa.rb").write_text(PROVIDER)
        expected = json.loads(sp.check_output(
            ["ruby", "--disable-gems", "-rripper", "-rjson", "-e", PARSER,
             "--", "app.rb", "catalog.rb"], cwd=root, timeout=10,
        ))
        sp.run([binary, "index", "--json"], cwd=root, capture_output=True,
               env={"HOME": home, "PATH": ""}, check=True, timeout=30)
        with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
            rows = db.execute("""
                SELECT a.q,e.line,b.path,b.q,b.start
                FROM edges e JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
                WHERE e.kind='calls' AND a.path='app.rb'
            """).fetchall()
        print(json.dumps(dict(expected=expected, observed=rows)))
        if len(expected) != 2 or sorted(rows) != sorted(map(tuple, expected)):
            raise SystemExit("Ruby singleton target or multiplicity mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    check(parser.parse_args().bin_dir.resolve() / "bloodgraph")
