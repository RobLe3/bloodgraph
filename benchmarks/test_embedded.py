from contextlib import closing
import json
import os
import sqlite3
import subprocess as sp
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

from embedded import WRAPS, ROOT, check, sample


class HostDocuments(unittest.TestCase):
    def test_projected_ranges_and_source(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()

            def ask(*args):
                return json.loads(
                    sp.check_output(
                        [ROOT / "dist/bloodgraph", *args, "--json"],
                        env=dict(os.environ, PATH=""),
                        cwd=root,
                        timeout=20,
                    )
                )

            records = [
                sample(key, style)
                for key in WRAPS
                for style in ("block", "block_crlf", "inline", "inline_crlf")
            ]
            for file, text, _, _ in records:
                (root / file).write_bytes(text.encode())
            self.assertEqual(ask("index")["incomplete"], 0)
            with closing(sqlite3.connect(root / ".bloodgraph/index.sqlite")) as db:
                for record in records:
                    with self.subTest(case=record[0]):
                        self.assertEqual(
                            check(db, True, record),
                            dict(found=2, spans=2, edge=1, extra=0, exact=1),
                        )
                        for name, expected in record[2].items():
                            rows = ask("node", name)
                            self.assertEqual(
                                [(x["path"], x["body"]) for x in rows],
                                [(record[0], expected)],
                            )
            # Only physical row one of a script part inherits the opener's column.
            body = "function wrap(){\r\n  return 3\r\n}"
            (root / "more.vue").write_bytes(
                ("<script>/*💡*/" + body + "</script>").encode()
            )
            (root / "extra.razor").write_text(
                "@* @code { int NotCode(){return 2;} } *@\n@code { int Shown(){return 3;} }"
            )
            ask("sync")
            self.assertEqual(ask("node", "wrap")[0]["body"], body)
            self.assertFalse(ask("node", "NotCode"))
            self.assertEqual(ask("node", "Shown")[0]["body"], "int Shown(){return 3;}")
            shifted = "function changed(){ return 4; }"
            (root / "more.vue").write_text("<script lang='ts'>" + shifted + "</script>")
            ask("sync")
            self.assertEqual(ask("node", "changed")[0]["body"], shifted)
            self.assertFalse(ask("node", "wrap"))
