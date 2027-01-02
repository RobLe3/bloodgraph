"""No compiler, Git fetch or writes to a developer's build directory."""

from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest


class KernelPin(unittest.TestCase):
    def test_check_does_not_regenerate_or_accept_a_stale_kernel(self):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            scripts = root / "scripts"
            scripts.mkdir()
            for name in ("kernel.py", "embedded_kernel.py"):
                shutil.copyfile(repo / "scripts" / name, scripts / name)
            shutil.copytree(repo / "native/kernel", root / "native/kernel")

            # With no Git on PATH, even an attempted checkout is a test failure.
            def check():
                return subprocess.run(
                    [sys.executable, "-B", "scripts/kernel.py", "--check"],
                    cwd=root,
                    env=dict(os.environ, PATH="", CODEGRAPH_SRC=str(root / "absent")),
                    text=True,
                    capture_output=True,
                    timeout=10,
                )

            missing = check()
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("missing kernel", missing.stderr)
            self.assertFalse((root / ".build").exists())
            marker = root / ".build/codegraph-kernel/.bloodgraph-pin"
            marker.parent.mkdir(parents=True)
            marker.write_text("0" * 64)
            stale = check()
            self.assertNotEqual(stale.returncode, 0)
            self.assertIn("stale kernel", stale.stderr)
            self.assertEqual(marker.read_text(), "0" * 64)
            expected = stale.stderr.split("expected ")[1].split()[0]
            self.assertRegex(expected, r"^[a-f0-9]{64}$")
            marker.write_text(expected)
            self.assertIn("missing kernel sources", check().stderr)
            (marker.parent / "Cargo.toml").touch()
            (marker.parent / "src").mkdir()
            (marker.parent / "src/lib.rs").touch()
            current = check()
            self.assertEqual(current.returncode, 0, current.stderr)
            self.assertEqual(current.stdout.strip(), expected)
            adapter = root / "native/kernel/receivers.rs"
            adapter.write_bytes(adapter.read_bytes() + b"\n")
            self.assertNotEqual(check().returncode, 0)
            self.assertEqual(marker.read_text(), expected)


if __name__ == "__main__":
    unittest.main()
