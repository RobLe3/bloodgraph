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

    def test_swift_sibling_targets_do_not_mask_local_symbols(self):
        manifest = """// swift-tools-version: 5.9
import PackageDescription
let package = Package(name: "Store", targets: [
    .target(name: "Core"),
    .target(name: "Other")
])
"""
        src = """final class Session {
    func ready() -> Bool { true }
    func update() -> Bool { !ready() }
}
extension Session { func current() -> Session? { self } }
func wrapped() -> Session? { nil }
"""
        paths = ["Sources/Core/Local.swift", "Sources/Other/Peer.swift"]
        for p in paths:
            self.put(p, src)
        cli(self.root, "index")

        def verify(active, *, shadow=False):
            cli(self.root, "sync")
            data = canonical(self.root)
            q = {s[0]: (s[1], s[4], s[5]) for s in data["symbols"]}
            got = [(q[x], kind, q[y], line) for _, x, y, kind, line, _ in data["edges"]
                   if kind in ("references", "calls") and q[x][0] in paths]
            expected = []
            for p in paths if active else []:
                expected.extend([((p, "Session::current", 5), "references", (p, "Session", 1), 5),
                                 ((p, "wrapped", 6), "references", (p, "Session", 1), 6)])
                if not shadow or p != paths[0]:
                    expected.append(((p, "Session::update", 3), "calls", (p, "Session::ready", 2), 3))
            self.assertCountEqual(got, expected)
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))

        verify(False)
        for text, active in [
            (manifest, True),
            (manifest.replace('"Other"', '"Missing"'), False),
            (manifest.replace('"Other"', '"Other", dependencies: ["Core"]'), False),
            (manifest + 'print("never run")\n', False),
            (manifest, True),
        ]:
            self.put("Package.swift", text)
            verify(active)
        for extra, body in [
            ("Package@swift-6.swift", manifest),
            ("Sources/Other/Nested/Package.swift", manifest),
            ("Unowned.swift", src),
        ]:
            self.put(extra, body)
            verify(False)
            (self.root / extra).unlink()
            verify(True)
        self.put("Sources/Core/Extra.swift", "extension Session { func ready(_ n: Int) {} }")
        verify(True, shadow=True)
        (self.root / "Package.swift").unlink()
        verify(False)

    def test_swift_extension_is_not_a_second_type(self):
        src = """final class Session {
    static let count = 1
    func request() -> Int { Session.count }
}
extension Session { func current() -> Session? { self } }
func wrapped() -> Session? { nil }
func plain() -> Session { Session() }
func nested() -> [Session]? { nil }
func generic<Session>() -> Session? { nil }
"""
        self.put("Local.swift", src)
        cli(self.root, "index")

        def verify(want):
            cli(self.root, "sync")
            data = canonical(self.root)
            q = {s[0]: (s[1], s[4], s[5]) for s in data["symbols"]}
            got = [(q[x][1], line, *q[y]) for _, x, y, kind, line, _ in data["edges"]
                   if kind == "references" and q[y][1] == "Session"]
            self.assertCountEqual(got, [(name, line, "Local.swift", "Session", 1)
                                        for name, line in want])
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))

        expected = [("Session::request", 3), ("Session::current", 5),
                    ("wrapped", 6), ("plain", 7)]
        verify(expected)
        self.put("Extra.swift", "extension Session { func extra() {} }")
        verify(expected)
        for decoy in ["struct Session {}", "typealias Session = Int", "class Session {}"]:
            self.put("Extra.swift", decoy)
            verify([])
        (self.root / "Extra.swift").unlink()
        verify(expected)
        self.put("Local.swift", src.replace("final class Session", "final class Other"))
        verify([])
        self.put("Local.swift", src)
        verify(expected)
        self.put("Local.swift", src.replace("extension Session { func current() -> Session? { self } }", ""))
        verify([r for r in expected if r[1] != 5])

    def test_swift_values_and_types(self):
        src = (Path(__file__).parent / "fixtures/swift/Values.swift").read_text()
        self.put("Values.swift", src)
        cli(self.root, "index")
        values = [
            ("bind", name, "references", line)
            for name, line in (
                ("first", 7), ("second", 7), ("first", 7), ("handle", 8),
                ("second", 9), ("first", 10), ("handle", 11), ("handle", 12),
            )
        ]
        fixed = [
            ("nested", "nested::handle", "references", 18),
            ("State::make", "State", "references", 26),
            ("status", "Packet", "references", 29),
            ("status", "State", "references", 30),
            ("Panel", "Panel::Listener", "references", 35),
            ("Packet", "Packet", "instantiates", 22),
            ("Panel::Editor::run", "Panel::Editor::validate", "calls", 39),
        ]

        def verify(expected):
            data = canonical(self.root)
            q = {s[0]: s[4] for s in data["symbols"]}
            got = [(q[x], q[y], kind, line) for _, x, y, kind, line, _ in data["edges"]
                   if kind in ("calls", "references", "instantiates")
                   and q[y] not in ("accept", "register")]
            self.assertEqual(sorted(got), sorted(expected))
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))

        verify(values + fixed)
        self.put("More.swift", "func first(_ arg: Int) {}")
        cli(self.root, "sync")
        verify(fixed + [r for r in values if r[1] != "first"])
        (self.root / "More.swift").unlink()
        cli(self.root, "sync")
        verify(values + fixed)
        for edit in [
            src.replace("func bind()", "func bind(_ handle: () -> Void)"),
            src.replace("func bind() {", "func bind() { let handle = {};"),
            src.replace("func handle() {}", "func handle() {}; func handle(_ n: Int) {}", 1),
            src.replace("func handle() {}", "#if DEBUG\nfunc handle() {}\n#endif", 1),
        ]:
            self.put("Values.swift", edit)
            cli(self.root, "sync")
            shifted = [(a, b, k, n + edit.count("#") if n > 3 else n)
                       for a, b, k, n in values + fixed if b != "handle"]
            verify(shifted)
        self.put("Values.swift", src)
        cli(self.root, "sync")
        verify(values + fixed)

    def test_swift_value_boundaries(self):
        src = """func ready() {}
func accept(_ value: () -> Void) {}
func receive(_ maybe: (() -> Void)?) {
    if let ready = maybe { accept(ready) }
}
func observe(_ ready: () -> Void) {
    let list = [ready, ready]
    _ = list
}
enum Mode { case on }
struct Box {
    static func ready() {}
    typealias Event = () -> Void
}
struct Mail {
    typealias Event = Int
    var callback: Box.Event
}
func ignore(_ Mode: (on: Int, off: Int)) {
    let value = Mode.on
    _ = value
    accept(Box.ready)
}
func raw() { ready() }
"""
        self.put("Main.swift", src)
        cli(self.root, "index")
        data = canonical(self.root)
        names = {r[0]: r[4] for r in data["symbols"]}
        self.assertEqual(
            sorted((names[x], names[y], k) for _, x, y, k, _, _ in data["edges"]
                   if k in ("calls", "references", "instantiates") and names[y] != "accept"),
            [("ignore", "Box", "references"), ("raw", "ready", "calls")],
        )

    def test_swift_partial_property_recovery(self):
        src = """extension Host {
    final class Editor {
        typealias Delegate = AnyObject
        var item: (any Delegate)?
        var other: Thing!
          & Sendable
        func ready() -> Bool { true }
        func run() -> Bool { ready() }
    }
}
"""
        p = "Edit.swift"
        for stage, edit in enumerate([src, src.replace("!\n          & Sendable", "?"), src]):
            self.put(p, edit)
            summary = cli(self.root, "sync" if stage else "index")
            self.assertEqual(summary["incomplete"], int(stage != 1))
            self.assertEqual(self.edges(), {
                ((p, "Host::Editor"), (p, "Host::Editor::Delegate"), "references"),
                ((p, "Host::Editor::run"), (p, "Host::Editor::ready"), "calls"),
            })
            before = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_swift_stored_receiver(self):
        src = (Path(__file__).parent / "fixtures/swift/Screen.swift").read_text()
        other = "final class Archive { func refresh() async throws {} }\n"
        p = "Screen.swift"
        for stage, (text, target) in enumerate([
            (src, "Document"),
            (src.replace("document = Document()", "document = Archive()"), "Archive"),
            (src.replace("@State private var", "private let"), "Document"),
            (src.replace("@State", "@Custom"), None),
            (src.replace("task {", "task { [document = Archive()] in"), None),
            (src.replace("task {", "task { let document = Archive();"), None),
            (src.replace("task {", "task { document in"), None),
            (src.replace("refresh()", "refresh(_ n: Int)", 1), None),
            (src.replace("func refresh", "static func refresh"), None),
            (src.replace("final class Document", "class Document"), None),
            (src.replace("func refresh", "private func refresh"), None),
            (src.replace("document.refresh()", "document.refresh(1)"), None),
            (src.replace("import SwiftUI", "import OtherKit"), None),
            (src, "Document"),
        ]):
            self.put(p, text + other)
            cli(self.root, "sync" if stage else "index")
            got = {y for x, y, kind in self.edges() if x == (p, "Screen::body") and kind == "calls"}
            if stage in (4, 5):
                # The initializer is a distinct, valid constructor. A local
                # receiver must never be treated as the property here.
                self.assertIn((p, "Archive"), got)
                self.assertLessEqual(got, {(p, "Archive"), (p, "Archive::refresh")})
            else:
                self.assertEqual(got, {(p, f"{target}::refresh")} if target else set(), stage)
            before = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))
        self.put("Overload.swift", "extension Document { func refresh(_ n: Int) {} }")
        cli(self.root, "sync")
        self.assertNotIn(((p, "Screen::body"), (p, "Document::refresh"), "calls"), self.edges())
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))
        (self.root / "Overload.swift").unlink()
        cli(self.root, "sync")
        self.assertIn(((p, "Screen::body"), (p, "Document::refresh"), "calls"), self.edges())

    def test_swift_member_value_and_type_shadow_global(self):
        src = (Path(__file__).parent / "fixtures/swift/Shadow.swift").read_text()
        p = "Shadow.swift"
        for stage, edit in enumerate([
            src, src.replace("enum State { case waiting }", ""),
            src.replace("let State =", "let value =").replace("State.waiting", "value.waiting"),
            src,
        ]):
            self.put(p, edit)
            cli(self.root, "sync" if stage else "index")
            self.assertEqual(
                {e for e in self.edges() if e[-1] == "references"},
                {
                    ((p, "Screen::current"), (p, "Screen::value" if stage == 2 else "Screen::State"), "references"),
                    ((p, "Nested::current"), (p, "Nested::State"), "references"),
                },
            )
            before = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_unnamed_extension_is_not_a_class_declaration(self):
        src = (Path(__file__).parent / "fixtures/dart/extensions.dart").read_text()
        for i, body in enumerate((src, src.replace("extension on", "extension MapExtras on"),
                                  "\n" + src, src)):
            self.put("example.dart", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            classes = {s[3] for s in before["symbols"] if s[2] == "class"}
            self.assertFalse(classes & {"Map", "List"})
            self.assertEqual(len(classes), 3)
            self.assertEqual("MapExtras" in classes, i == 1)
            methods = {s[4] for s in before["symbols"] if s[2] == "method"}
            self.assertIn("Named::total", methods)
            self.assertEqual({q.split("::")[-1] for q in methods}, {"count", "size", "total"})
            self.assertFalse(any(k in ("calls", "instantiates") and line == 4 + (i == 2)
                                 for _, _, _, k, line, _ in before["edges"]))
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_function_values_are_not_calls_or_outer_owner_duplicates(self):
        fixture = Path(__file__).parent / "fixtures/dart/values"
        original = (fixture / "values.dart").read_text()
        self.put("unrelated.dart", (fixture / "unrelated.dart").read_text())
        expected = [("first", "click", 4), ("table", "click", 5),
                    ("table", "click", 5), ("table", "other", 5),
                    ("map", "other", 6), ("bind", "click", 8),
                    ("bind", "other", 8), ("bind", "click", 9)]
        for i, (src, wanted) in enumerate([
            (original, expected),
            (original.replace("void click() {}", "void absent() {}"),
             [s for s in expected if s[1] != "click"]),
            (original.replace("void bind()", "void bind(void Function() click)"),
             [s for s in expected if s[:2] != ("bind", "click")]),
            (original.replace("click, click,", "click,"), expected[:1] + expected[2:]),
            (original.replace("final first = click;", "final first = produce();"), expected[1:]),
            (original, expected),
        ]):
            self.put("values.dart", src)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[4]) for s in before["symbols"]}
            got = [(q[x], q[y], line) for _, x, y, kind, line, _ in before["edges"]
                   if kind == "references"]
            self.assertCountEqual(got, [(("values.dart", a), ("values.dart", b), n)
                                        for a, b, n in wanted], i)
            self.assertFalse(any(q[y][1] in {"click", "other"} for _, _, y, kind, _, _
                                 in before["edges"] if kind == "calls"))
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_named_argument_label_is_not_a_binding(self):
        src = (Path(__file__).parent / "fixtures/dart/labels.dart").read_text()
        for i, body in enumerate((
                src, src.replace("void bind()", "void bind(void Function() click)"),
                src.replace("click();", "print('not a call');"), src)):
            self.put("app.dart", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: s[4] for s in before["symbols"]}
            got = [(kind, line) for _, x, y, kind, line, _ in before["edges"]
                   if q[x] == "bind" and q[y] == "click"]
            self.assertCountEqual(got, [] if i == 1 else
                                  [("references", 4)] + ([] if i == 2 else [("calls", 5)]), i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_typedef_scopes_and_imported_types(self):
        fixture = Path(__file__).parent / "fixtures/dart/aliases"
        src = (fixture / "types.dart").read_text()
        api = (fixture / "api.dart").read_text()
        local = [("Read", "T", 4), ("Read", "Item", 4), ("Outer", "T", 7),
                 ("One", "Item", 8), ("Three", "Item", 10), ("Child", "Item", 14)]
        remote = [("Imported", "Item", 11), ("WithComment", "Item", 12),
                  ("Legacy", "T", 13), ("Legacy", "T", 13)]
        for i, (body, exported, allowed) in enumerate([
            (src, api, remote),
            (src, "class T {}", remote[2:]),
            (src, "extension Item on String {}\nclass T {}", remote[2:]),
            (src, "", []),
            (src, "export 'model.dart' show Item;", remote[:2]),
            (src.replace("as m;", "as m hide Item;"), api, remote[2:]),
            (src.replace("as m;", "as m; import 'model.dart' as m;"), api, []),
            (src, api, remote),
        ]):
            self.put("types.dart", body)
            self.put("api.dart", exported)
            self.put("model.dart", api)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[4]) for s in before["symbols"]}
            got = [(q[x][1], *q[y], line) for p, x, y, kind, line, _ in before["edges"]
                   if p == "types.dart" and kind == "references"]
            dest = "model.dart" if exported.startswith("export") else "api.dart"
            self.assertCountEqual(got, [(x, "types.dart", y, line) for x, y, line in local]
                                  + [(x, dest, y, line) for x, y, line in allowed], i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_typedef_prefix_shadowing(self):
        self.put("api.dart", "class Item {}")
        for i, (extra, count) in enumerate([
            ("typedef Use<M> = M.Item;", 0),
            ("typedef Use = M.Item Function<M>();", 0),
            ("typedef Use = M /* prefix */ .Item;", 1),
            ("typedef Use<S> = M.Item;", 1),
            ("typedef Use<M> = M.Item;", 0),
        ]):
            self.put("types.dart", "import 'api.dart' as M;\n" + extra)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            self.assertEqual(self.edges(), {
                (("types.dart", "Use"), ("api.dart", "Item"), "references")
            } if count else set(), i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_named_and_static_calls_have_declaration_owners(self):
        fixture = Path(__file__).parent / "fixtures/dart/members"
        self.put("other.dart", (fixture / "other.dart").read_text())
        src = (fixture / "main.dart").read_text()
        sites = [(5, 4), (10, 3), (11, 3), (12, 5), (13, 3), (14, 3), (15, 6),
                 (18, 6), (18, 6), (19, 8), (21, 3), (22, 6)]
        for i, (body, denied) in enumerate([
            (src, set()),
            (src.replace("const Parcel.named(", "const Parcel.gone("), {3}),
            (src.replace("static int count()", "int count()"), {6}),
            (src.replace("static int count()", "static int count(int n)"), {6}),
            (src.replace("required T value", "required T first"), {8}),
            (src.replace("Parcel<int>.value(value: 3)", "Parcel<int>.value(depth: 3)"), {8}),
            (src + "class Parcel {}\n", {3, 4, 5, 6, 8}),
            (src, set()),
        ]):
            self.put("main.dart", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[5]) for s in before["symbols"]}
            got = [(q[x], line, q[y]) for _, x, y, kind, line, _ in before["edges"]
                   if kind == "calls"]
            self.assertCountEqual(got, [(("main.dart", n), n, ("main.dart", target))
                                        for n, target in sites if target not in denied], i)
            if not denied:
                self.assertCountEqual([(q[x], line, q[y]) for _, x, y, kind, line, _ in before["edges"]
                                       if kind == "references"],
                                      [(("main.dart", n), n, ("main.dart", 1)) for n, _ in sites], i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_class_spelling_can_name_an_instance(self):
        src = (Path(__file__).parent / "fixtures/dart/masked.dart").read_text()
        for i, (body, allowed) in enumerate([
            (src, [12, 21]),
            (src.replace("final Parcel =", "final field ="), [9, 12, 21]),
            (src.replace("get Parcel", "get field"), [12, 16, 21]),
            (src.replace("  int other()", "  final Parcel = Receiver(); int other()"), [21]),
            (src, [12, 21]),
        ]):
            self.put("masked.dart", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: s[4] for s in before["symbols"]}
            got = [(kind, line) for _, _, y, kind, line, _ in before["edges"]
                   if q[y] in {"Parcel", "Parcel::count"} and kind in ("calls", "references")]
            self.assertCountEqual(got, [(k, n) for k in ("calls", "references") for n in allowed], i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_standalone_generic_and_adjacent_closure(self):
        src = (Path(__file__).parent / "fixtures/dart/adjacent.dart").read_text()
        for i, body in enumerate((src, src.replace("Parcel<int>.named(3)", "Parcel<int>.count()"),
                                  src.replace("(x) => x + n", "(Parcel) => Parcel + n"), src)):
            self.put("sites.dart", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: s[4] for s in before["symbols"]}
            got = [(q[x], q[y], line) for _, x, y, kind, line, _ in before["edges"]
                   if kind == "calls" and q[y].startswith("Parcel::")]
            self.assertCountEqual(got, [("create", "Parcel::named", 7), ("caller", "Parcel::count", 11)]
                                  + ([] if i == 1 else [("create", "Parcel::named", 6)]), i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_static_reads_keep_fields_getters_and_tearoffs_distinct(self):
        src = (Path(__file__).parent / "fixtures/dart/reads/reads.dart").read_text()
        # Owner, qualifier line, member line, declaration and edge kind.
        sites = [(8, 8, 8, 2, "references"), (9, 9, 9, 2, "references"),
                 (10, 10, 10, 4, "calls"), (11, 11, 11, 3, "references"),
                 (11, 11, 11, 3, "references"), (12, 12, 12, 5, "references"),
                 (15, 15, 15, 5, "calls"), (16, 16, 17, 2, "references"),
                 (19, 19, 19, 4, "calls")]
        for i, (body, denied) in enumerate([
            (src, set()),
            (src.replace("static final instance", "final instance"), {2}),
            (src.replace("static int get shared", "int get shared"), {4}),
            (src.replace("static int run()", "int run()"), {5}),
            (src.replace("static const int limit", "static const int other"), {3}),
            (src.replace("Config.instance;", "Config.instance();"), {8}),
            (src.replace("Config.shared;", "Config.shared = 2;"), {4}),
            (src.replace("Config.run;", "Config.run(4);"), {12}),
            (src, set()),
        ]):
            self.put("reads.dart", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: s[5] for s in before["symbols"]}
            got = [(q[x], line, q[y], kind) for _, x, y, kind, line, _ in before["edges"]
                   if kind in {"calls", "references"}]
            expected = []
            for owner, qualifier, line, target, kind in sites:
                if target not in denied and owner not in denied:
                    expected.extend([(owner, qualifier, 1, "references"), (owner, line, target, kind)])
            self.assertCountEqual(got, expected, i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_qualified_constants_do_not_fall_back_to_bare_names(self):
        src = (Path(__file__).parent / "fixtures/dart/caps.dart").read_text()
        for i, body in enumerate((src, src.replace("Config.LIMIT + ", ""), src)):
            self.put("caps.dart", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: s[4] for s in before["symbols"]}
            got = [(q[x], line) for _, x, y, kind, line, _ in before["edges"]
                   if kind == "references" and q[y] == "Config::LIMIT"]
            self.assertCountEqual([owner for owner, _ in got],
                                  ["Config::own"] + ["safe"] * (1 if i == 1 else 2))
            self.assertTrue(all(line == 5 for owner, line in got if owner == "safe"))
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_local_function_masks_only_its_name(self):
        src = (Path(__file__).parent / "fixtures/dart/nested.dart").read_text()
        for i, body in enumerate((src, src.replace("plus", "Flags"), src)):
            self.put("nested.dart", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: s[4] for s in before["symbols"]}
            got = [(q[x], q[y], line) for _, x, y, kind, line, _ in before["edges"]
                   if kind == "calls" and q[y].startswith("Flags::")]
            self.assertCountEqual(got, [] if i == 1 else [
                ("outside", "Flags::size", 7), ("outside", "Flags::age", 7)])
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_imported_parameter_requires_visible_compatible_method(self):
        fixture = Path(__file__).parent / "fixtures/dart/receiver"
        target = (fixture / "target.dart").read_text()
        bad = (fixture / "check.dart").read_text()
        valid = bad.replace("read(apiProvider)", "read(apiProvider, util.Report())").replace("helper(1)", "helper()")
        plain = "import 'target.dart';\nint go(Holder ref) => ref.read(ref, Report());"
        self.put("decoy.dart", target)
        for i, (caller, library, wanted) in enumerate([
            (bad, target, []),
            (valid, target, ["Holder::read", "helper"]),
            (valid, target.replace("int read", "static int read"), ["helper"]),
            (valid, target.replace(", Report r", ""), ["helper"]),
            (valid, target.replace("int read", "int gone"), ["helper"]),
            (valid.replace("as util;", "as util hide Holder;"), target, ["helper"]),
            (valid.replace("util.Holder ref", "dynamic ref"), target, ["helper"]),
            (valid.replace("util.Holder ref", "util.Holder? ref"), target, ["helper"]),
            (valid.replace("ref.read", "ref._read"), target.replace("int read", "int _read"), ["helper"]),
            ("import 'decoy.dart' as util;\n" + valid, target, []),
            (plain, target, ["Holder::read"]),
            (plain.replace("go(", "go<Holder>("), target, []),
            (plain.replace("=> ref.read(ref, Report());", "{ dynamic ref; return ref.read(ref, Report()); }"), target, []),
            (valid.replace("target.dart", "forward.dart"), target, ["Holder::read", "helper"]),
            (valid, "", []),
            (valid, target, ["Holder::read", "helper"]),
        ]):
            self.put("forward.dart", "export 'target.dart';")
            self.put("target.dart", library)
            self.put("check.dart", caller)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[4]) for s in before["symbols"]}
            got = [(q[x], q[y]) for _, x, y, kind, _, _ in before["edges"]
                   if kind == "calls" and q[x][0] == "check.dart"]
            self.assertCountEqual(got, [(("check.dart", "invoke" if name == "helper" else
                                          "go" if caller == plain else "test"), ("target.dart", name))
                                        for name in wanted], i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_dart_relative_imports(self):
        fixture = Path(__file__).parent / "fixtures/dart/imports"
        for file in fixture.rglob("*.dart"):
            self.put(file.relative_to(fixture), file.read_text())
        cli(self.root, "index")
        data = canonical(self.root)
        names = {s[0]: (s[1], s[4]) for s in data["symbols"]}
        def expected(file, fn, line, lib="math", target="calc"):
            return (f"src/{file}.dart", fn), (f"api/{lib}.dart", target), line

        self.assertEqual(
            sorted((names[x], names[y], line) for _, x, y, kind, line, _ in data["edges"]
                   if kind == "calls" and names[x][0] != names[y][0]),
            sorted([
                expected("direct", "run", 2), expected("direct", "run", 2),
                expected("prefix", "number", 3), expected("prefix", "text", 4, "words"),
                expected("retarget", "text", 3, "words"), expected("show", "text", 3, "words"),
                expected("hide", "number", 2, target="square"),
                expected("show", "number", 4, target="square"),
                expected("shadow", "helper", 4, target="square"),
                expected("indirect", "number", 3, target="square"), expected("indirect", "linked", 4),
            ]),
        )

    def test_dart_reexport_and_invalidation(self):
        origin = "int gear(int a) => a;\n"
        base = "import 'api.dart';\nint go() => gear(2);\n"
        self.put("a.dart", origin)
        self.put("b.dart", origin)
        self.put("entry.dart", base)
        self.put("bridge.dart", "export 'api.dart'; export 'a.dart';")

        def verify(target, initial=False):
            cli(self.root, "index" if initial else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[4]) for s in before["symbols"]}
            got = [q[y] for _, x, y, kind, _, _ in before["edges"]
                   if kind == "calls" and q[x] == ("entry.dart", "go") and q[y][0] != "entry.dart"]
            self.assertEqual(got, [(target, "gear")] if target else [])
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

        verify(None, True)
        for text, target in [
            ("export 'bridge.dart' show gear;", "a.dart"),
            ("export 'bridge.dart'; export './a.dart';", "a.dart"),
            ("export 'bridge.dart'; export 'b.dart';", None),
            ("export 'bridge.dart' hide gear; export 'b.dart';", "b.dart"),
            ("export 'a.dart' show gear hide gear;", None),
            ("export 'a.dart'; export 'missing.dart';", None),
            ("import 'a.dart';", None),
            ("export 'a.dart'; " + origin, "api.dart"),
            ("export 'a.dart' if (dart.library.io) 'b.dart';", None),
            ("export 'a.dart'", None),
            ("export 'a.dart';", "a.dart"),
        ]:
            self.put("api.dart", text)
            verify(target)
        file = self.root / "a.dart"
        file.rename(self.root / "moved.dart")
        verify(None)
        self.put("a.dart", "int gear() => 5;")
        verify(None)
        self.put("a.dart", origin)
        verify("a.dart")
        for text in [
            "import '../a.dart';\nint go() => gear(2);",
            "import 'api.dart';\nint go() { var gear = (int x) => x; return gear(2); }",
            "import 'api.dart' as u;\nint go(dynamic u) => u.gear(2);",
            "import 'api.dart' as u;\nint go(dynamic x) => x.u.gear(2);",
            "import 'api.dart';\nint go() => gear(value: 2);",
            "import 'api.dart';\npart 'aux.dart';\nint go() => gear(2);",
            "import 'api.dart';\nint go() => gear(2); int gear(int x) => x;",
        ]:
            self.put("entry.dart", text)
            verify(None)
        self.put("entry.dart", base)
        verify("a.dart")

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

    def test_pascal_helper_live_queries(self):
        from coexist import BG, client
        import os

        source = (Path(__file__).parent / "fixtures/pascal/forward/sample.lpr").read_text()
        callback = source.replace("type\n", "type\n  TProc = procedure;\n").replace(
            "procedure Step;", "procedure Step(Walk: TProc);").replace(
            "procedure TTools.Step;", "procedure TTools.Step(Walk: TProc);")
        self.put("sample.lpr", source)
        cli(self.root, "index")
        with TemporaryDirectory() as home, client(
            [BG, "serve", "--mcp"], self.root, dict(os.environ, HOME=home, PATH=""), native=True
        ) as send:
            for n, body in enumerate((source, callback, source)):
                self.put("sample.lpr", body)
                cli(self.root, "sync")
                for i, (op, symbol, target) in enumerate((
                    ("callers", "Walk", "TTools::Step"),
                    ("callees", "Step", "TBase::Walk"),
                    ("impact", "Walk", "TTools::Step"),
                )):
                    rows = cli(self.root, op, symbol)
                    self.assertEqual([r["qualified"] for r in rows], [target] if n != 1 else [])
                    result = send("tools/call", {"name": "bloodgraph_" + op,
                                                "arguments": {"symbol": symbol}}, 10 + 3*n + i)
                    self.assertFalse(result.get("isError"), result)
                    text = result["content"][0]["text"].strip()
                    if n == 1:
                        self.assertEqual(text, "No matches.")
                    else:
                        self.assertIn("method " + target, text)

    def test_pascal_helper_receiver_and_callback_shadow(self):
        source = (Path(__file__).parent / "fixtures/pascal/forward/sample.lpr").read_text()
        callback = source.replace("type\n", "type\n  TProc = procedure;\n").replace(
            "procedure Step;", "procedure Step(Walk: TProc);").replace(
            "procedure TTools.Step;", "procedure TTools.Step(Walk: TProc);")
        for i, (body, count) in enumerate([
            (source, 1),
            (callback, 0),
            (source.replace("  Walk;", "  with obj do Walk;"), 0),
            (source.replace("  Walk;", "  Walk; Walk;"), 2),
            (source.replace("  Walk;", "  wAlK;"), 1),
            (source.replace("helper for TBase", "helper for Missing"), 0),
            (source, 1),
        ]):
            self.put("sample.lpr", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: s[4] for s in before["symbols"]}
            got = [(q[y], line) for _, x, y, k, line, _ in before["edges"]
                   if k == "calls" and q[x] == "TTools::Step"]
            self.assertEqual(got, [("TBase::Walk", 26)] * count, i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_pascal_arity_and_typed_overloads(self):
        src = (Path(__file__).parent / "fixtures/pascal/arity/sample.lpr").read_text()
        # The callback Size at line 26 is indirect, never a call to line 4.
        exact = [(20, 17, 22), (28, 4, 30), (28, 4, 30), (28, 8, 31),
                 (28, 8, 32), (28, 11, 33), (28, 14, 33), (28, 20, 34)]
        for stage, (text, calls) in enumerate([
            (src, exact),
            (src.replace("Size(); Size();", "Size(); Size(1,2,3,4,5); Size();"), exact),
            (src.replace("Size(); Size();", "Size(1);"), exact[:1]+exact[3:]),
            (src.replace("Size(); Size();", "sIZe(); Size({note});"), exact),
            (src.replace("1, 2, 3", "1, 2, 3, 4"), exact[:4]+exact[5:]),
            (src.replace("1, 2)", "1)"), exact[:3]+exact[4:]),
            (src.replace("Level: Integer = 0", "Level: Integer"), exact[:3]+exact[4:]),
            (src.replace("1, 2)", "1, {nested} (2))"), exact),
            (src.replace("Stamp(7)", "Stamp(7, 9)"), exact[:6]+exact[7:]),
            (src.replace("Stamp(7)", "Stamp('wrong')"), exact[:6]+exact[7:]),
            (src.replace("Stamp(7)", "Stamp(value)"), exact[:6]+exact[7:]),
            (src.replace("Stamp(7)", "sTaMp(7)"), exact),
            (src.replace("Size: TCallback", "Other: TCallback").replace("Size(1)", "Size()"),
             exact+[(24, 4, 26)]),
            (src.replace("Log('ready')", "Log('ready', 1)"), exact[:-1]+[(28, 17, 34)]),
            (src.replace("Stamp(); Stamp(7);", "Stamp(); Stamp(7); Stamp(8);"), exact+[exact[6]]),
            (src.replace("Stamp(Value: Integer)", "Stamp(Value: Integer = 0)"), exact[:5]+exact[6:]),
            (src.replace("procedure Work;", "procedure Stamp(S: string); overload; begin end; procedure Work;")
                .replace("Stamp(7);", "Stamp(7); Stamp('text');"), exact+[(28, 28, 33)]),
            (src.replace("procedure Work;", "procedure Work; procedure Stamp(V: Integer); begin end;")
                .replace("Stamp(); Stamp(7);", "Stamp(7);"), exact[:5]+[(28, 28, 33)]+exact[7:]),
            (src.replace("procedure Work;", "procedure Work; procedure Stamp(V: Integer); begin end;")
                .replace("Stamp(); Stamp(7);", "Stamp();"), exact[:5]+exact[7:]),
            (src.replace("procedure Work;", "procedure Work(Arg: Integer); procedure Forwarded(V: Integer); begin end;")
                .replace("Stamp(); Stamp(7);", "Stamp(); Forwarded(Arg);"), exact[:6]+[(28, 28, 33)]+exact[7:]),
            (src, exact),
        ]):
            self.put("sample.lpr", text)
            cli(self.root, "sync" if stage else "index")
            graph = canonical(self.root)
            lines = {row[0]: row[5] for row in graph["symbols"]}
            got = [(lines[x], lines[y], line) for _, x, y, kind, line, _ in graph["edges"]
                   if kind == "calls"]
            self.assertCountEqual(got, calls, stage)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_pascal_implicit_statement_ownership(self):
        src = (Path(__file__).parent / "fixtures/pascal/implicit/sample.lpr").read_text()
        expected = [(15, 23, 19), (15, 27, 20), (41, 37, 43), (41, 37, 43), (51, 46, 55)]
        for stage, (text, calls) in enumerate([
            (src, expected),
            (src.replace("rEadY;", "Missing;"), expected[1:]),
            (src.replace("  Size;", "  with other do Size;"), expected[:1]+expected[2:]),
            (src.replace("var I: Integer;", "var I: Integer; procedure Ready; begin end;", 1),
             [(15, 16, 19)]+expected[1:]),
            (src.replace("var I: Integer;", "var I: Integer; procedure Ready(N: Integer); begin end;", 1),
             expected[1:]),
            (src.replace("    procedure Ready;", "    procedure Ready(N: Integer);", 1)
                .replace("TLeft.Ready;", "TLeft.Ready(N: Integer);"), expected[1:]),
            (src.replace("    procedure Ready;", "    procedure Ready; procedure Ready(N: Integer);", 1),
             expected[1:]),
            (src.replace("  Ready; Ready;", "  Ready;"), expected[:3]+expected[4:]),
            (src.replace("var I: Integer;", "var I: Integer; Ready: TCallback;", 1), expected[1:]),
            (src.replace("procedure Work;", "procedure Work(Size: TCallback);"), expected[:-1]),
            (src.replace("  I := 0;", "  {$IFDEF MAYBE} I := 0; {$ENDIF}"), expected[:-1]),
            (src.replace("var I: Integer;\nbegin\n  I := 0;\n  if I = 0 then Size;", "\nbegin\n\n  Size;"), expected),
            (src, expected),
        ]):
            self.put("sample.lpr", text)
            cli(self.root, "sync" if stage else "index")
            before = canonical(self.root)
            lines = {row[0]: row[5] for row in before["symbols"]}
            got = [(lines[x], lines[y], line) for _, x, y, kind, line, _ in before["edges"]
                   if kind == "calls"]
            self.assertCountEqual(got, calls, stage)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_pascal_inherited_overloads(self):
        source = (Path(__file__).parent / "fixtures/pascal/dispatch/sample.lpr").read_text()
        # Caller implementation, target implementation, expression line.
        direct = [(23, 14, 25), (28, 18, 30), (28, 18, 31), (28, 14, 32), (28, 18, 32)]
        size = [(40, 35, 42)]
        self.put("other.pas", "unit Other; interface type TBase = class end; implementation end.")
        for i, (body, expected) in enumerate([
            (source, direct),
            (source.replace("inherited Step;", "inherited Step();")
                   .replace("inherited Size;", "inherited Size();"), direct),
            (source.replace("inherited Step(N)", "inherited sTEp(n)"), direct),
            (source.replace("inherited Step(N)", "inherited Step(Unknown)"), direct[:1]+direct[2:]),
            (source.replace("inherited Step(2)", "inherited Step(1,2)"), direct[:-1]),
            (source.replace("inherited Step(2)", "inherited Step"), direct[:-1]+[direct[-2]]),
            (source.replace("class(TBase)", "class(TMissing)"), []),
            (source.replace("TChild = class(TBase)", "TChild = class end; TChild = class(TBase)"), []),
            (source.replace("class(TBase)", "class"), []),
            (source.replace("inherited Step(N)", "inherited Missing(N)"), direct[:1]+direct[2:]),
            (source.replace("inherited Step(2)", "inherited Step('bad')"), direct[:-1]),
            (source.replace("TBase = class", "TBase = class procedure Step(B: Byte); overload;"), []),
            (source.replace("Step(N: Integer); overload; virtual", "Step(N: Integer=1); overload; virtual"), []),
            (source.replace("TChild.Step(N: Integer);", "TChild.Step(N: Integer); var I: Integer;"), direct[:1]),
            (source, direct),
        ]):
            self.put("sample.lpr", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[4], s[5]) for s in before["symbols"]}
            got = [(q[x], q[y], line) for path, x, y, kind, line, _ in before["edges"]
                   if kind == "calls"]
            if "class(TBase)" in body and "TChild = class end;" not in body:
                expected = expected + size

            def method(start):
                return "Size" if start >= 35 else "Step"

            self.assertCountEqual(got, [
                (("sample.lpr", "TChild::" + method(caller), caller),
                 ("sample.lpr", "TBase::" + method(target), target), line)
                for caller, target, line in expected
            ], i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_pascal_forward_and_helper_ownership(self):
        source = (Path(__file__).parent / "fixtures/pascal/forward/sample.lpr").read_text()
        decl = "  TBase = class;"
        complete = "  TBase = class\n    procedure Walk;\n  end;"
        child = ("TChild", "extends", "TBase", 7, 10)
        tools = ("TTools", "references", "TBase", 7, 12)
        pair = ("TExtra", "references", "TPair", 15, 18)
        wanted = [child, tools, pair]
        self.put("other.pas", "unit Other; interface type TBase = class end; implementation end.")
        for i, (body, expected) in enumerate([
            (source, wanted),
            (source.replace(decl, ""), wanted),
            (source.replace(decl, "  TBase = class end;"), [pair]),
            (source.replace(decl, decl + " TBase = class;"), [pair]),
            (source.replace(complete, "\n\n"), [pair]),
            (source.replace(decl, decl + " type"), [pair]),
            (source.replace("helper for TPair", "helper for TBase"), [child, tools]),
            (source.replace("class(TBase)", "class(TPair)"), [tools, pair]),
            (source.replace("helper for TBase", "helper for TPair"), [child, pair]),
            (source, wanted),
        ]):
            self.put("sample.lpr", body)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[4], s[5]) for s in before["symbols"]}
            got = [(q[x][0], k, q[y][0], q[y][1], line)
                   for path, x, y, k, line, _ in before["edges"]
                   if path == "sample.lpr" and k in ("extends", "references")
                   and q[x][0] in ("TChild", "TTools", "TExtra")]
            self.assertCountEqual(got, expected, i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_pascal_unit_calls(self):
        for file in (Path(__file__).parent / "fixtures/pascal/units").iterdir():
            self.put(file.name, file.read_text())
        cli(self.root, "index")
        data = canonical(self.root)
        sym = {s[0]: (s[1], s[4]) for s in data["symbols"]}

        def uses(kind):
            return sorted((sym[x], line, sym[y]) for _, x, y, k, line, _ in data["edges"] if k == kind)

        tick = ("mathops.pas", "Tick")
        other = ("other.pas", "Tick")
        gain = ("mathops.pas", "Gain")
        relay = ("adapter.pas", "Relay")
        main = ("sample.lpr", "sample.lpr")
        work = ("sample.lpr", "Work")
        self.assertEqual(uses("calls"), sorted([
            (relay, 9, other), (relay, 10, tick), (relay, 11, other), (relay, 12, gain),
            (gain, 10, ("mathops.pas", "Local")),
            (work, 5, tick), (work, 6, gain), (work, 7, tick), (work, 8, gain),
            (work, 9, other), (work, 10, relay), (main, 13, work), (main, 14, tick),
            (main, 15, gain), (main, 16, tick), (main, 16, tick),
        ]))
        adapter = ("adapter.pas", "adapter.pas")
        math = ("mathops.pas", "MathOps")
        unit = ("other.pas", "Other")
        self.assertEqual(uses("imports"), sorted([
            (adapter, 3, math), (adapter, 6, unit), (main, 2, math), (main, 2, unit),
            (main, 2, ("adapter.pas", "Adapter")),
        ]))

    def test_pascal_broken_body_preserves_unit_not_dispatch(self):
        self.put("demo.dpr", "program Demo; uses One; begin Tick; end.")
        valid = "unit One; interface procedure Tick; implementation procedure Tick; begin end; end."
        broken = valid.replace("begin end", "begin x := ; end")
        for i, body in enumerate([broken, valid, broken, valid]):
            self.put("one.pas", body)
            result = cli(self.root, "sync" if i else "index")
            self.assertEqual(result["incomplete"], int(body == broken))
            data = canonical(self.root)
            q = {s[0]: s[4] for s in data["symbols"]}
            got = [(k, q[y]) for p, _, y, k, _, _ in data["edges"]
                   if p == "demo.dpr" and k in ("calls", "imports")]
            expected = [("imports", "One")]
            if body == valid:
                expected.append(("calls", "Tick"))
            self.assertCountEqual(got, expected)
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))

    def test_pascal_unit_scope_and_invalidation(self):
        origin = "unit One; interface procedure Tick; implementation procedure Tick; begin end; end."
        other = origin.replace("One", "Two")
        self.put("one.pas", origin)
        self.put("other/one.pas", origin)
        self.put("two.pas", other)
        self.put("decoy.ts", "function Tick() {}")

        def verify(units, body, expected, local="", initial=False):
            self.put("demo.dpr", f"program Demo; uses {units}; {local} begin {body} end.")
            cli(self.root, "index" if initial else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[4]) for s in before["symbols"]}
            seen = sorted(q[y] for p, _, y, k, _, _ in before["edges"]
                          if p == "demo.dpr" and k == "calls")
            self.assertEqual(seen, sorted((f, "Tick") for f in expected))
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

        one, two = "one.pas", "two.pas"
        verify("One, Two", "Tick;", [two], initial=True)
        verify("Two, One", "Tick; TWO.tick; oNE.Tick;", [one, two, one])
        verify("One", "Two.Tick;", [])
        verify("One", "Tick(); One.Tick();", [one, one])
        verify("One", "Tick(1);", [])
        verify("One", "with obj do Tick;", [])
        verify("One", "", [], "procedure Work(Tick: TProc); begin Tick; end;")
        verify("One", "", [], "procedure Work(One: TObject); begin One.Tick; end;")
        verify("One", "Tick;", ["demo.dpr"], "procedure Tick; begin end;")
        verify("One, Two", "Tick;", [two])
        self.put("two.pas", other.replace("interface procedure Tick;", "interface"))
        verify("One, Two", "Two.Tick;", [])
        verify("One, Two", "Tick;", [one])
        self.put("two.pas", other.replace("procedure Tick;", "procedure Tick(x: integer);"))
        verify("One, Two", "Tick;", [])
        self.put("two.pas", other.replace("interface", "interface {$IFDEF X}"))
        verify("One, Two", "Tick;", [])
        self.put("two.pas", "unit Two; interface procedure Tick; implementation")
        verify("One, Two", "Tick;", [])
        (self.root / two).rename(self.root / "missing.pas")
        verify("One, Two", "Tick;", [])
        verify("One, Two", "One.Tick;", [one])
        self.put("two.pas", other)
        verify("One, Two", "Tick;", [two])
        self.put("two.pas", other.replace("unit Two", "unit Three"))
        verify("One, Two", "Tick;", [])
        self.put("two.pas", other)
        verify("One, Two", "Tick;", [two])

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

    def test_terraform_provider_bindings(self):
        fixture = Path(__file__).parent / "fixtures/terraform/providers"
        definitions = (fixture / "defs.tf").read_text()
        uses = (fixture / "use.tf").read_text()
        self.put("app/child/defs.tf", definitions)
        self.put("other/defs.tf", definitions)
        self.put("app/bad.tfvars", definitions)
        expected = [
            ("example_item.record", "provider.example.east", 1),
            ("data.example_item.shared", "provider.example", 2),
            ("module.app", "provider.example.west", 6),
            ("module.app", "provider.example.east", 7),
            ("module.app", "provider.example.east", 8),
        ]
        east = 'provider "example" { alias = "east" }'
        for i, (decl, src, extra, wanted) in enumerate([
            (definitions, uses, "", expected),
            (definitions, uses, east, expected[1:3]),
            (definitions.replace(east, ""), uses, "", expected[1:3]),
            (definitions.replace('"east"', 'upper("east")'), uses, "", expected[1:3]),
            (definitions.replace(east, 'provider "example" {\n alias = "east"\n alias = "west"\n}'), uses, "", expected[1:3]),
            (definitions, uses.replace("example.east", "example.east.id", 1), "", expected[1:]),
            (definitions, uses.replace("example.east", "example[0]", 1), "", expected[1:]),
            (definitions, uses.replace("example.east", "var.x ? example.east : example.west", 1),
             "", expected[1:]),
            (definitions, uses.replace("example.east", '"${example.east}"', 1), "", expected[1:]),
            (definitions, uses.replace("example.replica", "example.mirror"), "", expected[:2]),
            (definitions, uses.replace("example.mirror = example.east", "example.mirror = choose(example.east)"),
             "", expected[:2]),
            (definitions, uses.replace("example.east }", "example.east, provider = example.west }"), "", []),
            (definitions, uses + 'output "x" { value = provider.example }\n', "", expected),
            (definitions, uses, "", expected),
        ]):
            self.put("app/defs.tf", decl)
            self.put("app/use.tf", src)
            self.put("app/other.tf", extra)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[4]) for s in before["symbols"]}
            got = [(q[x], q[y], line) for path, x, y, kind, line, _ in before["edges"]
                   if kind == "references"]
            self.assertCountEqual(got, [(("app/use.tf", a), ("app/defs.tf", b), n)
                                        for a, b, n in wanted], i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_provider_legacy_and_invalid_aliases(self):
        for i, (name, alias, value, linked) in enumerate([
            ("Example", '"west"', "Example.west", False),
            ("bad_name", '"west"', "bad_name.west", False),
            ("example", '"west"', '"example.west"', True),
            ("example", '"west"', "(example.west)", True),
            ("example", '"west"', "example /* selected */ .west", True),
            ("example", '"${var.x}"', "example", False),
            ("example", 'upper("west")', "example.west", False),
            ("example", '"west"\n  alias = "other"', "example.west", False),
            ("example", '"west"', "example.west\n  provider = example", False),
            ("example", '"west"', "example.west", True),
        ]):
            self.put("providers.tf", 'provider "' + name + '" {\n  alias = ' + alias + '\n}')
            self.put("main.tf", 'resource "example_item" "record" {\n  provider = ' + value + '\n}')
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            self.assertEqual(self.edges(), {
                (("main.tf", "example_item.record"), ("providers.tf", "provider.example.west"), "references")
            } if linked else set(), i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_terraform_variable_file_is_not_a_module(self):
        self.put("app/out.tf", 'locals { values = aws_x.y[*].id }')
        self.put("app/torture.tfvars", 'resource "aws_x" "y" {}')
        self.put("app/leaf/item.tf", 'resource "aws_x" "y" {}')
        cli(self.root, "index")
        self.assertFalse(self.edges())
        self.put("app/item.tf", 'resource "aws_x" "y" {}')
        cli(self.root, "sync")
        self.assertEqual(self.edges(), {
            (("app/out.tf", "local.values"), ("app/item.tf", "aws_x.y"), "references")
        })
        after = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(after, canonical(self.root))

    def test_terraform_module_addresses_and_loop_scopes(self):
        fixture = Path(__file__).parent / "fixtures/terraform"
        out = (fixture / "module/out.tf").read_text()
        decl = (fixture / "module/vars.tf").read_text()
        expected = [line.split() for line in (fixture / "expected.txt").read_text().splitlines()]
        self.assertEqual(len(expected), 12)
        self.put("app/out.tf", out)
        self.put("app/leaf/vars.tf", decl)
        self.put("other/vars.tf", decl)
        self.put("app/test.tfvars", 'region = "dev"')
        for i, (file, contents, allowed) in enumerate([
            ("vars.tf", decl, None),
            ("dup.tf", decl, set()),
            ("dup.tf", 'locals { prefix = "conflict" }', {"local.rows", "module.worker",
                                                          "data.example_item.main", "example_item.main", "var.region"}),
            ("dup.tf", "", None),
            ("vars.tf", "", set()),
            ("renamed.tf", decl, None),
        ]):
            if contents:
                self.put("app/" + file, contents)
            else:
                (self.root / "app" / file).unlink()
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: (s[1], s[4]) for s in before["symbols"]}
            got = [(q[x][1], q[y], line) for path, x, y, kind, line, _ in before["edges"]
                   if kind == "references" and path == "app/out.tf"]
            dest = "app/renamed.tf" if file == "renamed.tf" else "app/vars.tf"
            self.assertCountEqual(got, [(src, (dest, target), int(line))
                                        for src, target, line in expected
                                        if allowed is None or target in allowed], i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_terraform_dynamic_binding_and_missing_name(self):
        self.put("a.tf", 'locals { rows = [1] }\nvariable "value" {}\n')
        body = """resource "example_item" "main" {
  dynamic "var" {
    for_each = local.rows
    content {
      name = var.value
    }
  }
  dynamic "setting" {
    iterator = var
    for_each = local.rows
    content {
      name = var.value
    }
  }
  region = var.value
}
"""
        for i, (src, sites) in enumerate([
            (body, [(3, "local.rows"), (10, "local.rows"), (15, "var.value")]),
            (body.replace("iterator = var", "iterator = x"),
             [(3, "local.rows"), (10, "local.rows"), (12, "var.value"), (15, "var.value")]),
            (body.replace("local.rows", "local.missing"), [(15, "var.value")]),
            (body, [(3, "local.rows"), (10, "local.rows"), (15, "var.value")]),
        ]):
            self.put("b.tf", src)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            q = {s[0]: s[4] for s in before["symbols"]}
            got = [(line, q[y]) for path, x, y, kind, line, _ in before["edges"]
                   if kind == "references" and path == "b.tf"]
            self.assertCountEqual(got, sites, i)
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_terraform_damaged_attribute_preserves_sibling(self):
        broken = (Path(__file__).parent / "fixtures/terraform/damaged.tf").read_text()
        for i, (src, warning) in enumerate([
            (broken, 1),
            (broken.replace("🦊", "test"), 1),
            (broken.replace(" ]", ""), 0),
            (broken.replace('"🦊" ]', '["🦊" ]'), 0),
            (broken, 1),
        ]):
            self.put("case.tf", src)
            cli(self.root, "index" if i == 0 else "sync")
            before = canonical(self.root)
            self.assertEqual(cli(self.root, "status")["incomplete"], warning)
            self.assertEqual((self.root / "case.tf").read_text(), src)
            self.assertEqual([(s[4], s[5], s[6]) for s in before["symbols"] if s[2] == "class"],
                             [("example_item.record", 1, 6)])
            self.assertEqual(self.edges(), {
                (("case.tf", "output.size"), ("case.tf", "example_item.record"), "references")
            })
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))

    def test_terraform_partial_tree_is_not_clean(self):
        broken = (Path(__file__).parent / "fixtures/terraform/damaged.tf").read_text()
        for i, bad in enumerate([
            broken.replace("🦊", "${var.x}"),
            broken.replace(" ]", " ]]"),
            broken.replace(" ]", " ] // trailing comment"),
            broken.replace(" ]", " ]\n  another = ]"),
        ]):
            self.put("case.tf", bad)
            cli(self.root, "index" if i == 0 else "sync")
            self.assertEqual(cli(self.root, "status")["incomplete"], 1)
            before = canonical(self.root)
            self.assertFalse(any(r[3] == "tf_suffix" for r in before["refs"]))
            cli(self.root, "index")
            self.assertEqual(before, canonical(self.root))
        self.put("case.tf", broken.replace(" ]", ""))
        cli(self.root, "sync")
        self.assertEqual(cli(self.root, "status")["incomplete"], 0)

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
