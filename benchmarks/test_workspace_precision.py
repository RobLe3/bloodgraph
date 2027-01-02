"""Small multiset checks, independent of the optional local compiler snapshot."""

from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "requires Node for the JS comparator")
class WorkspacePrecision(unittest.TestCase):
    def test_duplicates_columns_and_unknown_targets(self):
        subprocess.run(
            [
                "node",
                "-e",
                """
const assert = require("node:assert/strict");
const {compare, splitAdded} = require("./workspace_precision.cjs");
const a = ["src/lib.ts", "box", 5, 7, "function", null];
const b = ["src/lib.ts", "box", 5, 17, "function", null];
const rows = [[null, a], [null, a]];
assert.deepEqual(splitAdded(rows, rows.slice(0,1)), {added: [rows[1]], retained: [rows[0]]});
assert.throws(() => splitAdded(rows.slice(0,1), rows), /disappeared/);
const v = compare(rows, [{target:a}, {target:b}, {unresolved:"missing-signature"}]);
assert.deepEqual(v, {unsupported:[a], compilerOnly:[b]});
const w = compare(rows, [{target:a}, {target:a}, {external:"Array.map"}]);
assert.deepEqual(w, {unsupported:[], compilerOnly:[]});
""",
            ],
            check=True,
            cwd=Path(__file__).parent,
            timeout=10,
        )
