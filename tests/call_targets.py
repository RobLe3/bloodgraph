"""Check the development compiler diagnostic without executing fixture code."""

import argparse
import json
import sqlite3
import subprocess as sp
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from test_contracts import cli

ROOT = Path(__file__).resolve().parents[1]


def compiler_calls(base, files, caller, lines):
    work = base / "probe"
    work.mkdir()
    for name, src in files.items():
        (work / name).write_text(src)
    manifest = {
        "probe": {
            "files": {f: sha256((work / f).read_bytes()).hexdigest() for f in files}
        }
    }
    (base / "manifest.json").write_text(json.dumps(manifest))
    return json.loads(
        sp.check_output(
            [
                args.node,
                ROOT / "benchmarks/import_sites.cjs",
                args.oracle / "node_modules/typescript/lib/typescript.js",
                base,
                "probe",
                "call-targets",
            ],
            input=json.dumps([[caller, lines]]),
            text=True,
            timeout=10,
        )
    )


class CallTargets(unittest.TestCase):
    def test_contract_versus_implementation_in_captured_calls(self):
        files = {
            "ports.ts": """export interface Output<T> {
  write(value: T): void;
}
export class Stream implements Output<number> {
  write(value: number) {}
}
""",
            "use.ts": """import {Stream, type Output as Channel} from './ports';
function open(port: Channel<number>) {
  function captured() {
    port.write(1);
  }
  function shadow(port: Stream) {
    port.write(2);
  }
  const link: Channel<number> = new Stream();
  function later() {
    link.write(3);
  }
  function unknown(port: any) {
    port.write(4);
  }
  return {captured, shadow, later, unknown};
}
""",
        }
        lines = [
            i
            for i, line in enumerate(files["use.ts"].splitlines(), 1)
            if ".write(" in line
        ]
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            rows = compiler_calls(base, files, "use.ts", lines)
            work = base / "probe"
            self.assertEqual([line for _, line, _ in rows], lines)
            self.assertEqual(
                [target for _, _, target in rows],
                [
                    ["ports.ts", "write", 2],
                    ["ports.ts", "write", 5],
                    ["ports.ts", "write", 2],
                    None,
                ],
            )
            cli(work, "index")
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                actual = db.execute("""SELECT e.line,s.path,s.name,s.start FROM edges e
                    JOIN symbols s ON s.id=e.dst WHERE e.path='use.ts' AND e.kind IN
                    ('calls','callback_calls') ORDER BY e.line""").fetchall()
            self.assertEqual(
                [row for row in actual if row[0] in lines],
                [(line, *target) for _, line, target in rows if target is not None],
            )

    def test_arrow_field_and_anonymous_exclusions(self):
        src = """class A {
  run =
    () => 1;
  static open = () => 2;
  ['hidden'] = () => 3;
  close() {}
}
const a = new A();
a.run();
A.open();
a['hidden']();
a.close();
(() => 4)();
a.missing();
"""
        with TemporaryDirectory() as tmp:
            rows = compiler_calls(
                Path(tmp), {"example.ts": src}, "example.ts", list(range(9, 15))
            )
        self.assertEqual(
            rows,
            [
                ["example.ts", i, t]
                for i, t in enumerate(
                    [
                        ["example.ts", "run", 2],
                        ["example.ts", "open", 4],
                        None,
                        ["example.ts", "close", 6],
                        None,
                        None,
                    ],
                    9,
                )
            ],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    args = parser.parse_args()
    unittest.main(argv=[__file__])
