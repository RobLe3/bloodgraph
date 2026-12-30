import unittest

from cross_language import inspect_graph, PREFIX


class ProbeControls(unittest.TestCase):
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
