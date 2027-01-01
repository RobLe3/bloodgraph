"""Check class paths and singleton calls with Ripper. Never load the Ruby file."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory

SOURCE = """module Transport
  module Wire
  end
end
class Transport::Wire::Packet
end
class SpecialPacket < Transport::Wire::Packet
end
module Service
  class Worker
    def self.start; end
  end
  def self.run
    Worker.start
  end
end
module Other
  class Worker
    def self.start; end
  end
end
"""

PARSER = r"""
def path(n)
  case n.first
  when :const_path_ref then path(n[1]) + "::" + path(n[2])
  when :const_ref, :var_ref then path(n[1])
  when :@const then n[1]
  else abort "unexpected path"
  end
end
def singleton(body)
  method = body[1].find { |n| n[0] == :defs }
  abort "singleton" unless method[1][1][1] == "self" && method[4][1..-1].all?(&:nil?)
  method
end
tree = Ripper.sexp(STDIN.read) or abort "parse"
_, base, child, outer, decoy = tree[1]
abort "base" unless path(child[2]) == path(base[1])
decl = outer[2][1].find { |n| n[0] == :class }
other = decoy[2][1].find { |n| n[0] == :class }
abort "decoy" unless path(decl[1]) == path(other[1]) && path(outer[1]) != path(decoy[1])
caller = singleton(outer[2])
callee = singleton(decl[3])
call = caller[5][1].first
abort "call" unless call[0] == :call && call[3][1] == callee[3][1] && path(call[1]) == path(decl[1])
owner = path(outer[1]) + "::"
source = owner + caller[3][1]
target = owner + path(call[1])
puts JSON.generate([
  [path(child[1]), "extends", path(base[1]), child[2][2][2][0]],
  [source, "references", target, call[1][1][2][0]],
  [source, "calls", target + "::" + callee[3][1], call[3][2][0]]
])
"""


def check(binary):
    with TemporaryDirectory() as home:
        root = Path(home) / "copy"
        root.mkdir()
        (root / "classes.rb").write_text(SOURCE)
        expected = json.loads(sp.check_output(
            ["ruby", "--disable-gems", "-rripper", "-rjson", "-e", PARSER],
            input=SOURCE, text=True, cwd=root, timeout=10,
        ))
        sp.run([binary, "index", "--json"], cwd=root, capture_output=True,
               env={"HOME": home, "PATH": ""}, check=True, timeout=30)
        with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
            rows = db.execute("""
                SELECT a.q,e.kind,b.q,e.line FROM edges e
                JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
                WHERE e.kind!='contains'
            """).fetchall()
        print(json.dumps(dict(expected=expected, observed=rows)))
        if len(expected) != 3 or sorted(rows) != sorted(map(tuple, expected)):
            raise SystemExit("Ruby class relationship mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", required=True, type=Path)
    check(parser.parse_args().bin_dir.resolve() / "bloodgraph")
