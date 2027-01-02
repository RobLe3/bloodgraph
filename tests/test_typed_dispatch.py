"""Call-site ownership, not just presence of a symbol with the right name."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from test_contracts import canonical, cli


class TypedDispatch(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def index(self, suffix, source, op="index"):
        (self.root / ("example." + suffix)).write_text(source)
        cli(self.root, op)
        data = canonical(self.root)
        nodes = {r[0]: (r[4], r[5]) for r in data["symbols"]}
        return sorted(
            (nodes[x][0], line, *nodes[y])
            for _, x, y, k, line, _ in data["edges"]
            if k == "calls"
        )

    def package_graph(self, expected):
        cli(self.root, "sync")
        graph = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(graph, canonical(self.root))
        symbols = {r[0]: (r[1], r[4], r[5]) for r in graph["symbols"]}
        observed = [
            (symbols[a][1], *symbols[b])
            for path, a, b, kind, _, _ in graph["edges"]
            if kind == "calls" and path != symbols[b][0]
        ]
        self.assertCountEqual(observed, expected)

    def test_rust_parameter_receiver_in_declared_child(self):
        caller = self.root / "lib.rs"
        provider = self.root / "types.rs"
        alt = self.root / "types/mod.rs"
        alt.parent.mkdir()
        entry = """mod types;
pub fn query(item: types::Alpha) -> i32 { item.score() + item.score() }
pub fn borrowed(item: &crate::types::Beta) -> i32 { item.score(1) }
fn wrong(item: types::Alpha) -> i32 { item.score(1) }
fn mask(item: types::Alpha) -> i32 { let item = other(); item.score() }
"""
        library = """pub struct Alpha;
impl Alpha {
 pub fn score(&self) -> i32 { 1 }
}
pub(crate) struct Beta;
impl Beta {
 pub(super) fn score(&self, n: i32) -> i32 { n }
}
"""
        a = [("query", "types.rs", "Alpha::score", 3)] * 2
        b = [("borrowed", "types.rs", "Beta::score", 7)]
        (self.root / "unrelated.rs").write_text(library)
        cli(self.root, "index")
        for code, types, expected in [
            (entry, library, a + b),
            (entry.replace("mod types;", ""), library, []),
            (entry.replace("mod types;", "#[cfg(unix)] mod types;"), library, []),
            (entry.replace("types::Alpha", "unknown::Alpha"), library, b),
            (entry.replace("types::Alpha", "types::Beta"), library,
             b + [("wrong", "types.rs", "Beta::score", 7)]),
            (entry, library.replace("pub struct", "struct"), b),
            (entry, library.replace("pub fn", "fn"), b),
            (entry, library.replace("pub fn", "#[cfg(unix)] pub fn"), b),
            (entry, library.replace("impl Alpha", "#[cfg(unix)] impl Alpha"), b),
            (entry, library.replace("impl Alpha", "impl Trait for Alpha"), b),
            (entry, library.replace("pub fn score(&self)", "pub fn score()"), b),
            (entry, library + "pub struct Alpha {}\n", b),
            (entry, library + "impl Alpha { pub fn score(&self) {} }\n", b),
            (entry, library, a + b),
        ]:
            caller.write_text(code)
            provider.write_text(types)
            self.package_graph(expected)
        alt.write_text(library)
        self.package_graph([])
        provider.unlink()
        self.package_graph([(q, "types/mod.rs", name, line) for q, _, name, line in a + b])
        alt.unlink()
        self.package_graph([])

    def test_cpp_detected_header_uses_qualified_evidence(self):
        src = """namespace api {
struct Item { int count() { return 7; } };
inline int score() { return 42; }
}
inline int read(api::Item *p) { return p->count() + api::score(); }
namespace other { int score(); struct Item { int count(); }; }
"""
        expected = [("read", 5, "api::Item::count", 2), ("read", 5, "api::score", 3)]
        for code, calls in [
            (src, expected),
            (src.replace("inline int score()", "long score(long); inline int score()"), expected[:1]),
            (src.replace("int count()", "long count(long); int count()"), expected[1:]),
            ("int plain(void) { return 1; }", []),
            (src, expected),
        ]:
            with self.subTest(code=code):
                self.assertEqual(self.index("h", code, "sync"), calls)
                data = canonical(self.root)
                self.assertEqual(data["files"][0][-1], "")
                cli(self.root, "index")
                self.assertEqual(data, canonical(self.root))

    def test_cpp_qualified_calls_and_typed_pointers(self):
        code = """namespace shop {
namespace costs {
inline int add(int x) { return x + 1; }
}
struct Cart { int price() { return 5; } };
}
extern "C" int sum() { return shop::costs::add(1) + shop::costs::add(2); }
int read(shop::Cart *cart) { return cart->price(); }
"""
        direct = [("sum", 7, "shop::costs::add", 3)] * 2
        pointer = [("read", 8, "shop::Cart::price", 5)]
        both = pointer + direct
        (self.root / "other.cpp").write_text(code.split('extern')[0])
        for src, expected in [
            (code, both),
            (code.replace("int add(", "int offset("), pointer),
            (code.replace("int price()", "int cost()"), direct),
            (code.replace("int price()", "int price(int n) { return n; } int price()"), direct),
            (code.replace("int add(", "int add(long); inline int add("), pointer),
            (code.replace("int add(", "int add(long x) {return 2;} inline int add("), pointer),
            (code.replace("shop::Cart *", "unknown::Cart *"), direct),
            (code.replace("return cart", "int *cart = nullptr; return cart"), direct),
            (code.replace("int price()", "int price(int n)"), direct),
            (code.replace("return cart->price()", "return sizeof(cart->price())"), direct),
            (code.replace("int price()", "virtual int price()"), direct),
            (code.replace("int price()", "private: int price()"), direct),
            (code.replace("int price()", "int price(void)"), both),
            (code, both),
        ]:
            with self.subTest(src=src):
                self.assertEqual(self.index("cpp", src, "sync"), expected)
                graph = canonical(self.root)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_cpp_objc_ivar_call_requires_implementation_and_instance(self):
        code = """namespace store {
struct Item { int count() { return 1; } };
}
__attribute__((objc_root_class))
@interface Cart
- (int)size;
@end
@implementation Cart {
    store::Item *_item;
}
- (int)size { return _item->count(); }
@end
"""
        expected = [("Cart::size", 11, "store::Item::count", 2)]
        for src, calls in [
            (code, expected),
            (code.replace("store::Item", "elsewhere::Item"), []),
            (code.replace("int count()", "int total()"), []),
            (code.replace("return _item", "int *_item; return _item"), []),
            (code.replace("- (int)", "+ (int)"), []),
            (code.replace(")size", ")size:(int *)_item"), []),
            (code.replace("store::Item *_item;", "store::Item *_other;"), []),
            (code, expected),
        ]:
            with self.subTest(src=src):
                self.assertEqual(self.index("mm", src, "sync"), calls)
                graph = canonical(self.root)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_objcpp_file_variable_does_not_own_following_methods(self):
        forms = (Path(__file__).parent / "fixtures/cpp-variables/owner.mm").read_text()
        for source in (forms, forms.replace("items", "quantities"), forms):
            calls = self.index("mm", source, "sync")
            self.assertEqual(calls, [("Cart::reset", 20, "billing::Price", 2)])
            data = canonical(self.root)
            self.assertIn(("regular", "function"), [(r[4], r[2]) for r in data["symbols"]])
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))

    def test_cpp_file_variables_are_not_function_prototypes_or_call_targets(self):
        forms = (Path(__file__).parent / "fixtures/cpp-variables/forms.cpp").read_text()
        expected = [(3, "integer"), (4, "bare"), (5, "assigned"), (6, "text"),
                    (7, "raw"), (8, "multi"), (8, "other"), (9, "handler")]
        extra = """int *get_data();
int (*factory())(int);
int local(int handler(int)) { int inner = 3; return handler(inner); }
int invoke() { return handler(4); }
int values[3];
int &ref = integer;
"""
        for source, variables in [
            (forms, expected),
            (forms + extra, expected + [(16, "values"), (17, "ref")]),
            (forms.replace("int *bare;", "int *bare();"), [r for r in expected if r[0] != 4]),
            (forms, expected),
        ]:
            self.index("cpp", source, "sync")
            data = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))
            self.assertCountEqual(
                [(r[5], r[3]) for r in data["symbols"] if r[2] == "variable"], variables,
            )
            names = {r[0]: (r[3], r[2], r[5]) for r in data["symbols"]}
            self.assertCountEqual(
                [(names[a][0], line, *names[b]) for _, a, b, k, line, _ in data["edges"]
                 if k == "calls"], [("run", 11, "compute", "function", 10)],
            )

    def test_cpp_linkage_aliases_are_types_not_variables(self):
        source = (Path(__file__).parent / "fixtures/linkage-aliases/aliases.cpp").read_text()
        expected = [(1, "Ticket"), (2, "Counter"), (3, "Normal"), (5, "InBlock"),
                    (6, "Wrapped"), (8, "Count"), (10, "Other")]
        for edit, aliases in [
            (source, expected),
            (source.replace("Count;", "Total;"), [(8, "Total") if i == 8 else (i, n)
                                                 for i, n in expected]),
            (source.replace("typedef unsigned Count;", "unsigned Count;"),
             [(i, n) for i, n in expected if i != 8]),
            (source, expected),
        ]:
            self.index("cpp", edit, "sync")
            data = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))
            symbols = [(r[5], r[3], r[2]) for r in data["symbols"]]
            self.assertCountEqual([(i, n) for i, n, k in symbols if k == "type_alias"], aliases)
            for i, n in aliases:
                self.assertNotIn((i, n, "variable"), symbols)
            self.assertIn((14, "usingIdentifier", "variable"), symbols)
            self.assertIn((15, "typedefName", "variable"), symbols)
            self.assertIn((4, "offset", "function"), symbols)
            names = {r[0]: r[3] for r in data["symbols"]}
            self.assertIn(("forward", 17, "serve"), [
                (names[a], line, names[b]) for _, a, b, k, line, _ in data["edges"] if k == "calls"
            ])

    def test_swift_tuple_invocations_are_not_named_calls(self):
        # Swift's type checker sees a tuple_element_expr, not a member
        # declaration. The receiver and argument still contain real calls.
        source = """func input() -> Int { 42 }
func double(_ value: Int) -> Int { value + value }
func operations() -> ((Int) -> Int, (Int) -> Int) { (double, double) }
struct Dispatch {
    func run() -> Int { operations().0(input()) }
    func other() -> Int { (operations().1)(input()) }
}
func nested() -> Int { ((operations().1))(input()) }
struct Filter { func scale(_ value: Int) -> Int { value * 2 } }
func filter() -> Filter { Filter() }
func normal() -> Int { filter().scale(input()) }
func chained() -> Int { operations().1(input()).signum() }
func projected() -> (Int) -> Int { operations().0 }
"""
        for slot in ("0", "1", None, "0"):
            changed = source.replace("operations().0(input())",
                                     f"operations().{slot}(input())" if slot else "double(input())")
            self.index("swift", changed, "sync")
            data = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(data, canonical(self.root))
            calls = [(line, name) for _, _, name, kind, line in data["refs"] if kind == "calls"]
            self.assertCountEqual(calls, [
                (5, "operations" if slot else "double"), (5, "input"),
                (6, "operations"), (6, "input"), (8, "operations"), (8, "input"),
                (10, "Filter"), (11, "filter"), (11, "scale"), (11, "input"),
                (12, "operations"), (12, "input"), (12, "signum"), (13, "operations"),
            ])
            slots = [(line, name) for _, _, name, kind, line in data["refs"]
                     if kind == "swift_tuple_call"]
            self.assertCountEqual(slots, [(6, "1"), (8, "1"), (12, "1")]
                                  + ([(5, slot)] if slot else []))
            names = {r[0]: r[3] for r in data["symbols"]}
            self.assertCountEqual(
                [(line, names[b]) for _, _, b, k, line, _ in data["edges"] if k == "calls"
                 and line in (5, 6, 8, 12, 13)],
                [(line, name) for line, name in calls if line in (5, 6, 8, 12, 13)
                 and name != "signum"],
            )

    def test_swift_static_target_and_parameter_roles_follow_edits(self):
        tree = Path(__file__).parent / "fixtures/swift-static"
        for file in tree.rglob("*.swift"):
            dst = self.root / file.relative_to(tree)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(file.read_text())
        provider = "Sources/Core/Prices.swift"
        basket = [(name, line, provider, "Basket::sum", 2) for name, line in
                  [("run", 1), ("twice", 4), ("twice", 4),
                   ("conditional", 8), ("guarded", 11), ("loop", 16)]]
        ship = [("ship", 5, provider, "Shipping::fee", 8),
                ("mixed", 20, provider, "Shipping::fee", 8)]
        instance = [(name, line, provider, "Discount::sum", 5) for name, line in
                    [("local", 3), ("conditional", 7), ("guarded", 12), ("loop", 15), ("mixed", 19)]]
        prices = (tree / provider).read_text()
        package = (tree / "Package.swift").read_text()
        full = basket + ship + instance
        rest = ship + instance
        for i, (file, contents, expected) in enumerate([
            (provider, prices, full),
            (provider, prices.replace("static func sum", "func sum"), rest),
            (provider, prices.replace("static func sum", "private static func sum"), rest),
            (provider, prices.replace("static func sum()", "static func sum(_ x: Int)"), rest),
            (provider, prices.replace("func sum() -> Int { 1 }", "static func sum() -> Int { 1 }"),
             basket + ship),
            (provider, None, []),
            (provider, prices, full),
            ("Sources/Core/Clash.swift", "typealias Basket = Discount", rest),
            ("Sources/Core/Clash.swift", "extension Basket { static func sum(_ x: Int) {} }", rest),
            ("Sources/Core/Clash.swift", None, full),
            ("Package.swift", package.replace('"Core"', '"Core", path: "Custom"'), []),
            ("Package.swift", None, []),
            ("Package.swift", package, full),
        ]):
            if contents is None:
                (self.root / file).unlink()
            else:
                (self.root / file).write_text(contents)
            cli(self.root, "sync" if i else "index")
            graph = canonical(self.root)
            sym = {r[0]: (r[1], r[4], r[5]) for r in graph["symbols"]}
            self.assertCountEqual([(sym[a][1], line, *sym[b]) for _, a, b, k, line, _ in
                                   graph["edges"] if k == "calls"], expected, i)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root), i)

    def test_swift_static_names_do_not_escape_an_unknown_binding(self):
        tree = Path(__file__).parent / "fixtures/swift-static"
        core = self.root / "Sources/Core"
        core.mkdir(parents=True)
        for file in ("Package.swift", "Sources/Core/Prices.swift"):
            (self.root / file).write_text((tree / file).read_text())
        ok = [("direct", "Sources/Core/Prices.swift", "Basket::sum", 2)]
        (core / "Client.swift").write_text("""
func direct() -> Int { Basket.sum() }
func local() -> Int { let Basket = Discount(); return Basket.sum() }
func opaque(_ Basket: any Billing) -> Int { Basket.sum() }
func closure(_ f: () -> Int) -> Int { let Basket = f; return Basket.sum() }
func unknown(_ source: Box<Discount>?) -> Int {
    if let Basket = source { return Basket.sum() }
    return 0
}
func bad(_ Basket: Basket) -> Int { Basket.sum() }
func value() -> () -> Int { Basket.sum }
func args() -> Int { Basket.sum(1) }
func read() -> Int { Discount.sum() }
""")
        cli(self.root, "index")
        self.package_graph(ok)
        (core / "Collision.swift").write_text("struct Basket {}")
        self.package_graph([])
        (core / "Collision.swift").unlink()
        self.package_graph(ok)

    def test_swift_static_and_instance_names_can_coexist(self):
        tree = Path(__file__).parent / "fixtures/swift-dual"
        for file in tree.rglob("*.swift"):
            dst = self.root / file.relative_to(tree)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(file.read_text())
        provider = "Sources/Core/Prices.swift"
        source = (tree / provider).read_text()
        static = [(name, provider, "Basket::sum", 2) for name in ("byType", "both")]
        instance = [(name, provider, "Basket::sum", 3) for name in ("byValue", "both")]
        cli(self.root, "index")
        for changed, expected in [
            (source, static + instance),
            (source.replace("static func sum() -> Int { 12 }", ""), instance),
            (source.replace("func sum() -> Int { 1 }", ""), static),
            (source.replace("static func", "func"), []),
            (source, static + instance),
        ]:
            (self.root / provider).write_text(changed)
            self.package_graph(expected)

    def test_swift_parameters_need_an_unambiguous_package_target(self):
        manifest = self.root / "Package.swift"
        source = """// swift-tools-version: 5.9
import PackageDescription
let package = Package(name: "Store", targets: [
    .target(name: "Core"),
    .target(name: "Other")
])
"""
        for name in ("Core", "Other"):
            (self.root / "Sources" / name).mkdir(parents=True)
        core = self.root / "Sources/Core"
        caller = core / "Caller.swift"
        provider = core / "Models/Types.swift"
        provider.parent.mkdir()
        entry = """func query(_ item: Alpha) -> Int {
    _ = item.score()
    return item.score()
}
func shadow(_ item: Alpha) -> Int { let item = Beta(); return item.score() }
func wrong(_ item: Beta) -> Int { return item.score(1) }
func callback(_ item: Alpha) { consume { item in item.score() } }
"""
        library = """public struct Alpha {
  public func score() -> Int { 1 }
}
struct Beta {
  func score() -> Int { 2 }
}
"""
        caller.write_text(entry)
        provider.write_text(library)
        (core.parent / "Other/Decoy.swift").write_text(library)
        cli(self.root, "index")
        a = [("query", "Sources/Core/Models/Types.swift", "Alpha::score", 2)] * 2
        b = [("query", "Sources/Core/Models/Types.swift", "Beta::score", 5)] * 2
        self.package_graph([])
        for config, main, types, expected in [
            (source, entry, library, a),
            (source, entry.replace("query(_ item: Alpha", "query(_ item: Beta"), library, b),
            (source.replace('"Core"', '"Elsewhere"'), entry, library, []),
            (source.replace('"Other"', '"Core"'), entry, library, []),
            (source.replace('"Core"', '"Core", exclude: ["Models"]'), entry, library, []),
            (source.replace('"Core"', 'getName()'), entry, library, []),
            (source + 'print("do not run")\n', entry, library, []),
            (source[:-4], entry, library, []),
            (source, entry, library.replace('public struct', 'private struct'), []),
            (source, entry, library.replace('public func', 'fileprivate func'), []),
            (source, entry, library.replace('public func', 'static func'), []),
            (source, entry, library.replace('score()', 'score(_ n: Int)'), []),
            (source, entry, library.replace('Alpha {', 'Alpha<T> {'), []),
            (source, entry, library + "struct Alpha {}\n", []),
            (source, entry, library, a),
        ]:
            manifest.write_text(config)
            caller.write_text(main)
            provider.write_text(types)
            self.package_graph(expected)
        alias = core / "Conflict.swift"
        alias.write_text("extension Alpha { func extra() {} }")
        self.package_graph(a)
        for conflict in ["typealias Alpha = Beta", "extension Alpha { func score() -> Int { 2 } }"]:
            alias.write_text(conflict)
            self.package_graph([])
        alias.unlink()
        self.package_graph(a)
        provider.unlink()
        self.package_graph([])
        provider.write_text(library)
        self.package_graph(a)
        manifest.unlink()
        self.package_graph([])

    def test_swift_optional_and_loop_bindings_do_not_leak(self):
        (self.root / "Package.swift").write_text(
            '// swift-tools-version: 5.9\nimport PackageDescription\n'
            'let package = Package(name: "Store", targets: [.target(name: "Core")])\n')
        core = self.root / "Sources/Core"
        core.mkdir(parents=True)
        (core / "Models.swift").write_text(
            "struct Alpha { func score() -> Int { 1 } }\n"
            "struct Beta { func score() -> Int { 2 } }\n")
        entry = """func query(_ item: Alpha, other b: Beta?) -> Int {
    if let item = b { return item.score() }
    return 0
}
func guarded(_ item: Alpha, _ b: Beta?) -> Int {
    guard let item = b else { return 0 }
    return item.score()
}
func loop(_ item: Alpha, _ b: [Beta]) -> Int {
    for item in b { return item.score() }
    return 0
}
func ok(_ item: Alpha) -> Int { return item.score() }
func fallback(_ item: Alpha, _ b: Beta?) -> Int {
    if let item = b { return item.score() } else { return item.score() }
}
func unknown(_ item: Alpha, _ b: Unknown?) -> Int {
    if let item = b { return item.score() }
    return item.score()
}
"""
        caller = core / "Caller.swift"
        caller.write_text(entry)
        cli(self.root, "index")
        a = ("Sources/Core/Models.swift", "Alpha::score", 1)
        b = ("Sources/Core/Models.swift", "Beta::score", 2)
        direct = [(name, *a) for name in ("ok", "fallback", "unknown")]
        scoped = [(name, *b) for name in ("query", "guarded", "loop", "fallback")]
        self.package_graph(direct + scoped)
        caller.write_text(entry.replace("Beta", "Alpha"))
        self.package_graph(direct + [(r[0], *a) for r in scoped])
        caller.write_text(entry)
        self.package_graph(direct + scoped)
        for marker in (self.root / "Package@swift-6.swift", core / "Package.swift"):
            marker.write_text("// unknown target selection")
            self.package_graph([])
            marker.unlink()
            self.package_graph(direct + scoped)

    def test_swiftpm_library_layout_does_not_merge_test_targets(self):
        manifest = self.root / "Package.swift"
        package = """// swift-tools-version: 6.4
// Generated library layout.
import PackageDescription
let package = Package(
    name: "Store",
    products: [
        .library(name: "Store", targets: ["Store"]),
    ],
    targets: [
        // Literal settings do not move source files.
        .target(name: "Store", swiftSettings: [
            .enableUpcomingFeature("ApproachableConcurrency"),
        ]),
        .testTarget(name: "StoreTests", dependencies: ["Store"]),
    ]
)
"""
        for rel in ("Sources/Store", "Tests/StoreTests", "Sources/StoreTests"):
            folder = self.root / rel
            folder.mkdir(parents=True)
            (folder / "Caller.swift").write_text("func ask(_ s: Entry) -> Int { s.read() }")
            (folder / "Model.swift").write_text("final class Entry { func read() -> Int { 1 } }")
        manifest.write_text(package)
        cli(self.root, "index")
        valid = [("ask", "Sources/Store/Model.swift", "Entry::read", 1)]
        self.package_graph(valid)
        for changed in (package.replace("swiftSettings:", "plugins:"),
                        package.replace('.target(name: "Store"', '.target(name: name'),
                        package.replace("swiftSettings:", 'path: "Elsewhere", swiftSettings:'),
                        package.replace('["Store"]', '[resolve()]'),
                        package + "package.targets = []\n"):
            manifest.write_text(changed)
            self.package_graph([])
        manifest.write_text(package)
        self.package_graph(valid)

    def test_unrelated_go_blank_imports(self):
        (self.root / "other").mkdir()
        (self.root / "other/same.go").write_text("package other\nfunc second() int { return 9 }\n")
        (self.root / "same.go").write_text(
            "package demo\nfunc first() int {return 1}\nfunc second() int {return 2}\n")
        caller = self.root / "entry.go"
        src = "package demo\n{}\nfunc run() int {{return first()+second()}}\n"
        caller.write_text(src.format(""))
        cli(self.root, "index")
        both = [("run", "same.go", name, i) for i, name in enumerate(("first", "second"), 2)]
        for decl, expected in [
            ("", both), ('import _ "demo/other"', both),
            ('import (\n _ "demo/other"\n _ `demo/one`\n)', both),
            ('import ext "demo/other"', both), ('import first "demo/other"', both[1:]),
            ('import . "demo/other"', []), ('import _ "C"', []),
            ('import (\n _ "demo/one"\n . "demo/other"\n)', []),
            ('import "demo/other"', []), ("", both),
        ]:
            caller.write_text(src.format(decl))
            self.package_graph(expected)

    def test_unrelated_java_single_type_import(self):
        (self.root / "Same.java").write_text(
            "package host; class Same {\nstatic int first(){return 1;}\n"
            "static int second(){return 2;}\nint value(){return 3;} }")
        caller = self.root / "Counter.java"
        src = ("package host;\n{}\nclass Counter {{ static int run(Same x) "
               "{{ return Same.first()+Same.second()+x.value(); }} }}")
        caller.write_text(src.format(""))
        cli(self.root, "index")
        both = [("host::Counter::run", "Same.java", "host::Same::"+name, i)
                for i, name in enumerate(("first", "second", "value"), 2)]
        for decl, expected in [
            ("", both), ("import rates.Remote;", both),
            ("import rates.Remote; import other.Same;", []),
            ("import rates.*;", []), ("import static rates.Remote.Same;", []),
            ("import rates.Remote; import static rates.Remote.fourth;", both),
            ("import rates.Same;", []), ("", both),
        ]:
            caller.write_text(src.format(decl))
            self.package_graph(expected)

    def test_unrelated_rust_lint_attribute(self):
        (self.root / "quarry.rs").write_text(
            "pub fn first() -> i32 {1}\npub fn second() -> i32 {2}\n")
        (self.root / "other.rs").write_text("pub fn second() -> i32 {3}\n")
        caller = self.root / "lib.rs"
        src = "\nmod quarry; mod other;\npub fn run() -> i32 {quarry::first()+quarry::second()}\n"
        caller.write_text(src)
        cli(self.root, "index")
        both = [("run", "quarry.rs", name, i) for i, name in enumerate(("first", "second"), 1)]
        for attr, expected in [
            ("", both), ("#![allow(non_snake_case)]", both),
            ("#![warn(dead_code, unused_imports)]", both),
            ("#![allow(dead_code)]\n#![cfg(test)]", []),
            ("#![cfg_attr(test, allow(dead_code))]", []), ("#![custom]", []),
            ('#[path = "other.rs"]', []), ("", both),
        ]:
            caller.write_text(attr + src)
            self.package_graph(expected)

    def test_imported_package_go(self):
        manifest = self.root / "go.mod"
        manifest.write_text("module sample.org/tally\n\ngo 1.22\n")
        rates = self.root / "rates"
        rates.mkdir()
        provider = rates / "charge.go"
        source = "package rates\nfunc Cost() int {return 1}\nfunc other() int {return 2}\n"
        provider.write_text(source)
        (self.root / "decoy").mkdir()
        (self.root / "decoy/charge.go").write_text(source)
        caller = self.root / "entry.go"
        src = ('package demo\nimport ext "sample.org/tally/rates"\n'
               'func run() int {return ext.Cost()+ext.Cost()}\n'
               'func hidden() int {return ext.other()}\n'
               'func shadow(ext Thing) int {return ext.Cost()}\n')
        caller.write_text(src)
        cli(self.root, "index")
        both = [("run", "rates/charge.go", "Cost", 2)] * 2
        self.package_graph(both)
        for text in ["module sample.org/other", "module sample.org/tally\nreplace x => ./x",
                     "module sample.org/tally\nmodule sample.org/tally", "not a module"]:
            manifest.write_text(text)
            self.package_graph([])
        manifest.unlink()
        self.package_graph([])
        manifest.write_text("module sample.org/tally\n")
        self.package_graph(both)
        nested = rates / "go.mod"
        nested.write_text("module sample.org/tally/rates\n")
        self.package_graph([])
        nested.unlink()
        self.package_graph(both)
        for text in [src.replace("ext.Cost()", "ext.Cost(1)"),
                     src.replace("tally/rates", "tally2/rates"),
                     src.replace("return ext.Cost()+", "ext := other(); return ext.Cost()+"),
                     src.replace("func run", 'import ext "other/rates"\nfunc run')]:
            caller.write_text(text)
            self.package_graph([])
        caller.write_text(src)
        provider.write_text(source.replace("Cost()", "Cost(i int)"))
        self.package_graph([])
        provider.write_text(source)
        self.package_graph(both)
        duplicate = rates / "other.go"
        duplicate.write_text(source)
        self.package_graph([])
        duplicate.write_text("package another\nfunc Extra() int {return 1}\n")
        self.package_graph([])
        duplicate.unlink()
        self.package_graph(both)
        workspace = self.root / "go.work"
        workspace.write_text("go 1.22\nuse .\n")
        self.package_graph([])
        workspace.unlink()
        self.package_graph(both)
        provider.unlink()
        self.package_graph([])

    def test_imported_package_java(self):
        for folder in ("host", "rates", "decoy"):
            (self.root / folder).mkdir()
        caller = self.root / "host/Entry.java"
        provider = self.root / "rates/Service.java"
        source = ("package rates; public class Service {\n"
                  " public static int cost(){return 1;}\n"
                  " public static int fee(){return 2;}\n}")
        provider.write_text(source)
        (self.root / "decoy/Service.java").write_text(source.replace("rates", "decoy"))
        src = ("package host; import rates.Service; import static rates.Service.fee;\n"
               "public class Entry {\n static int run(){return Service.cost()+fee();} }")
        caller.write_text(src)
        cli(self.root, "index")
        both = [("host::Entry::run", "rates/Service.java", "rates::Service::"+name, line)
                for name, line in (("cost", 2), ("fee", 3))]
        for text, expected in [
            (src, both), (src.replace("run()", "run(Object Service)"), both[1:]),
            (src.replace("int run", "int fee(){return 3;} static int run"), both[:1]),
            (src.replace("class Entry", "class Entry extends Base"), []),
            (src.replace("public class", "import decoy.Service; public class"), both[1:]),
            (src.replace("public class", "import static decoy.Service.fee; public class"), both[:1]),
            (src.replace("fee()", "fee(1)"), both[:1]), (src, both),
        ]:
            caller.write_text(text)
            self.package_graph(expected)
        for text in [source.replace("public class", "class"), source.replace("public static", "static"),
                     source.replace("rates", "other"), source.replace("static ", "")]:
            provider.write_text(text)
            self.package_graph([])
        provider.write_text(source)
        self.package_graph(both)
        # Class arity does not change static type import or owner uniqueness.
        provider.write_text(source.replace("Service {", "Service<T> {"))
        self.package_graph(both)
        duplicate = self.root / "rates/Duplicate.java"
        duplicate.write_text("package rates; class Service {}")
        self.package_graph([])
        duplicate.unlink()
        self.package_graph(both)
        provider.unlink()
        self.package_graph([])

    def test_go_package_scope(self):
        (self.root / "entry.go").write_text("""package demo
func run() int { return load()+load() }
func mask(load func() int) int { return load() }
func local() int { load := func() int {return 1}; return load() }
func nest() { f := func(load func() int) { load() }; _ = f }
func wrong() int {return load(1,2)}
""")
        (self.root / "alternate.go").write_text("""package demo
type Other struct{}
func (o Other) load() int { return 7 }
""")
        source = "package demo\nfunc load() int { return 2 }\n"
        provider = self.root / "provider.go"
        provider.write_text(source)
        (self.root / "nested").mkdir()
        (self.root / "nested/other.go").write_text(source)
        cli(self.root, "index")
        self.package_graph([("run", "provider.go", "load", 2)] * 2)
        duplicate = self.root / "alt.go"
        duplicate.write_text(source)
        self.package_graph([])
        duplicate.unlink()
        for code in (source.replace("demo", "other"), "//go:build dev\n\n"+source,
                     source.replace("load()", "load(x int)"), source[:-3]):
            provider.write_text(code)
            self.package_graph([])
        provider.write_text(source)
        for name in ("extra_test.go", "extra_linux.go", "extra.go"):
            provider = provider.rename(self.root / name)
            self.package_graph([("run", name, "load", 2)] * 2 if name == "extra.go" else [])
        provider.unlink()
        self.package_graph([])

    def test_java_same_file_records_and_provider_moves(self):
        client = """package shop;
class Tax {
 int charge(Rate r) { return r.percent() + r.adjusted() + r.percent(); }
 int unknown(Object r) { return r.percent(); }
 int wrong(Rate r) { return r.percent(3); }
 int array(Rate[] r) { return r.percent(); }
 int nested(Other r) { return r.adjusted(); }
}
"""
        implicit = "record Rate(int percent) { int adjusted() { return percent + 3; } }\n"
        explicit = """record Rate(int percent) {
 public int percent() { return this.percent; }
 int adjusted() { return percent + 3; }
}
"""
        plain = """final class Rate {
 int percent() { return 7; }
 int adjusted() { return 10; }
}
"""
        package = self.root / "shop"
        package.mkdir()
        entry = package / "Tax.java"
        peer = package / "Rate.java"
        duplicate = package / "Duplicate.java"
        other = "record Other(int percent) {}\n"
        def check(file, lines):
            cli(self.root, "sync")
            graph = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))
            nodes = {r[0]: (r[1], r[2], r[4], r[5]) for r in graph["symbols"]}
            got = [(nodes[a][2], site, *nodes[b]) for _, a, b, k, site, _ in graph["edges"]
                   if k == "calls"]
            self.assertCountEqual(got, [
                ("shop::Tax::charge", 3, "shop/" + file, "method", "shop::Rate::" + name, line)
                for name, line in zip(["percent", "adjusted", "percent"], lines)
            ])
        entry.write_text(client + implicit)
        cli(self.root, "index")
        for code, lines in [(implicit, [9]*3), (plain, [10,11,10]), (explicit, [10,11,10]),
                            (implicit + other, [9]*3), (implicit.replace("Rate", "Old"), []),
                            (implicit, [9]*3)]:
            entry.write_text(client + code)
            check("Tax.java", lines)
        duplicate.write_text("package shop; class Rate {}")
        check("Tax.java", [])
        duplicate.unlink()
        entry.write_text(client)
        for code, lines in [(implicit, [2]*3), (explicit, [3,4,3]), (plain, [3,4,3]),
                            (implicit.replace("Rate", "Old"), []), (implicit, [2]*3)]:
            peer.write_text("package shop;\n" + code)
            check("Rate.java", lines)
        peer.unlink()
        check("Rate.java", [])
        entry.write_text(client + implicit)
        check("Tax.java", [9]*3)

    def test_java_record_implicit_overloaded_and_varargs_accessors(self):
        src = """package shop;
record Rate(int percent, int... levels) {
 int percent(int bonus) { return percent + bonus; }
}
class Tax {
 int charge(Rate r) { return r.percent() + r.percent(1) + r.levels().length; }
}
"""
        for code, lines in [
            (src, [2,3,2]),
            (src.replace(" int percent(int", " public int percent() {return 1;}\n int percent(int"), [3,4,2]),
            (src.replace("\n int percent(int", " /* 🍎 */ int percent(int"), [2,2,2]),
            (src, [2,3,2]),
        ]:
            with self.subTest(code=code):
                line = code[:code.index("int charge")].count("\n") + 1
                calls = self.index("java", code, "sync")
                self.assertCountEqual(calls, [
                    ("shop::Tax::charge", line, "shop::Rate::" + name, start)
                    for name, start in zip(["percent", "percent", "levels"], lines)
                ])
                data = canonical(self.root)
                targets = {s[0]: (s[2], s[3], s[7]) for s in data["symbols"]}
                self.assertCountEqual([targets[b][:2] for _, _, b, k, _, _ in data["edges"]
                                       if k == "calls"],
                                      [("method", "percent")] * 2 + [("method", "levels")])
                self.assertEqual(len({b for _, _, b, k, _, _ in data["edges"] if k == "calls"}), 3)
                cli(self.root, "index")
                self.assertEqual(data, canonical(self.root))

    def test_java_local_types_and_shadowed_package_records(self):
        src = """package shop;
record Item(int n) { int twice(){return n*4;} }
class Client {
  int render(int value) {
    record Item(int n) { int twice(){return n*2;} }
    Item item = new Item(value);
    return item.twice() + item.n() + item.twice();
  }
  int other(int value) {
    record Item(int n) { int twice(){return n*3;} }
    var item = new Item(value);
    return item.twice();
  }
  int sibling(int value) {
    Item item = new Item(value);
    return item.twice();
  }
}
"""
        local = [("shop::Client::render", 7, "shop::Client::render::Item::" + name, 5)
                 for name in ("twice", "n", "twice")]
        other = ("shop::Client::other", 12, "shop::Client::other::Item::twice", 10)
        sibling = ("shop::Client::sibling", 16, "shop::Item::twice", 2)
        for text, expected in [
            (src, local + [other, sibling]),
            (src.replace("twice(){return n*2;", "twice(int x){return x*2;"), [local[1], other, sibling]),
            (src.replace("var item = new Item(value)", "var item = unknown(value)"), local + [sibling]),
            (src.replace("var item = new Item(value)", "var item = new other.Item(value)"), local + [sibling]),
            (src.replace("Item item =", "Item[] item ="), [other]),
            (src.replace("record Item(int n) { int twice(){return n*4;} }", ""), local + [other]),
            (src, local + [other, sibling]),
        ]:
            with self.subTest(text=text):
                self.assertCountEqual(self.index("java", text, "sync"), expected)
                graph = canonical(self.root)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_java_local_receiver_scopes(self):
        peer = self.root / "Item.java"
        peer.write_text("package shop; record Item(int n) { int twice(){ return n*4; } }")
        src = """package shop;
class Client {
 int choose(int v) {
  Item before = new Item(v);
  int result = 0;
  {
    record Item(int n) { public int n(){return 1;} int twice(){return n*3;} }
    Item a = new Item(v), b = new Item(4);
    result += a.twice() + b.n() + before.twice();
  }
  { Item a = new Item(v); result += a.twice(); }
  return result;
 }
}
"""
        name = "shop::Client::choose"
        local = [(name, 9, name + "::Item::" + method, 7) for method in ("twice", "n")]
        expected = local + [(name, site, "shop::Item::twice", 1) for site in (9, 11)]
        self.assertCountEqual(self.index("java", src), expected)
        for code, want in [("package shop; class Item {}", local),
                           ("package shop; class Item { int twice(){return 1;} }", expected)]:
            peer.write_text(code)
            self.assertCountEqual(self.index("java", src, "sync"), want)
            graph = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_java_parameterized_receiver_ownership(self):
        pair = "record Pair<A,B>(A first,B second) { A left(){return first;} }"
        client = """package shop;
class Client {
  String label(Pair<String,Integer> pair) { return pair.left()+pair.first(); }
  Object any(Pair<?,?> pair) { return pair.second(); }
  Object nested(Pair<Pair<String,Integer>, /*2*/ ?> p) { return p.first(); }
  Object stale(Pair<String> p) { return p.first(); }
  Object array(Pair<String,Integer>[] p) { return p.first(); }
  Object trailing(Pair<String,Integer> p[]) { return p.first(); }
  Object foreign(other.Pair<String,Integer> p) { return p.first(); }
  Object mask(Pair<String,Integer> p) { return p.left(1); }
  <Pair extends Other> Object shadow(Pair p) { return p.first(); }
}
"""
        package = self.root / "shop"
        package.mkdir()
        entry = package / "Client.java"
        entry.write_text(client)
        peer = package / "Pair.java"
        peer.write_text("package shop;\n" + pair)
        cli(self.root, "index")
        def expected(*sites):
            self.package_graph([("shop::Client::" + owner, "shop/Pair.java",
                                 "shop::Pair::" + member, 2) for owner, member in sites])
        sites = [("label", "left"), ("label", "first"), ("any", "second"), ("nested", "first")]
        expected(*sites)
        duplicate = package / "Duplicate.java"
        duplicate.write_text("package shop; class Pair<T> {}")
        expected()
        duplicate.unlink()
        for code, hits in [
            ("class Pair<A> { A first(){return null;} }", [("stale", "first")]),
            ("class Pair { int first(){return 0;} }", []),
            (pair, sites),
        ]:
            peer.write_text("package shop;\n" + code)
            expected(*hits)
        entry.write_text(client.replace("package shop;", "package shop; import other.Pair;"))
        expected()
        entry.write_text(client)
        expected(*sites)
        peer.unlink()
        expected()

    def test_java_local_nested_types_and_decoys(self):
        src = """package shop;
class Outer {
  class Item { int load(){return 4;} }
  record Detail(int n) { int twice(){return n*2;} }
}
class Item { int load(){return 7;} }
class Nested {
  private Outer.Detail detail;
  int read() { return detail.twice() + detail.n(); }
  int nested(Outer host) { var item = host.new Item(); return item.load(); }
  int direct(Outer.Item item) { return item.load(); }
  int local(Outer host) { Outer.Item item = host.new Item(); return item.load(); }
  int shadow(Outer host) { Item detail = new Item(); return detail.load(); }
}
"""
        inner = [("shop::Nested::"+caller, line, "shop::Outer::Item::load", 3)
                 for line, caller in enumerate(("nested", "direct", "local"), 10)]
        field = [("shop::Nested::read", 9, "shop::Outer::Detail::"+name, 4)
                 for name in ("twice", "n")]
        top = [("shop::Nested::shadow", 13, "shop::Item::load", 6)]
        for text, expected in [
            (src, inner+field+top),
            (src.replace("var item = host.new", "var item = unknown.new"), inner[1:]+field+top),
            (src.replace("Outer.Detail detail", "Outer.Detail[] detail"), inner+top),
            (src.replace("int read()", "int read(Object detail)"), inner+top),
            (src.replace("class Outer", "class Different"), top),
            (src.replace("class Item { int load(){return 4;", "class Item { int other(){return 4;"), field+top),
            (src, inner+field+top),
        ]:
            with self.subTest(text=text):
                self.assertCountEqual(self.index("java", text, "sync"), expected)
                graph = canonical(self.root)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_java_local_switch_group_does_not_bind_package_namesake(self):
        src = """package shop;
record Item(int n) { int load(){return n*4;} }
class Choice {
 int pick(int code) {
  switch(code){
   case 1:
    record Item(int n) { int load(){return n*2;} }
    { Item item = new Item(code); return item.load(); }
   default: return 0;
  }
 }
}
"""
        local = [("shop::Choice::pick", 8, "shop::Choice::pick::Item::load", 7)]
        package = [("shop::Choice::pick", 8, "shop::Item::load", 2)]
        for code, expected in [
            (src, local),
            (src.replace("{ Item item", "Item item").replace("item.load(); }", "item.load();"), local),
            (src.replace("record Item(int n) { int load(){return n*2;} }", ""), package),
            (src, local),
        ]:
            self.assertCountEqual(self.index("java", code, "sync"), expected)
            graph = canonical(self.root)
            cli(self.root, "index")
            self.assertEqual(graph, canonical(self.root))

    def test_java_static_self_field(self):
        src = """package shop;
class Decoy { int size(){return 7;} }
interface Measure { int size(); }
record Unit(int n) implements Measure {
  static final Unit ONE = new Unit(1), TWO = new Unit(2);
  public int size(){return n;}
}
class Constants {
  int value(){return Unit.ONE.size() + Unit.TWO.size() + Unit.ONE.n();}
}
"""
        size = ("shop::Constants::value", 9, "shop::Unit::size", 6)
        n = ("shop::Constants::value", 9, "shop::Unit::n", 4)
        expected = [size, size, n]
        for text, edges in [
            (src, expected),
            (src.replace("int value()", "int value(Decoy Unit)"), []),
            (src.replace("return Unit", "Decoy Unit = null; return Unit"), []),
            (src.replace("class Constants {", "class Constants { Decoy Unit;"), []),
            (src.replace("Unit.TWO", "Unit.UNKNOWN"), [size, n]),
            (src.replace("static final Unit", "static final Decoy"), []),
            (src.replace("static final Unit", "static final Unit[]"), []),
            (src.replace("TWO =", "TWO[] ="), [size, n]),
            (src.replace("static final Unit", "final Unit"), []),
            (src.replace("ONE =", "TWO ="), []),
            (src.replace("static final", "private static final"), []),
            (src, expected),
        ]:
            with self.subTest(text=text):
                self.assertCountEqual(self.index("java", text, "sync"), edges)
                graph = canonical(self.root)
                cli(self.root, "index")
                self.assertEqual(graph, canonical(self.root))

    def test_java_package_scope(self):
        (self.root / "Entry.java").write_text("""package demo;
class Entry {
 static int run() { return Service.load()+Service.load(4)+Service.load(); }
 static int mask(Other Service) { return Service.load(); }
 static int local() { Other Service = new Other(); return Service.load(); }
 static int unknown(Object obj) { return Service.load(obj); }
}
class Field { Other Service; int indirect() { return Service.load(); } }
class Child extends Field { int inherited() { return Service.load(); } }
""")
        (self.root / "Other.java").write_text("package demo; class Other { int load(){return 9;} }")
        source = """package demo;
class Service {
 static int load() { return 0; }
 static int load(int value) { return value; }
 static int load(long value) { return 8; }
}
"""
        provider = self.root / "Service.java"
        provider.write_text(source)
        (self.root / "nested").mkdir()
        (self.root / "nested/Service.java").write_text(source)
        cli(self.root, "index")
        # javap emits invokevirtual Other.load for both bindings named Service.
        # Changing the static class must not affect that independent call.
        instance = [("demo::Entry::" + name, "Other.java", "demo::Other::load", 1)
                    for name in ("mask", "local")]
        expected = instance + [("demo::Entry::run", "Service.java", "demo::Service::load", n) for n in (3, 4, 3)]
        self.package_graph(expected)
        duplicate = self.root / "Duplicate.java"
        duplicate.write_text("package demo; class Service {}")
        self.package_graph(instance)
        duplicate.unlink()
        for code in (source.replace("demo", "other"), source.replace("static", "private static"),
                     source.replace("static", ""), source[:-2]):
            provider.write_text(code)
            self.package_graph(instance)
        provider.write_text(source)
        self.package_graph(expected)
        provider.unlink()
        self.package_graph(instance)

    def test_java_parameter_receiver_is_not_a_class_qualifier(self):
        caller = self.root / "Caller.java"
        provider = self.root / "Types.java"
        entry = """package sample;
class Caller {
 int query(Alpha item) { return item.score() + item.score() + item.score(2L); }
 int unknown(Object item) { return item.score(); }
 int array(Alpha[] item) { return item.score(); }
 <Alpha> int generic(Alpha item) { return item.score(); }
}
"""
        library = """package sample;
class Alpha {
 int score() { return 1; }
 int score(int x) { return x; }
 int score(long x) { return 2; }
}
class Beta {
 int score() { return 3; }
 int score(long n) { return 4; }
}
"""
        def targets(name, *lines):
            return [("sample::Caller::query", "Types.java", f"sample::{name}::score", n) for n in lines]
        correct = targets("Alpha", 3, 3, 5)
        (self.root / "nested").mkdir()
        (self.root / "nested/Types.java").write_text(library)
        cli(self.root, "index")
        for code, types, wanted in [
            (entry, library, correct),
            (entry.replace("query(Alpha", "query(Beta"), library, targets("Beta", 8, 8, 9)),
            (entry, library.replace(" int score()", " private int score()"), targets("Alpha", 5)),
            (entry, library.replace(" int score()", " static int score()"), targets("Alpha", 5)),
            (entry, library.replace("sample", "foreign"), []),
            (entry, library + "class Alpha {}\n", []),
            (entry.replace("class Caller", "import other.Alpha; class Caller"), library, []),
            (entry, "", []),
            (entry, library, correct),
        ]:
            caller.write_text(code)
            provider.write_text(types)
            self.package_graph(wanted)
        provider.unlink()
        self.package_graph([])

    def test_go_parameter_receiver_needs_package_struct_and_method(self):
        caller = self.root / "caller.go"
        types = self.root / "types.go"
        methods = self.root / "methods.go"
        entry = """package sample
func query(item Alpha) int { return item.score() + item.score() }
func wrong(item Alpha) int { return item.score(1) }
func shadow(item Alpha) int { if ok { item := Beta{}; return item.score() }; return 0 }
func nested(item Alpha) { _ = func(item Beta) int { return item.score() } }
"""
        decl = "package sample\ntype Alpha struct{}\ntype Beta struct{}\n"
        source = """package sample
func (a *Alpha) score() int { return 1 }
func (b Beta) score() int { return 2 }
"""
        a = [("query", "methods.go", "Alpha::score", 2)] * 2
        b = [("query", "methods.go", "Beta::score", 3)] * 2
        (self.root / "nested").mkdir()
        (self.root / "nested/methods.go").write_text(source)
        (self.root / "nested/types.go").write_text(decl)
        cli(self.root, "index")
        for code, classes, body, wanted in [
            (entry, decl, source, a),
            (entry.replace("query(item Alpha", "query(item *Beta"), decl, source, b),
            (entry, decl, source.replace("score()", "score(n int)"),
             [("wrong", "methods.go", "Alpha::score", 2)]),
            (entry, decl, source.replace("sample", "foreign"), []),
            (entry, decl.replace("sample", "foreign"), source, []),
            (entry, decl + "type Alpha struct{}\n", source, []),
            (entry, decl, source + "func (Alpha) score() int { return 0 }\n", []),
            (entry, decl, "//go:build dev\n\n" + source, []),
            (entry, "", source, []),
            (entry, decl, source, a),
        ]:
            caller.write_text(code)
            types.write_text(classes)
            methods.write_text(body)
            self.package_graph(wanted)
        methods.rename(self.root / "methods_test.go")
        self.package_graph([])
        (self.root / "methods_test.go").rename(methods)
        self.package_graph(a)
        types.unlink()
        self.package_graph([])

    def test_java_overloads(self):
        src = """package probe;
class Converter {
 int wrap(String value) { return 7; }
 int wrap(int value) { return 9; }
 int read() { return wrap("1") + wrap(21); }
 int unknown(Object obj) { return wrap(obj); }
 int external(Other obj) { return obj.wrap(21); }
}
class Other { int wrap(int x) { return x; } }
"""
        rows = self.index("java", src)
        # javap: a call on Other must not select Converter.wrap, even
        # though the name, int argument and compilation unit all match.
        external = ("probe::Converter::external", 7, "probe::Other::wrap", 9)
        def local(line):
            return ("probe::Converter::read", 5, "probe::Converter::wrap", line)
        self.assertCountEqual(rows, [local(3), local(4), external])
        edited = src.replace("wrap(21); }\n int unknown", 'wrap("21"); }\n int unknown')
        self.assertCountEqual(self.index("java", edited, "sync"), [local(3), local(3), external])
        after = canonical(self.root)
        self.index("java", edited)
        self.assertEqual(after, canonical(self.root))

    def test_go_selector_and_shadow(self):
        src = """package store
type Cache struct{}
type Index struct{}
func (x Cache) Read() int {return 1}
func (x *Index) Read() int {return 2}
func run(a Cache, b *Index) int {return a.Read()+b.Read()}
func inner(a Cache) int {if ok { a := Index{}; return a.Read() }; return 0}
func viaCallback(a Cache) { f := func(a Index){ a.Read() }; _ = f }
"""
        self.assertEqual([r[3] for r in self.index("go", src)], [4, 5])
        edited = src.replace("run(a Cache", "run(a *Index")
        self.assertEqual([r[3] for r in self.index("go", edited, "sync")], [5, 5])
        after = canonical(self.root)
        self.index("go", edited)
        self.assertEqual(after, canonical(self.root))

    def test_rust_concrete_and_contract(self):
        src = """struct Map;
trait Open {fn get(&self) -> u8;}
impl Open for Map {fn get(&self) -> u8 {1}}
impl Map {fn get(&self) -> u8 {2}}
fn direct(m:&Map)->u8 {m.get()}
fn boxed(m:Box<Map>)->u8 {m.get()}
fn explicit(m:&Map)->u8 {Open::get(m)}
fn generic<T:Open>(m:&T)->u8 {m.get()}
"""
        self.assertEqual(
            {(r[1], r[3]) for r in self.index("rs", src)}, {(5, 4), (6, 4), (7, 3)}
        )
        edited = "struct Box<T>(T);\n" + src
        self.assertFalse(any(r[0] == "boxed" for r in self.index("rs", edited, "sync")))
        after = canonical(self.root)
        self.index("rs", edited)
        self.assertEqual(after, canonical(self.root))

    def test_rust_multiple_traits_stay_ambiguous(self):
        src = """struct Cache;
trait A { fn read(&self); }
trait B { fn read(&self); }
impl A for Cache { fn read(&self){} }
impl B for Cache { fn read(&self){} }
fn ambiguous(c:&Cache){ c.read() }
fn clear(c:&Cache){ B::read(c) }
"""
        self.assertEqual([r[3] for r in self.index("rs", src)], [5])


if __name__ == "__main__":
    unittest.main()
