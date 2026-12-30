"""Live, disposable two-project handoff and rollback. Never connect to a user's clients."""

import argparse
from contextlib import ExitStack, closing
from itertools import count
import json
import os
from pathlib import Path
import sqlite3
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import unittest

from coexist import BG, client
from continuity import Focus, TOOLS, body, request_node, resume, Unavailable

sys.path.insert(0, str(BG.parents[1] / "scripts"))
from parity import BASE, RELEASE  # noqa: E402
from snapshot import export  # noqa: E402

PRODUCERS = {}


class Handoff(unittest.TestCase):
    def exercise(self, command, revision):
        with TemporaryDirectory() as tmp, ExitStack() as owners:
            base = Path(tmp).resolve()
            companions = [BG, "serve", "--mcp", "--compat", "codegraph"]
            ids = count(10)
            projects = []
            for n in (1113, 7722):
                root = base / f"workspace-{n}"
                home = base / f"home-{n}"
                root.mkdir()
                home.mkdir()
                env = dict(
                    os.environ,
                    HOME=str(home),
                    CODEGRAPH_TELEMETRY="0",
                    CODEGRAPH_NO_DAEMON="1",
                    CODEGRAPH_MCP_TOOLS=TOOLS,
                    CODEGRAPH_NO_UPDATE_CHECK="1",
                )
                focus = Focus(root, "same.ts", 2, "resumeHere")
                source = root / focus.file
                source.write_text(
                    f"// test only\nexport function resumeHere() {{ return {n} }}\n"
                )
                sp.run(
                    [*command, "init", "--local-only", "-y", "."],
                    cwd=root,
                    env=env,
                    capture_output=True,
                    check=True,
                    timeout=60,
                )
                original = owners.enter_context(
                    client(
                        [
                            *command,
                            "serve",
                            "--mcp",
                            "--no-watch",
                            "--no-telemetry",
                            "--path",
                            str(root),
                        ],
                        root,
                        env,
                    )
                )
                self.assertIn(
                    f"return {n}", body(request_node(original, focus, next(ids)))
                )
                # This harness owns the project and grants a read-only connection.
                # No caller supplies a path to an existing project or server.
                database = root / ".codegraph/codegraph.db"
                snapshot = base / f"fixture-{n}.sqlite"
                with closing(
                    sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
                ) as db:
                    export(db, root, revision, snapshot)
                local = dict(env, PATH="")
                sp.run(
                    [BG, "import-codegraph", snapshot],
                    cwd=root,
                    env=local,
                    timeout=30,
                    capture_output=True,
                    check=True,
                )
                projects.append((focus, n, original, local))

            roots = {}

            def attach(stack, focus, env):
                peer = stack.enter_context(client(companions, focus.project, env))
                roots[peer] = focus.project
                return peer

            def transfer(peer, focus, approved):
                transcript = []

                def call(tool, params):
                    transcript.append(params["includeCode"])
                    return peer(
                        "tools/call", dict(name=tool, arguments=params), next(ids)
                    )

                try:
                    evidence = resume(
                        focus,
                        root=roots[peer],
                        approve=lambda target: approved and target == focus,
                        call=call,
                    )
                    self.assertEqual(transcript, [False, True])
                    return evidence
                finally:
                    if not approved or roots[peer] != focus.project:
                        self.assertEqual(transcript, [])

            with ExitStack() as stack:
                peers = [attach(stack, f, env) for f, _, _, env in projects]
                for i, (focus, n, original, env) in enumerate(projects):
                    other, marker, _, _ = projects[1 - i]
                    peer = peers[i]
                    with self.assertRaises(PermissionError):
                        transfer(peer, focus, False)
                    refused = request_node(peer, other, next(ids))
                    self.assertTrue(refused.get("isError"))
                    self.assertNotIn(str(marker), json.dumps(refused))
                    with self.assertRaises(PermissionError):
                        transfer(peer, other, True)
                    # New host after simulated compaction: retain only the user's
                    # explicit focus. Both existing and new clients need source.
                    for _ in range(2):
                        answer = transfer(peer, focus, True)
                        self.assertIn(f"return {n}", answer)
                        self.assertNotIn(str(marker), answer)
                    with ExitStack() as extra:
                        another = attach(extra, focus, env)
                        self.assertIn(f"return {n}", transfer(another, focus, True))
                    self.assertEqual(original("ping", {}, next(ids)), {})

                focus, n, original, env = projects[0]
                source = focus.project / focus.file
                before = source.read_bytes()
                try:
                    source.write_bytes(before.replace(str(n).encode(), b"4406"))
                    with self.assertRaises(Unavailable):
                        transfer(peers[0], focus, True)
                    sp.run(
                        [BG, "sync"],
                        cwd=focus.project,
                        env=env,
                        capture_output=True,
                        timeout=30,
                        check=True,
                    )
                    self.assertIn("return 4406", transfer(peers[0], focus, True))
                    unchanged, other_n, _, _ = projects[1]
                    self.assertIn(
                        f"return {other_n}", transfer(peers[1], unchanged, True)
                    )
                finally:
                    source.write_bytes(before)

            for focus, n, original, env in projects:
                self.assertEqual(original("ping", {}, next(ids)), {})
                self.assertIn(
                    f"return {n}", body(request_node(original, focus, next(ids)))
                )
                with ExitStack() as restart:
                    reconnected = attach(restart, focus, env)
                    if focus == projects[0][0]:
                        with self.assertRaises(Unavailable):
                            transfer(reconnected, focus, True)
                        sp.run(
                            [BG, "sync"],
                            cwd=focus.project,
                            env=env,
                            capture_output=True,
                            timeout=30,
                            check=True,
                        )
                    self.assertIn(f"return {n}", transfer(reconnected, focus, True))

    def test_isolation(self):
        for label, (cmd, revision) in PRODUCERS.items():
            with self.subTest(producer=label):
                self.exercise(cmd, revision)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=BG.parents[1] / ".build/oracle")
    args = parser.parse_args()
    PRODUCERS.update(
        release=(["codegraph"], RELEASE),
        development=(
            [args.node, args.oracle.resolve() / "dist/bin/codegraph.js"],
            BASE,
        ),
    )
    unittest.main(argv=[sys.argv[0]])
