"""Cleanup is opt-in and limited to disposable Cargo products."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import storage
import trial


class Trial(unittest.TestCase):
    def test_scratch_is_scoped_even_on_failure(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            source = """
from pathlib import Path
import os, sys
tmp = Path(os.environ["BG_SCRATCH"])
assert Path(os.environ["CARGO_TARGET_DIR"]).parent == tmp
(tmp / "unused").write_bytes(b"test")
(Path(os.environ["BG_EVIDENCE"]) / "log").write_text(str(tmp))
sys.exit(int(sys.argv[1]))
"""
            for code in (0, 7):
                self.assertEqual(trial.run(root, [sys.executable, "-c", source, str(code)]), code)
            results = list((root / ".build/trials").glob("run-*/log"))
            self.assertEqual(len(results), 2)
            self.assertTrue(all(not Path(p.read_text()).exists() for p in results))

    def test_low_space_refuses_before_creating_trial_or_starting_child(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            with patch("shutil.disk_usage") as disk, patch.object(trial.subprocess, "run") as child:
                disk.return_value.free = (5 << 30) - 1
                with self.assertRaisesRegex(ValueError, "free space"):
                    trial.run(root, ["ignored"])
                child.assert_not_called()
                self.assertFalse((root / ".build").exists())
                disk.return_value.free = 5 << 30
                child.return_value.returncode = 0
                self.assertEqual(trial.run(root, ["ignored"]), 0)
                child.assert_called_once()

    def test_custom_headroom_rejects_an_oversized_trial(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            with patch("shutil.disk_usage") as disk:
                disk.return_value.free = 8 << 30
                for minimum in (9, 0, -1):
                    with self.assertRaises(ValueError):
                        trial.run(root, ["ignored"], min_free_gib=minimum)
                self.assertFalse((root / ".build").exists())

    def test_redirected_trial_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work).resolve()
            (root / ".build").symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                trial.run(root, [sys.executable, "-c", "pass"])


@unittest.skipUnless(os.name == "posix", "Cargo cache locks require POSIX")
class Storage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.release = self.root / "native/target/release"
        self.release.mkdir(parents=True)
        (self.release.parent / "CACHEDIR.TAG").write_bytes(storage.TAG)
        for name in (".cargo-lock", ".cargo-build-lock", ".cargo-artifact-lock"):
            (self.release / name).touch()

    def sample(self, role="test-bin-bloodgraph-worker", n=6):
        group = "bloodgraph-worker" if "worker" in role else "codegraph-kernel"
        pairs = []
        for i in range(n):
            key = f"{i:016x}"
            folder = self.release / "build" / group / key
            (folder / "fingerprint").mkdir(parents=True)
            out = folder / "out"
            out.mkdir()
            stamp = folder / "fingerprint" / role
            stamp.write_text("fingerprint")
            stamp.with_suffix(".json").write_text('{"rustc":0,"profile":0,"target":0}')
            name = {"bin-bloodgraph-worker": "bloodgraph_worker",
                    "test-bin-bloodgraph-worker": "bloodgraph_worker-" + key,
                    "lib-codegraph_kernel": "libcodegraph_kernel-" + key + ".rlib"}.get(role)
            if not name:
                (folder / "run").mkdir()
                (folder / "run/root-output").write_text(str(out))
                name = "libtree-sitter-swift.a"
            binary = out / name
            binary.write_text(str(i))
            (out / "keep.log").write_text("evidence")
            then = time.time() - (50 - i) * 3600
            for path in [folder, *folder.rglob("*")]:
                os.utime(path, (then, then))
            pairs.append((stamp, binary))
        return pairs

    def test_preview_age_retention_and_repeat(self):
        items = self.sample()
        items[1][1].touch()
        self.assertEqual(storage.prune(self.root, age=72)[0].total(), 0)
        self.assertEqual(storage.prune(self.root)[0].total(), 2)
        self.assertTrue(all(p.exists() for pair in items for p in pair))
        self.assertEqual(storage.prune(self.root, apply=True)[0].total(), 2)
        self.assertFalse(any(p.exists() for i in (0, 2) for p in items[i]))
        self.assertTrue(all(p.exists() for i in (1, 3, 4, 5) for p in items[i]))
        self.assertEqual(storage.prune(self.root, apply=True)[0].total(), 0)
        self.assertTrue(items[0][1].with_name("keep.log").is_file())
        with self.assertRaises(ValueError):
            storage.prune(self.root, apply=True, age=0)

    def test_release_requires_retained_worker_with_verified_bytes(self):
        items = self.sample("bin-bloodgraph-worker")
        vault = self.root / ".build/trial"
        copy = vault / "dist/bloodgraph-worker"
        copy.parent.mkdir(parents=True)
        copy.write_bytes(b"0")
        (vault / "evidence.json").write_text(json.dumps({
            "dist/bloodgraph-worker": hashlib.sha256(b"0").hexdigest(),
            "../other/dist/bloodgraph-worker": hashlib.sha256(b"1").hexdigest()}))
        self.assertEqual(storage.prune(self.root)[0].total(), 1)
        copy.write_bytes(b"mismatch")
        self.assertEqual(storage.prune(self.root, apply=True)[0].total(), 0)
        copy.write_bytes(b"0")
        self.assertEqual(storage.prune(self.root, apply=True)[0].total(), 1)
        self.assertFalse(items[0][1].exists())
        self.assertTrue(items[1][1].exists())
        self.assertEqual(copy.read_bytes(), b"0")

    def test_kernel_objects_must_belong_to_local_cargo_cache(self):
        items = self.sample("run-build-script-build-script-build")
        (items[1][1].parents[1] / "run/root-output").write_text("/other")
        self.assertEqual(storage.prune(self.root, apply=True)[0].total(), 1)
        self.assertFalse(items[0][0].exists())
        self.assertTrue(items[1][1].exists())
        self.assertTrue(items[0][1].with_name("keep.log").is_file())

    def test_redirected_output_and_linked_binaries_are_skipped(self):
        items = self.sample("lib-codegraph_kernel")
        out = items[0][1].parent
        out.rename(self.root / "outside")
        out.symlink_to(self.root / "outside", target_is_directory=True)
        os.link(items[1][1], self.root / "retained")
        self.assertEqual(storage.prune(self.root, apply=True)[0].total(), 0)
        self.assertTrue(all(p.exists() for pair in items for p in pair))

    def test_locked_or_unrecognized_target_is_untouched(self):
        items = self.sample()
        with storage.locked(self.root):
            with self.assertRaises(BlockingIOError):
                storage.prune(self.root, apply=True)
        (self.release.parent / "CACHEDIR.TAG").unlink()
        with self.assertRaises(ValueError):
            storage.prune(self.root, apply=True)
        self.assertTrue(all(p.exists() for pair in items for p in pair))


if __name__ == "__main__":
    unittest.main()
