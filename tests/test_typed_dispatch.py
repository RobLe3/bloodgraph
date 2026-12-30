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
