"""Static class ownership, including changes to the parent module."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_contracts import canonical, cli


class Inheritance(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def put(self, name, source):
        (self.root / name).write_text(source)

    def targets(self, symbol):
        return sorted(x["qualified"] for x in cli(self.root, "callees", symbol))

    def test_inherited_properties_and_methods_follow_declaring_module(self):
        self.put("service.ts", "export class Service { flush() {} }")
        self.put(
            "base.ts",
            """import type {Service as Channel} from './service'
export class Origin {
  constructor(protected sink: Channel) {}
  act() {}
  static prepare() {}
}
""",
        )
        self.put("bridge.ts", "export {Origin as Parent} from './base'")
        self.put(
            "consumer.ts",
            """import {Parent as Base} from './bridge'
class Channel {flush() {}}
class Middle extends Base {}
class Leaf extends Middle {
  constructor(sink: any){super(sink)}
  send(){this.sink.flush()}
  inherited(){this.act()}
  actAgain(){super.act()}
  static arm(){super.prepare()}
  bad(){super.prepare()}
  static badInstance(){this.act()}
}
class Override extends Base {
  act() { super.act() }
  run() { this.act() }
}
class Mask extends Base {
  sink: unknown
  run(){this.sink.flush()}
}
function use(leaf: Leaf){leaf.act()}
function act(){}
""",
        )
        cli(self.root, "index")
        for caller in ["Leaf::actAgain", "Leaf::inherited", "Override::act", "use"]:
            self.assertEqual(self.targets(caller), ["Origin::act"], caller)
        self.assertEqual(self.targets("Leaf::send"), ["Service::flush"])
        self.assertEqual(self.targets("Leaf::arm"), ["Origin::prepare"])
        self.assertEqual(self.targets("Override::run"), ["Override::act"])
        for caller in ["Mask::run", "Leaf::bad", "Leaf::badInstance"]:
            self.assertEqual(self.targets(caller), [], caller)
        self.put("bridge.ts", "export class Parent {act(){}}")
        cli(self.root, "sync")
        self.assertEqual(self.targets("Leaf::actAgain"), ["Parent::act"])
        self.assertEqual(self.targets("Leaf::send"), [])
        self.assertEqual(self.targets("Leaf::arm"), [])
        before = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(before, canonical(self.root))

    def test_javascript_super_and_arrow_ownership(self):
        self.put(
            "app.js",
            """function run(){}
class Parent {
  run(){}
  static factory(){}
}
class Derived extends Parent {
  run(){ super.run() }
  check(){
    const inner = () => this.run()
    function ordinary(){this.run()}
    return inner()
  }
  static load(){
    const nested = () => super.factory()
    return nested()
  }
}
class Unrelated { go(){this.run()} }
""",
        )
        cli(self.root, "index")
        for caller, wanted in [
            ("Derived::run", ["Parent::run"]),
            ("inner", ["Derived::run"]),
            ("nested", ["Parent::factory"]),
            ("ordinary", []),
            ("Unrelated::go", []),
        ]:
            self.assertEqual(self.targets(caller), wanted, caller)

    def test_reject_ambiguous_or_cyclic_parent(self):
        self.put("a.ts", "export class P { emit(){} }")
        self.put("b.ts", "export class P { emit(){} }")
        self.put("barrel.ts", "export * from './a'; export * from './b';")
        self.put(
            "test.ts",
            """import {P} from './barrel'
class A extends B { tryCycle(){this.emit()} }
class B extends A { emit(){} }
class C extends P { tryBarrel(){super.emit()} }
function emit(){}
""",
        )
        cli(self.root, "index")
        for caller in ["tryCycle", "tryBarrel"]:
            self.assertEqual(self.targets(caller), [], caller)


if __name__ == "__main__":
    unittest.main()
