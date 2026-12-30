from collections import Counter
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from language_queries import EXTENSIONS, program, summarize
from semantic import source, assess


class Programs(unittest.TestCase):
    def test_scoped_exact_roundtrip(self):
        names = set()
        for ext in EXTENSIONS:
            for group in ("src", "vendor"):
                with self.subTest(ext=ext, group=group), TemporaryDirectory() as work:
                    root = Path(work)
                    data, scope, cases = program(ext, group)
                    self.assertFalse(names & scope.keys())
                    names.update(scope)
                    (root / group).mkdir()
                    (root / group / f"case.{ext}").write_text(data)
                    self.assertEqual(
                        Counter(c["task"] for c in cases),
                        dict(callers=10, callees=9, node=12, query=12),
                    )
                    edges = set()
                    inverse = set()
                    replies = []
                    for c in cases:
                        text = source(c, root)
                        line = data.splitlines()[c["line"] - 1]
                        self.assertTrue(
                            line[c["col"] :].startswith(text.splitlines()[0])
                        )
                        targets = c.get("targets", [])
                        name = ("cases." if ext == "blood" else "") + c["name"]
                        self.assertIn(name, scope)
                        for t in targets:
                            self.assertIn(t, scope)
                            if c["task"] == "callees":
                                edges.add((name, t))
                            else:
                                inverse.add((t, name))
                        answer = "\n".join(
                            f"{c['file']}:1:0  function {target}" for target in targets
                        )
                        if not targets:
                            answer = f"{c['file']}:{c['line']}:{c['col']}  function {name}\n{text}"
                        replies.append(
                            assess(
                                c,
                                dict(content=[dict(type="text", text=answer)]),
                                root,
                                True,
                                scope,
                            )
                        )
                    self.assertEqual(edges, inverse)
                    self.assertEqual(len(edges), 16)
                    cells = list(summarize("bloodgraph", cases, replies))
                    self.assertEqual(sum(r["correct"] for r in cells), 43)
                    with self.assertRaises(ValueError):
                        list(summarize("bloodgraph", cases, replies[:-1]))
                    with self.assertRaises(ValueError):
                        list(summarize("bloodgraph", cases, replies[:-1] + replies[:1]))
