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
