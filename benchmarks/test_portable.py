"""Portable controls run offline without any installed navigation tools."""
import subprocess as sp
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from portable import pack


class ExternalBenchmark(unittest.TestCase):
    def launch(self, directory, entry, *args):
        return sp.run(
            [sys.executable, "-I", "-B", entry, *args],
            cwd=directory, text=True, capture_output=True, timeout=30,
        )

    def test_published_bytes_match_repository_sources_and_checksum(self):
        with ZipFile(pack.ARCHIVE) as archive:
            quick = archive.read(pack.QUICK)
        expected = pack.package(pack.members(pack.ROOT, quick))
        self.assertEqual(pack.digest(expected), pack.digest(pack.ARCHIVE.read_bytes()))
        self.assertEqual(
            pack.ARCHIVE.with_suffix(".zip.sha256").read_bytes(),
            f"{pack.digest(expected)}  {pack.ARCHIVE.name}\n".encode(),
        )
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            pack.members(pack.ROOT, quick + b"changed")

    def test_standalone_verification_and_modified_scorer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "external kit"
            direct = self.launch(tmp, pack.ARCHIVE, "verify")
            self.assertEqual(direct.returncode, 0, direct.stderr)
            with ZipFile(pack.ARCHIVE) as archive:
                archive.extractall(root)
            directory = self.launch(tmp, root, "verify")
            self.assertEqual(directory.returncode, 0, directory.stderr)
            self.assertEqual(directory.stdout, direct.stdout)
            (root / "benchmarks/score.py").write_text("# stale scorer\n")
            changed = self.launch(tmp, root, "verify")
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn("kit file mismatch: benchmarks/score.py", changed.stderr)

    def test_never_overwrite_an_existing_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "run.json"
            marker.write_text("keep")
            result = self.launch(tmp, pack.ARCHIVE, "fresh", "--source", tmp,
                                 "--bin-dir", tmp, "--out", tmp)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("choose a new --out", result.stderr)
            self.assertEqual(marker.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
