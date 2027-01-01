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
        expected = [("demo::Entry::run", "Service.java", "demo::Service::load", n) for n in (3, 4, 3)]
        self.package_graph(expected)
        duplicate = self.root / "Duplicate.java"
        duplicate.write_text("package demo; class Service {}")
        self.package_graph([])
        duplicate.unlink()
        for code in (source.replace("demo", "other"), source.replace("static", "private static"),
                     source.replace("static", ""), source[:-2]):
            provider.write_text(code)
            self.package_graph([])
        provider.write_text(source)
        self.package_graph(expected)
        provider.unlink()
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
        self.assertEqual([(r[1], r[3]) for r in rows], [(5, 3), (5, 4)])
        edited = src.replace("wrap(21); }\n int unknown", 'wrap("21"); }\n int unknown')
        self.assertEqual([r[3] for r in self.index("java", edited, "sync")], [3, 3])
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
