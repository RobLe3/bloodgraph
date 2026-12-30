"""Check the development compiler diagnostic without executing fixture code."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CallTargets(unittest.TestCase):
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
            base = Path(tmp)
            (base / "probe").mkdir()
            (base / "probe/example.ts").write_text(src)
            manifest = {
                "probe": {"files": {"example.ts": sha256(src.encode()).hexdigest()}}
            }
            (base / "manifest.json").write_text(json.dumps(manifest))
            rows = json.loads(
                sp.check_output(
                    [
                        args.node,
                        ROOT / "benchmarks/import_sites.cjs",
                        args.oracle / "node_modules/typescript/lib/typescript.js",
                        base,
                        "probe",
                        "call-targets",
                    ],
                    input=json.dumps([["example.ts", list(range(9, 15))]]),
                    text=True,
                    timeout=10,
                )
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
