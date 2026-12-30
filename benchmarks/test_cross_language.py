import unittest
from collections import defaultdict
from unittest.mock import patch

from cross_language import foreign_sources, inspect_graph, PREFIX, redirects


class ProbeControls(unittest.TestCase):
    def test_inventory_requires_both_references_and_stable_caller(self):
        src, dst = "start.ts", "remote.swift"
        route, foreign = ("TS", ".ts"), ("Swift", ".swift")
        files = {PREFIX + src: route, PREFIX + dst: foreign}
        graphs = {}
        for label in ("release", "development", "bloodgraph"):
            graph = defaultdict(set)
            graph[route, "declarations"].add(
                ("a", "function", "start", "start", PREFIX + src, 1, 1, 0)
            )
            graph[foreign, "declarations"].add(
                ("b", "method", "run", "run", PREFIX + dst, 2, 2, 0)
            )
            if label != "bloodgraph":
                graph[route, "calls"].add(("a", "b", "calls"))
            graphs[label] = graph
        probe = (dst, 2, "run", "other", ("method", "run", "other"), 1, [(src, 1)])
        with (
            patch("cross_language.PROBES", [probe]),
            patch("cross_language.EXTENDED", []),
        ):
            self.assertEqual(foreign_sources(files, graphs), {(PREFIX + src, 1): "a"})
            graphs["release"][route, "calls"].clear()
            with self.assertRaisesRegex(ValueError, "inventory"):
                foreign_sources(files, graphs)

    def test_require_exact_target_and_same_file_positive(self):
        def node(key, kind, name, path, line):
            return key, kind, name, name, PREFIX + path, line, line, 0

        caller = "broken-template.cfm"
        other = "torture.liquid"
        paths = {PREFIX + caller, PREFIX + other}
        graph = {
            ("fixture", "files"): set(paths),
            ("fixture", "declarations"): {
                node("a", "file", "file", caller, 1),
                node("b", "function", "pageHelper", caller, 6),
                node("c", "component", "header", other, 12),
                node("d", "component", "footer", other, 12),
                node("e", "import", "header", other, 12),
            },
            ("fixture", "calls"): {("a", "b", "calls"), ("a", "c", "calls")},
        }
        changed = graph.copy()
        changed["fixture", "calls"] = {("a", "d", "calls")}
        self.assertEqual(
            redirects(graph, changed, "a", (other, 12, "component", "header")),
            {
                "new_targets": "torture.liquid:12:component:footer",
                "other_removed": "broken-template.cfm:6:function:pageHelper",
            },
        )
        with self.assertRaisesRegex(ValueError, "caller changed"):
            inspect_graph(paths, graph, {(PREFIX + caller, 1): "b"})
        hit = inspect_graph(paths, graph)
        self.assertEqual(hit(caller, 1, other, 12, "component", "header"), 1)
        self.assertEqual(hit(caller, 1, other, 12, "component", "footer"), 0)
        self.assertEqual(hit(caller, 1, other, 12, "import", "header"), 0)
        with self.assertRaises(ValueError):
            hit(caller, 1, other, 12)
        with self.assertRaises(ValueError):
            hit(caller, 1, other, 12, "component", "missing")
        with self.assertRaises(ValueError):
            inspect_graph(paths | {"extra"}, graph)
        graph["fixture", "calls"].clear()
        with self.assertRaises(ValueError):
            inspect_graph(paths, graph)


if __name__ == "__main__":
    unittest.main()
