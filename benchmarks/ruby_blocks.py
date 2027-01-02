"""Compare authored Ruby block fixtures with Ripper. Never execute fixture code."""

import argparse
import csv
import json
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from language_cells import indexed
from m1 import ROOT, references
from ruby_appends import observations

# Ripper distinguishes a bare variable read (:var_ref) from a zero-argument
# invocation (:vcall) and an explicit call (:fcall or :call). Keep duplicates.
RIPPER = r"""
def sites(node, calls, reads)
  return unless Array === node
  token = case node[0]
          when :var_ref, :vcall, :fcall then node[1]
          when :call then node[3]
          end
  if token && token[1] == "route"
    (node[0] == :var_ref ? reads : calls) << token[2][0]
  end
  node.each { |child| sites(child, calls, reads) }
end
puts JSON.generate(ARGV.map do |path|
  tree = Ripper.sexp(File.read(path)) or abort "invalid fixture"
  calls, reads = [], []
  sites(tree, calls, reads)
  [calls.sort, reads.sort]
end)
"""


def corpus(root):
    for key, params in [
        ("direct", "route"), ("tuple", "(route, value)"), ("rest", "*route"),
        ("optional", "route = 0"), ("local", "value; route"), ("distinct", "value"),
        ("keyword", "route:"), ("keywords", "**route"), ("proc", "&route"),
    ]:
        path = root / (key + ".rb")
        path.write_text(f"""class Router{key}
  def route; 1; end
  def replay(queue)
    route
    queue.each do |{params}|
      route
      route()
      self.route
      queue.each do |item|
        route
      end
      queue.each {{ |route| if queue then route; route() end }}
      route
    end
    route
  end
end
""")
        yield path


def run(args):
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        src = base / "source"
        src.mkdir()
        files = list(corpus(src))
        oracle = json.loads(sp.check_output(
            ["ruby", "--disable-gems", "-rripper", "-rjson", "-e", RIPPER, "--", *files],
            timeout=10,
        ))
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(["engine", "fixture", "expected_calls", "parameter_reads", "observed_calls", "exact"])
        passed = 0
        for engine, cmd in references(args).items():
            with indexed(engine, cmd, src, base / engine) as (db, native):
                for path, (calls, reads) in zip(files, oracle, strict=True):
                    if not calls or not reads:
                        raise ValueError("missing positive or negative control")
                    # A resolved reference may disappear from CodeGraph's
                    # unresolved_refs. Compare actual method edges on all three.
                    sql = (
                        """SELECT e.line,t.path FROM edges e JOIN symbols t ON e.dst=t.id
                        JOIN symbols s ON s.id=e.src WHERE s.path=? AND t.name='route'
                        AND s.name='replay' AND e.kind='calls'"""
                        if native else
                        """SELECT e.line,t.file_path FROM edges e JOIN nodes t ON e.target=t.id
                        JOIN nodes s ON s.id=e.source WHERE s.file_path=? AND t.name='route'
                        AND s.name='replay' AND e.kind='calls'"""
                    )
                    edges = list(db.execute(sql, [path.name]))
                    actual = sorted(line for line, target in edges)
                    if native:
                        _, refs = observations(db, True, path)
                        raw = sorted(line for owner, name, line in refs
                                     if owner == "replay" and name == "route")
                        if raw != actual:
                            raise ValueError("raw call sites differ from graph")
                    exact = calls == actual and all(target == path.name for _, target in edges)
                    writer.writerow([engine, path.stem, len(calls), len(reads),
                                     len(actual), int(exact)])
                    passed += int(native and exact)
        if args.strict and passed != len(files):
            sys.exit("Ruby block parameter regression")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--strict", action="store_true")
    run(parser.parse_args())
