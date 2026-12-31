"""Constrain the public CLI trial to the reviewed manifest."""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from try_codegraph import copy_sources, snapshot


class PublicTrial(unittest.TestCase):
    def test_refuse_an_unknown_manifest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "manifest"):
                snapshot(root)

    def test_only_copy_verified_regular_input(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "in"
            source.mkdir()
            (source / "keep.ts").write_bytes(b"f()")
            (source / "other.ts").write_bytes(b"g()")
            files = {"keep.ts": sha256(b"f()").hexdigest()}
            copy_sources(source, root / "out", files)
            self.assertEqual(list((root / "out").iterdir()), [root / "out/keep.ts"])
            self.assertEqual((root / "out/keep.ts").read_bytes(), b"f()")
            (source / "keep.ts").write_bytes(b"g()")
            with self.assertRaisesRegex(ValueError, "digest"):
                copy_sources(source, root / "damaged", files)
            (source / "sub").symlink_to(source, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "link"):
                copy_sources(
                    source, root / "redirected", {"sub/keep.ts": files["keep.ts"]}
                )
            with self.assertRaisesRegex(ValueError, "path"):
                copy_sources(source, root / "escape", {"../keep.ts": files["keep.ts"]})


if __name__ == "__main__":
    unittest.main()
