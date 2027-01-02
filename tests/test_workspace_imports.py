"""Package ownership comes from explicit workspace metadata, never a basename."""

import json
from pathlib import Path
import tempfile
import unittest

from test_contracts import canonical, cli


class WorkspaceImports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.put("pnpm-workspace.yaml", "packages:\n  - packages/*\n")
        self.put(
            "packages/tsconfig.base.json",
            {
                "compilerOptions": {
                    "moduleResolution": "bundler",
                    "customConditions": ["local-source"],
                }
            },
        )
        self.put("packages/app/tsconfig.json", {"extends": "../tsconfig.base.json"})
        self.put(
            "packages/app/package.json",
            {"name": "demo", "dependencies": {"@demo/math": "workspace:*"}},
        )
        self.package("./src/index.ts")
        self.put(
            "packages/app/src/a.ts",
            'import { draw as go } from "@demo/math"; export function f(){ return go(); }',
        )
        self.put(
            "packages/app/src/b.ts",
            'import type { draw } from "@demo/math"; export function g(){ return draw(); }',
        )
        self.put("packages/math/src/index.ts", 'export * from "./helpers";')
        self.put("packages/math/src/helpers.ts", "export function draw(){return 1;}")
        self.put("packages/math/src/alt.ts", "export function draw(){return 2;}")

    def put(self, rel, data):
        file = self.root / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(data if isinstance(data, str) else json.dumps(data))

    def package(self, entry):
        self.put(
            "packages/math/package.json",
            {
                "name": "@demo/math",
                "exports": {".": {"local-source": entry, "default": "./dist/index.js"}},
            },
        )

    def check(self, target):
        graph = canonical(self.root)
        nodes = {row[0]: row[1:4] for row in graph["symbols"]}
        calls = [
            (nodes[src][2], nodes[dst][0])
            for _, src, dst, kind, *_ in graph["edges"]
            if kind == "calls"
        ]
        self.assertEqual(
            calls, [] if target is None else [("f", "packages/math/src/" + target)]
        )
        cli(self.root, "index")
        self.assertEqual(graph, canonical(self.root))

    def test_status_changes_detects_metadata_only_retargeting(self):
        cli(self.root, "index")
        initial = canonical(self.root)
        self.assertFalse(cli(self.root, "status", "--changes")["resolutionChanged"])
        self.package("./src/alt.ts")
        report = cli(self.root, "status", "--changes")
        self.assertEqual(report["pendingChanges"], dict(added=0, modified=0, removed=0))
        self.assertTrue(report["resolutionChanged"])
        self.assertEqual(initial, canonical(self.root))
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "status", "--changes")["resolutionChanged"])
        self.check("alt.ts")

    def test_explicit_and_replaced(self):
        cli(self.root, "index")
        self.check("helpers.ts")
        self.package("./src/alt.ts")
        cli(self.root, "sync")
        self.check("alt.ts")
        self.put("packages/math/src/alt.ts", "export function other(){}")
        cli(self.root, "sync")
        self.check(None)
        self.package("./src/index.ts")
        cli(self.root, "sync")
        self.check("helpers.ts")
        (self.root / "pnpm-workspace.yaml").unlink()
        cli(self.root, "sync")
        self.check(None)

    def test_invalid_metadata_and_declaration_targets(self):
        cli(self.root, "index")
        (self.root / "packages/math/package.json").write_bytes(b"\xff")
        cli(self.root, "sync")
        self.check(None)
        for suffix in ("ts", "mts", "cts"):
            self.put(
                "packages/math/src/stub.d." + suffix,
                "export declare function draw():number;",
            )
            self.package("./src/stub.d." + suffix)
            cli(self.root, "sync")
            self.check(None)

    def test_no_guessing(self):
        cli(self.root, "index")
        self.check("helpers.ts")
        for path, body in [
            ("packages/tsconfig.base.json", True),
            (
                "packages/app/tsconfig.json",
                {
                    "extends": "../tsconfig.base.json",
                    "compilerOptions": {"customConditions": ["other"]},
                },
            ),
            (
                "packages/app/tsconfig.json",
                {
                    "extends": "../tsconfig.base.json",
                    "compilerOptions": {"resolvePackageJsonExports": False},
                },
            ),
            (
                "packages/app/package.json",
                {
                    "dependencies": {"@demo/math": "workspace:*"},
                    "devDependencies": {"@demo/math": "^1"},
                },
            ),
            (
                "pnpm-workspace.yaml",
                "packages:\n  - packages/*\n  - '!packages/math'\n",
            ),
            ("packages/duplicate/package.json", {"name": "@demo/math"}),
            ("packages/app/package.json", {"dependencies": {"@demo/math": "^1"}}),
            (
                "packages/app/tsconfig.json",
                {"compilerOptions": {"paths": {"@demo/math": ["wrong"]}}},
            ),
            (
                "packages/math/package.json",
                {
                    "name": "@demo/math",
                    "exports": {
                        ".": {
                            "default": "./src/alt.ts",
                            "local-source": "./src/index.ts",
                        }
                    },
                },
            ),
            ("packages/app/src/tsconfig.json", {}),
            (
                "packages/math/package.json",
                {
                    "name": "@demo/math",
                    "exports": {".": {"local-source": "./../math/src/index.ts"}},
                },
            ),
        ]:
            with self.subTest(path=path):
                file = self.root / path
                old = file.read_text() if file.exists() else None
                self.put(path, body)
                cli(self.root, "sync")
                self.check(None)
                if old is None:
                    file.unlink()
                else:
                    file.write_text(old)
                cli(self.root, "sync")
                self.check("helpers.ts")


if __name__ == "__main__":
    unittest.main()
