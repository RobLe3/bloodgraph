"""Declaration links do not imply method calls."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from test_contracts import canonical, cli


class LocalHeritage(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def links(self, op="index"):
        cli(self.root, op)
        data = canonical(self.root)
        nodes = {s[0]: (s[1], s[3]) for s in data["symbols"]}
        return sorted(
            (nodes[a][0], nodes[a][1], relation, nodes[b][0], nodes[b][1])
            for _, a, b, relation, _, _ in data["edges"]
            if relation in ("implements", "extends", "calls")
        )

    def test_dart_type_positions(self):
        path = self.root / "sample.dart"
        src = """import 'other.dart' as api;
class Client {}
class T {}
class Box<T> {
  Client use(Client value) => value;
  List<Client> batch(List<Client> values) => values;
  T identity(T item) => item;
  api.Client outside(api.Client x) => x;
  /* 🌒 */ Client read(Client x) => x;
}
"""
        path.write_text(src)

        def pairs(op):
            cli(self.root, op)
            data = canonical(self.root)
            names = {s[0]: s[4] for s in data["symbols"]}
            return {
                (names[a], names[b])
                for _, a, b, k, _, _ in data["edges"]
                if k == "references"
            }

        self.assertEqual(
            pairs("index"), {("Box::" + n, "Client") for n in ("use", "batch", "read")}
        )
        path.write_text(src.replace("class Client {}", "class Old {}"))
        self.assertEqual(pairs("sync"), set())
        after = canonical(self.root)
        self.assertEqual(pairs("index"), set())
        self.assertEqual(after, canonical(self.root))

    def test_extension_is_not_a_type_declaration(self):
        (self.root / "example.dart").write_text("""extension on Map<String, int> {}
class Holder {
  Map<String, int> values = {};
}
""")
        cli(self.root, "index")
        data = canonical(self.root)
        self.assertFalse([e for e in data["edges"] if e[3] == "references"])

    def test_go_type_positions(self):
        (self.root / "sample.go").write_text("""package demo
import "example.com/remote"
type User struct{}
type T struct{}
type Page struct{ owner User }
func save(u *User, i remote.User) {}
func unrelated(i remote.User) {}
func generic[T any](u T) {}
""")
        cli(self.root, "index")
        data = canonical(self.root)
        names = {s[0]: s[4] for s in data["symbols"]}
        self.assertEqual(
            {
                (names[a], names[b])
                for _, a, b, k, _, _ in data["edges"]
                if k == "references"
            },
            {("Page", "User"), ("save", "User")},
        )

    def test_scoped_declarations(self):
        items = {
            "java": "package demo;\ninterface Part {}\nclass Base {}\nclass Real extends Base implements Part {}",
            "kt": "package demo\ninterface Part\nopen class Base\nclass Real : Base(), Part",
            "cs": "namespace Demo {\ninterface Part {}\nclass Base {}\nclass Real : Base, Part {}\n}",
            "swift": "protocol Part {}\nclass Base {}\nclass Real: Base, Part {}",
            "dart": "abstract class Part {}\nclass Base {}\nclass Real extends Base implements Part {}",
            "rs": "trait Base {}\ntrait Real: Base {}",
            "scala": "trait Base\nclass Real extends Base",
            "pas": "unit Probe;\ninterface\ntype\n Base = class end;\n Real = class(Base) end;\nimplementation\nend.",
        }
        expected = []
        for ext, body in items.items():
            name = "sample." + ext
            (self.root / name).write_text(body + "\n")
            expected.append((name, "Real", "extends", name, "Base"))
            if "Part" in body:
                expected.append((name, "Real", "implements", name, "Part"))
        self.assertEqual(self.links(), sorted(expected))
        (self.root / "sample.java").write_text(
            "package demo;\nclass Real extends Base {}\n"
        )
        self.assertEqual(
            self.links("sync"), sorted(x for x in expected if x[0] != "sample.java")
        )
        snapshot = canonical(self.root)
        self.links()
        self.assertEqual(canonical(self.root), snapshot)

    def test_duplicate_and_self_are_not_bases(self):
        (self.root / "example.java").write_text(
            "class A {}\nclass A {}\nclass B extends A {}\nclass C extends C {}\n"
        )
        self.assertEqual(self.links(), [])


if __name__ == "__main__":
    unittest.main()
