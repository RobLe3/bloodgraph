"""Language-specific scope and collision controls on isolated indexes."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_contracts import canonical, cli


class Routes(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def put(self, name, source):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(source)

    def edges(self):
        data = canonical(self.root)
        nodes = {r[0]: (r[1], r[4]) for r in data["symbols"]}
        return {
            (nodes[x], nodes[y], k)
            for _, x, y, k, _, _ in data["edges"]
            if k in ("calls", "references")
        }

    def test_owner_not_sibling_or_overload(self):
        for ext, method, opening in [
            ("java", "int NAME() { return VALUE; }", "class"),
            ("cs", "int NAME() { return VALUE; }", "class"),
            ("scala", "def NAME(): Int = VALUE", "object"),
            (
                "sol",
                "function NAME() internal pure returns (uint256) { return VALUE; }",
                "contract",
            ),
        ]:

            def fn(name, value):
                return method.replace("NAME", name).replace("VALUE", value)

            self.put(
                "a." + ext,
                opening
                + " First {\n"
                + fn("leaf", "1")
                + "\n"
                + fn("entry", "leaf()")
                + "\n}\n"
                + opening
                + " Other {\n"
                + fn("leaf", "0")
                + "\n}\n",
            )
        self.put(
            "b.java",
            "class Choice { int pick(){return 0;} int pick(int n){return n;} int entry(){return pick();} }",
        )
        cli(self.root, "index")
        actual = self.edges()
        for ext in ["java", "cs", "scala", "sol"]:
            p = "a." + ext
            self.assertIn(((p, "First::entry"), (p, "First::leaf"), "calls"), actual)
            self.assertNotIn(((p, "First::entry"), (p, "Other::leaf"), "calls"), actual)
        self.assertFalse(any(x[0] == "b.java" for x, _, k in actual if k == "calls"))

    def test_vb_return_after_type(self):
        self.put(
            "a.vb",
            """Module Price
    Function Fee() As Integer
        Return 5
    End Function
    Function Total() As Integer
Return Fee()
    End Function
    Function Text() As String
        Return "Fee()"
    End Function
End Module
""",
        )
        cli(self.root, "index")
        self.assertEqual(
            {(x[1], y[1]) for x, y, k in self.edges() if k == "calls"},
            {("Price::Total", "Price::Fee")},
        )

    def test_foreign_receiver_never_becomes_recursion(self):
        self.put(
            "a.sol",
            """contract A {
  function run() public virtual {}
}
contract B is A {
  function run() public override { super.run(); }
}
""",
        )
        self.put(
            "a.java",
            "class A { void run(){} } class B extends A { void run(){super.run();} }",
        )
        self.put(
            "a.vb",
            "Module A\nFunction Build() As Integer\n    Return Factory.Create().Build()\nEnd Function\nEnd Module\n",
        )
        cli(self.root, "index")
        self.assertFalse(any(x == y for x, y, k in self.edges() if k == "calls"))

    def test_ruby_lookup_order_and_invalidation(self):
        text = """module One
  def act; 1; end
end
module Two
  def act; 2; end
end
class Root
  def act; 3; end
end
class X < Root
  include One
  prepend Two
  def act; 4; end
  def run; self.act(); end
end
"""
        for edit, want in [
            (text, ["Two::act"]),
            (text.replace("prepend Two", "include Two"), ["X::act"]),
            (
                text.replace("  def act; 4; end", "").replace(
                    "prepend Two", "include Two"
                ),
                ["Two::act"],
            ),
            (text.replace("prepend Two", "prepend Unknown"), []),
        ]:
            self.put("a.rb", edit)
            cli(self.root, "index" if edit == text else "sync")
            self.assertEqual(
                [x["qualified"] for x in cli(self.root, "callees", "X::run")], want
            )
        after = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(after, canonical(self.root))

    def test_dart_local_new_sites_are_not_file_or_class_calls(self):
        source = """class Box { Box(int value); Box.named(); }
class Maker {
  Box from() => new Box(0);
}
Box build() { final old = Box(1);
  return new Box(2);
}
Box twin() { var x = new Box(4); return new Box(5); }
Box named() => new Box.named();
Box qualified() => new lib.Box(1);
Box unicode() { var title = '🍏'; return new Box(7); }
"""

        def constructions():
            data = canonical(self.root)
            names = {r[0]: r[4] for r in data["symbols"]}
            return sorted(
                (names[src], names[dst], line)
                for _, src, dst, kind, line, _ in data["edges"]
                if kind == "instantiates"
            )

        self.put("a.dart", source)
        self.put("b.dart", "class Box {}\nclass lib {}\n")
        cli(self.root, "index")
        self.assertEqual(
            constructions(),
            [
                ("Maker::from", "Box", 3),
                ("build", "Box", 6),
                ("twin", "Box", 8),
                ("twin", "Box", 8),
                ("unicode", "Box", 11),
            ],
        )
        self.assertIn((("a.dart", "build"), ("a.dart", "Box"), "calls"), self.edges())
        removed = "\n".join(source.splitlines()[1:])
        for changed in (removed, source + "class Box {}\n", source):
            self.put("a.dart", changed)
            cli(self.root, "sync")
            self.assertEqual(len(constructions()), 5 if changed == source else 0)
            after = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(after, canonical(self.root))

    def test_dart_local_new_keeps_only_the_innermost_walker_visit(self):
        self.put(
            "nested.dart",
            """class Item { Item(int value); }
void host() {
  int inner() {
    final x = new Item(1);
    return 3;
  }
  inner();
}
""",
        )
        cli(self.root, "index")
        data = canonical(self.root)
        names = {row[0]: row[4] for row in data["symbols"]}
        self.assertEqual(
            [
                (names[src], names[dst], line)
                for _, src, dst, kind, line, _ in data["edges"]
                if kind == "instantiates"
            ],
            [("inner", "Item", 4)],
        )

    def test_dart_function_parameter_and_owner(self):
        self.put(
            "a.dart",
            """int f() => 1;
int direct() => f();
int relay(int Function() f) => f();
class Local {
  int f() => 2;
  int invoke() => f();
}
""",
        )
        cli(self.root, "index")
        self.assertEqual(
            {(x[1], y[1]) for x, y, k in self.edges() if k == "calls"},
            {("direct", "f"), ("Local::invoke", "Local::f")},
        )
        self.put("a.dart", "int f() => 1;\nint relay() => f();\n")
        cli(self.root, "sync")
        self.assertEqual(
            {(x[1], y[1]) for x, y, k in self.edges() if k == "calls"}, {("relay", "f")}
        )
        after = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(after, canonical(self.root))

    def test_swift_implicit_instance(self):
        source = """func ready() -> Bool { false }
final class View {
    func ready() -> Bool { true }
    func update() -> Bool { !ready() || ready() }
    func shadow(ready: () -> Bool) -> Bool { ready() }
    func explicit() -> Bool { self.ready() }
    func check(_ input: Bool) throws -> Bool { input }
    func run() throws -> Bool { try !check(true) }
    func flag(for id: Int) -> Bool { id > 0 }
    func read() -> Bool { flag(for: 2) }
}
struct Badge {
    func ready() -> Bool { false }
    func show() -> Bool { ready() }
}
"""
        self.put("View.swift", source)
        cli(self.root, "index")

        def verify(expected):
            data = canonical(self.root)
            names = {r[0]: r[4] for r in data["symbols"]}
            self.assertEqual(
                sorted((names[x], names[y], line) for _, x, y, k, line, _ in data["edges"]
                       if k == "calls"),
                sorted(expected),
            )
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))

        fixed = [("Badge::show", "Badge::ready", 14), ("View::explicit", "View::ready", 6)]
        implicit = [("View::update", "View::ready", 4)] * 2
        others = [("View::run", "View::check", 8), ("View::read", "View::flag", 10)]
        verify(fixed + implicit + others)
        self.put("Extra.swift", "extension View { func ready(_ n: Int) -> Bool { false } }")
        cli(self.root, "sync")
        verify(fixed + others)
        (self.root / "Extra.swift").unlink()
        cli(self.root, "sync")
        verify(fixed + implicit + others)
        for edit in [
            source.replace("!ready() || ready()", "let ready = { true }; return ready()"),
            source.replace("!ready() || ready()", "other.ready()"),
            source.replace("!ready() || ready()", "ready(1)"),
            source.replace("!ready() || ready()", "{ [ready = { true }] in ready() }()"),
        ]:
            self.put("View.swift", edit)
            cli(self.root, "sync")
            verify(fixed + others)

    def test_swift_initializer_before_local_binding(self):
        source = """final class Report {
    func items(in page: Int) -> [Int] { [page] }
    func refresh() -> [Int] {
        let items = items(in: 1).map { $0 + 1 }
        return items
    }
}
"""
        edge = (("Report.swift", "Report::refresh"), ("Report.swift", "Report::items"), "calls")
        for stage, (edit, expected) in enumerate([
            (source, {edge}),
            (source.replace("in: 1", "from: 1"), set()),
            (source.replace("let items =", "let items = { [1] }; let other ="), set()),
            (source.replace("let items =", "let items = { [1] }; let other =")
                   .replace("items(in: 1)", "items()").replace("return items", "return other"), set()),
            (source, {edge}),
        ]):
            self.put("Report.swift", edit)
            cli(self.root, "sync" if stage else "index")
            self.assertEqual({e for e in self.edges() if e[-1] == "calls"}, expected)
            before = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_swift_parameter_is_not_a_global(self):
        source = """func ready() -> Bool { false }
final class View {
    func update() -> Bool { !ready() }
    func shadow(ready: () -> Bool) -> Bool { ready() }
}
func apply(_ ready: () -> Bool) -> Bool { ready() }
func run(ready fn: () -> Bool) -> Bool { ready() }
"""
        self.put("Main.swift", source)
        cli(self.root, "index")
        for stage, edit in enumerate([source, source.replace("    func update", "    func ready() -> Bool { true }\n    func update"), source]):
            self.put("Main.swift", edit)
            cli(self.root, "sync")
            p = "Main.swift"
            self.assertEqual({e for e in self.edges() if e[-1] == "calls"}, {
                ((p, "View::update"), (p, "View::ready" if stage == 1 else "ready"), "calls"),
                ((p, "run"), (p, "ready"), "calls"),
            })
            before = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_self_not_top_level(self):
        self.put(
            "a.py",
            """def color(): return 1
class Blue:
    def color(self): return 2
    def paint(self): return self.color()
class Red:
    def paint(self): return color()
""",
        )
        self.put(
            "a.swift",
            """func color() -> Int { return 1 }
struct Blue {
    func color() -> Int { return 2 }
    func paint() -> Int { return self.color() }
}
""",
        )
        cli(self.root, "index")
        for path in ["a.py", "a.swift"]:
            self.assertEqual(
                {
                    y[1]
                    for x, y, k in self.edges()
                    if x == (path, "Blue::paint") and k == "calls"
                },
                {"Blue::color"},
            )
        self.assertIn(
            (("a.py", "Red::paint"), ("a.py", "color"), "calls"), self.edges()
        )

    def test_ark_component_and_pascal_result(self):
        self.put(
            "a.ets",
            """@Component
struct Child {
  build() { Text('test') }
}
@Component
struct Parent {
  build() { Column() { Child() } }
}
""",
        )
        self.put(
            "a.pas",
            """program Example;
function Answer: Integer;
begin
  Answer := 42;
end;
function ReadIt: Integer;
begin
  ReadIt := Answer;
end;
begin end.
""",
        )
        cli(self.root, "index")
        data = canonical(self.root)
        names = {r[0]: r[4] for r in data["symbols"]}
        self.assertIn(
            ("Parent::build", "Child", "instantiates"),
            [(names[x], names[y], k) for _, x, y, k, _, _ in data["edges"]],
        )
        self.assertIn((("a.pas", "ReadIt"), ("a.pas", "Answer"), "calls"), self.edges())

    def test_erlang_arity(self):
        self.put(
            "api.erl", "-module(api).\nrun() -> pick(1).\npick() -> 0.\npick(X) -> X.\n"
        )
        cli(self.root, "index")
        self.assertEqual(
            {y for x, y, k in self.edges() if x[1] == "api::run/0" and k == "calls"},
            {("api.erl", "api::pick/1")},
        )

    def test_local_module_and_theme(self):
        self.put("app/out.tf", 'output "result" { value = var.source }')
        self.put("app/vars.tf", 'variable "source" { default = 1 }')
        self.put("app/sub/vars.tf", 'variable "source" { default = 2 }')
        self.put("sections/main.liquid", "{% render 'card' %}")
        self.put("snippets/card.liquid", "Hello")
        self.put("other/snippets/card.liquid", "Wrong")
        cli(self.root, "index")

        def targets():
            return {
                (x[0], y[0])
                for x, y, k in self.edges()
                if k == "references" and x[0] in ("app/out.tf", "sections/main.liquid")
            }

        self.assertEqual(
            targets(),
            {
                ("app/out.tf", "app/vars.tf"),
                ("sections/main.liquid", "snippets/card.liquid"),
            },
        )
        self.put("app/dup.tf", 'variable "source" { default = 3 }')
        (self.root / "snippets/card.liquid").unlink()
        cli(self.root, "sync")
        self.assertEqual(targets(), set())
        after = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(after, canonical(self.root))


if __name__ == "__main__":
    unittest.main()
