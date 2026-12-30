"""Approved client reads are bound to one exact, independently selected focus."""

from dataclasses import replace
from itertools import count
from pathlib import Path
import os
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import unittest

from coexist import BG, client

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from focus import Focus, Unavailable, resume  # noqa: E402


class CooperativeFocus(unittest.TestCase):
    def test_denial_precedes_transport(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            focus = Focus(root, "a.ts", 1, "sample")

            def forbidden(*args):
                self.fail("unexpected request")

            for invalid in [
                replace(focus, project=root.parent),
                replace(focus, file="../other.ts"),
                replace(focus, file="./a.ts"),
                replace(focus, line=0),
                replace(focus, symbol="x\ny"),
            ]:
                with self.assertRaises((ValueError, PermissionError)):
                    resume(invalid, root=root, approve=forbidden, call=forbidden)
            for approval in (False, None, "yes", 1):
                with self.assertRaises(PermissionError):
                    resume(focus, root=root, approve=lambda _: approval, call=forbidden)

    def test_reject_changed_identity_and_partial_evidence(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            focus = Focus(root, "a.ts", 1, "sample")
            (root / "a.ts").touch()
            header = "a.ts:1:0  method A::sample"
            for actual in [
                header.replace("A::", "B::") + "\nbody",
                header.replace("a.ts", "b.ts") + "\nbody",
                header + "\nbody\n[truncated]",
                header + "\nbody\n[1 matches omitted]",
                header,
            ]:

                def call(tool, args):
                    text = actual if args["includeCode"] else header
                    return dict(content=[dict(type="text", text=text)])

                with self.assertRaises(Unavailable):
                    resume(focus, root=root, approve=lambda _: True, call=call)

    def test_change_during_approved_read(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            focus = Focus(root, "a.ts", 1, "sample")
            path = root / focus.file
            header = "a.ts:1:0  function sample"
            original = "function sample(){return 123}"
            replacement = original.replace("123", "456")
            for phase in ("before_code", "during_code", "stable"):
                with self.subTest(phase=phase):
                    path.write_text(original)
                    requests = []

                    def call(tool, args):
                        code = args["includeCode"]
                        requests.append(code)
                        if phase == ("during_code" if code else "before_code"):
                            # Equal-size, different inode. Restore the reported mtime.
                            old = path.stat()
                            incoming = root / "incoming"
                            incoming.write_text(replacement)
                            os.utime(incoming, ns=(old.st_atime_ns, old.st_mtime_ns))
                            incoming.replace(path)
                        text = header + ("\n" + original if code else "")
                        return dict(content=[dict(type="text", text=text)])

                    def read():
                        return resume(
                            focus, root=root, approve=lambda _: True, call=call
                        )

                    if phase == "stable":
                        self.assertEqual(read(), header + "\n" + original)
                    else:
                        with self.assertRaises(Unavailable):
                            read()
                    self.assertEqual(
                        requests, [False] if phase == "before_code" else [False, True]
                    )

    def test_reconnect_edit_and_ambiguity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            focus = Focus(root, "source.ts", 1, "sample")
            source = root / focus.file
            source.write_text(
                "export function sample(){return 123}\nclass A {run(){}} class B {run(){}}\n"
            )
            env = dict(os.environ, PATH="", CODEGRAPH_MCP_TOOLS="explore,node")

            def build(op):
                sp.run([BG, op], cwd=root, env=env, check=True, capture_output=True)

            build("index")
            args = [BG, "serve", "--mcp", "--compat", "codegraph"]
            approvals = []
            requests = []
            ids = count(3)

            def approve(value):
                approvals.append(value)
                return True

            def call(tool, params):
                requests.append(params["includeCode"])
                return send("tools/call", dict(name=tool, arguments=params), next(ids))

            def read(f=focus):
                return resume(f, root=root, approve=approve, call=call)

            with client(args, root, env) as send:
                with self.assertRaises(Unavailable):
                    read(replace(focus, line=2, symbol="run"))
                self.assertEqual(requests, [False])
                self.assertIn("return 123", read())
                self.assertIn("return 123", read())
                self.assertEqual(requests, [False, False, True, False, True])
                self.assertEqual(approvals[1:], [focus, focus])
                source.write_text("export function sample(){return 456}\n")
                with self.assertRaises(Unavailable):
                    read()
                build("sync")
            with client(args, root, env) as send:
                self.assertIn("return 456", read())
                source.write_text("\nexport function sample(){return 456}\n")
                build("sync")
                with self.assertRaises(Unavailable):
                    read()
                self.assertFalse(requests[-1])


if __name__ == "__main__":
    unittest.main()
