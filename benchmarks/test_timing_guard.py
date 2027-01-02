from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import unittest

from timing_guard import exclusive


class TimingGuard(unittest.TestCase):
    def test_competing_process_rejected_then_permitted_after_failure(self):
        def probe(root):
            return sp.run(
                [sys.executable, "-B", "-c",
                 "from timing_guard import exclusive; from pathlib import Path; import sys\n"
                 "with exclusive(Path(sys.argv[1])): print('acquired')", str(root)],
                cwd=Path(__file__).parent, capture_output=True, text=True, timeout=10,
            )

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(RuntimeError):
                with exclusive(root):
                    denied = probe(root)
                    self.assertNotEqual(denied.returncode, 0)
                    self.assertIn("cannot reserve exclusive edit timing", denied.stderr)
                    raise RuntimeError("interrupted benchmark")
            allowed = probe(root)
            self.assertEqual(allowed.returncode, 0, allowed.stderr)
            self.assertEqual(allowed.stdout.strip(), "acquired")
