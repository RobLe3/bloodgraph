"""No withheld questions or project sources are read in this test."""

import json
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from freeze import QUOTAS
from load_score import analyze
import refresh
from test_partition import synthetic


class Refresh(unittest.TestCase):
    def test_scoped_sources(self):
        for name in ("packages/vite/src/main.ts", "packages/vite/src/main.tsx"):
            self.assertTrue(refresh.eligible("vite", Path(name)))
        for name in (
            "packages/other/src/main.ts",
            "packages/vite/src/__tests__/one.ts",
            "packages/vite/src/one.spec.tsx",
            "packages/vite/src/main.d.ts",
            "packages/vite/src/../../main.ts",
            "packages/vite/src/vendor/main.ts",
        ):
            self.assertFalse(refresh.eligible("vite", Path(name)))
        self.assertTrue(refresh.eligible("ky", Path("source/main.ts")))
        self.assertFalse(refresh.eligible("ky", Path("tests/main.ts")))

    def test_tamper_and_symlink(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = {}
            for name in refresh.COUNTS:
                base = root / name
                base.mkdir()
                (base / "example.ts").write_text("export {}")
                manifest[name] = {"files": refresh.hashes(base)}
            raw = json.dumps(manifest).encode()
            (root / "manifest.json").write_bytes(raw)
            with self.assertRaises(ValueError):
                refresh.verify(root)
            with patch.object(refresh, "MANIFEST", sha256(raw).hexdigest()):
                refresh.verify(root)
                path = root / "core/example.ts"
                path.write_text("changed")
                with self.assertRaises(ValueError):
                    refresh.verify(root)
                path.unlink()
                path.symlink_to(root / "vite/example.ts")
                with self.assertRaises(ValueError):
                    refresh.verify(root)

    def test_do_not_mix_experiments(self):
        rows, raw = synthetic()
        rows[0]["manifest"] = refresh.MANIFEST
        with self.assertRaises(ValueError):
            analyze(rows, raw, partition="holdout")
        projects = json.loads(raw)["projects"]
        names = dict(zip(QUOTAS, refresh.COUNTS, strict=True))
        raw = json.dumps(
            dict(
                projects={names[k]: v for k, v in projects.items()},
                manifest=refresh.MANIFEST,
            )
        ).encode()
        rows[0]["holdout"] = sha256(raw).hexdigest()
        for row in rows[1:]:
            row["project"] = names[row["project"]]
        cells = analyze(rows, raw, partition="holdout")["cells"]
        self.assertEqual(sum(r["n"] for r in cells), 6000)
