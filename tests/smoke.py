"""Integration tests against the installed pair of native binaries, without Node."""

import json
import os
from pathlib import Path
import select
import sqlite3
import subprocess as sp
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "dist/bloodgraph"
SOURCES = {
    "src/math.rs": "pub fn twice(x: i32) -> i32 { x * 2 }\n",
    "src/main.rs": "mod math;\nuse crate::math::twice;\nfn rust_entry() -> i32 { twice(3) }\n",
    "a.blood": "namespace demo\npub fn inc(x: u64) -> u64 { x + 1 }\n",
    "b.blood": "namespace demo\npub fn blood_entry() -> u64 { inc(4) }\n",
    "api.ts": "export function add(x: number) { return x + 1 }\r\n",
    "ui.tsx": 'import {add as sum} from "./api";\nexport function Panel(){return <div>{sum(3)}</div>}\n',
    "render.jsx": "export function Banner(){return <h1>Title</h1>}\n",
    "util.js": "function initial(){ return 1 } function second(){return initial()}\n",
    "emoji.ts": "// two functions\r\n/*😀*/ function before() {} function after() {}\r\n",
    "types.ts": "class A { ping() {} } class B { ping() {} }\nfunction callA(a: A){a.ping()}\n",
    "receiver.ts": "class One { run(){this.send()} send(){} } class Two { send(){} }\n",
    "receiver.rs": "struct Foo; impl Foo { fn run(&self){ self.send(); Self::create(); } fn send(&self) {} fn create() {} } struct Bar; impl Bar { fn send(&self) {} }\n",
    "other.blood": "namespace other\npub fn inc(x: u64) -> u64 { x + 3 }\n",
    "cycle.ts": "function red(){blue()} function blue(){red()} function green(){blue()}\n",
}


class Workspace(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.env = dict(os.environ, PATH="", CODEGRAPH_MCP_TOOLS="")
        for path, body in SOURCES.items():
            f = self.root / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(body.encode())
        (self.root / ".codegraph").mkdir()
        (self.root / ".codegraph" / "marker.ts").write_text(
            "function privateMarker(){}"
        )
        (self.root / ".gitignore").write_text("omitted.ts\n")
        (self.root / "omitted.ts").write_text("function omitted(){}")
        (self.root / "link.ts").symlink_to(self.root / "api.ts")
        info = self.run_cli("index")
        self.assertEqual((info["files"], info["incomplete"]), (len(SOURCES), 0))

    def run_cli(self, *args, fail=False):
        result = sp.run(
            [APP, *args, "--json"],
            env=self.env,
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_graph(self):
        for target, caller in [
            ("twice", "rust_entry"),
            ("demo.inc", "blood_entry"),
            ("add", "Panel"),
            ("initial", "second"),
            ("A::ping", "callA"),
        ]:
            with self.subTest(target=target):
                self.assertEqual(
                    [x["name"] for x in self.run_cli("callers", target)], [caller]
                )
                self.assertEqual(
                    self.run_cli("callees", caller)[0]["id"],
                    self.run_cli("node", target)[0]["id"],
                )
        self.assertEqual(self.run_cli("callers", "B::ping"), [])
        self.assertEqual(
            {x["name"] for x in self.run_cli("impact", "red")}, {"blue", "green"}
        )

    def test_receiver_owner(self):
        for caller, targets in [
            ("Foo::run", {"Foo::send", "Foo::create"}),
            ("One::run", {"One::send"}),
        ]:
            with self.subTest(caller=caller):
                self.assertEqual(
                    {row["qualified"] for row in self.run_cli("callees", caller)},
                    targets,
                )
        self.assertEqual(self.run_cli("callers", "other.inc"), [])

    def test_paths(self):
        path = self.run_cli("path", "green", "red")
        self.assertEqual([x.split()[0] for x in path], ["green", "blue", "red"])
        self.assertEqual(self.run_cli("path", "red", "green"), [])
        self.assertIn("unique", self.run_cli("path", "ping", "red", fail=True))

    def test_locations(self):
        for name, path in [
            ("Banner", "render.jsx"),
            ("Panel", "ui.tsx"),
            ("inc", "a.blood"),
            ("rust_entry", "src/main.rs"),
            ("second", "util.js"),
        ]:
            self.assertEqual(self.run_cli("query", name)[0]["path"], path)
        for name, col in [("before", 7), ("after", 28)]:
            hit = self.run_cli("node", name)[0]
            self.assertEqual((hit["first"], hit["column"]), (2, col))
        self.assertEqual(self.run_cli("query", "omitted"), [])
        self.assertEqual(self.run_cli("query", "privateMarker"), [])
        self.assertEqual(self.run_cli("sync")["changed"], 0)

    def test_blood_service(self):
        for src in (ROOT / "tests/fixtures/blood/src").glob("*.blood"):
            (self.root / src.name).write_bytes(src.read_bytes())
        self.assertEqual(self.run_cli("sync")["incomplete"], 0)
        calls = self.run_cli("callees", "example.total")
        self.assertEqual(
            {row["qualified"] for row in calls},
            {"example.Counter.count", "example.Point.origin"},
        )
        self.assertEqual(len(self.run_cli("node", "example.Counter.Fixed.count")), 1)
        self.assertEqual(self.run_cli("callers", "example.Counter.Fixed.count"), [])

        def related(op, name):
            return [x["qualified"] for x in self.run_cli(op, "example." + name)]

        self.assertEqual(related("callees", "dispatch"), ["example.echo"])
        self.assertEqual(related("needs", "total"), ["example.Counter"])
        self.assertEqual(related("providers", "Counter"), ["example.Counter.Fixed"])
        self.assertEqual(related("providers", "main"), ["example.Counter.Fixed"])
        self.assertEqual(related("providers", "total"), [])
        self.assertEqual(related("fails", "measured"), ["example.InvalidSize"])
        self.assertCountEqual(
            related("callers", "measured"),
            ["example.reports zero", "example.client.charge"],
        )
        self.assertEqual(related("needs", "client.charge"), ["example.Counter"])
        self.assertEqual(related("fails", "client.charge"), ["example.InvalidSize"])
        self.assertEqual(
            related("providers", "frontend.display"), ["example.Counter.Fixed"]
        )
        self.assertFalse(related("callees", "measured"))
        self.assertEqual(
            related("implementations", "Counter"), ["example.Counter.Fixed"]
        )
        self.assertEqual(
            related("implementations", "Weight"), ["example.Weight_for_Parcel"]
        )
        self.assertEqual(
            related("implementations", "Weight.weight"),
            ["example.Weight_for_Parcel.weight"],
        )
        self.assertEqual(
            related("implementations", "Counter.count"), ["example.Counter.Fixed.count"]
        )
        self.assertFalse(related("callers", "Weight_for_Parcel.weight"))
        self.assertFalse(related("node", "weight"))
        (self.root / "types.blood").unlink()
        self.run_cli("sync")
        self.assertFalse(related("needs", "total"))
        self.assertFalse(related("implementations", "Counter"))

    def test_self_index(self):
        for folder, pattern in (("src", "*.blood"), ("native/src", "*.rs")):
            for src in (ROOT / folder).glob(pattern):
                (self.root / src.name).write_bytes(src.read_bytes())
        self.assertEqual(self.run_cli("sync")["incomplete"], 0)
        self.assertEqual(
            [
                step.split(" (")[0]
                for step in self.run_cli(
                    "path", "bloodgraph.main", "bloodgraph.respond"
                )
            ],
            [
                "bloodgraph.main",
                "bloodgraph.serve_cli",
                "bloodgraph.serve",
                "bloodgraph.handle",
                "bloodgraph.respond",
            ],
        )
        self.assertTrue(self.run_cli("node", "rust_bindings"))

    def test_edits(self):
        (self.root / "api.ts").write_text("export function changed() { return 9 }\n")
        self.assertIn("stale", self.run_cli("explore", "add", fail=True))
        (self.root / "a.blood").rename(self.root / "c.blood")
        (self.root / "src/math.rs").unlink()
        self.assertEqual(self.run_cli("sync")["changed"], 4)
        self.assertEqual(self.run_cli("callees", "Panel"), [])
        self.assertEqual(self.run_cli("callees", "rust_entry"), [])
        self.assertEqual(self.run_cli("callees", "blood_entry")[0]["path"], "c.blood")
        state = self.run_cli("status")
        self.run_cli("index")
        self.assertEqual(self.run_cli("status"), state)

    def test_reindex_old_extractor(self):
        with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            db.execute("PRAGMA user_version=1")
        self.assertIn("run sync", self.run_cli("status", fail=True))
        self.assertEqual(self.run_cli("sync")["changed"], len(SOURCES))
        self.assertEqual(self.run_cli("query", "blood_en")[0]["name"], "blood_entry")
        self.assertEqual(self.run_cli("sync")["changed"], 0)

    def test_rollback(self):
        with sqlite3.connect(self.root / ".bloodgraph/index.sqlite") as db:
            db.execute(
                "CREATE TRIGGER reject BEFORE INSERT ON symbols BEGIN SELECT RAISE(ABORT,'rollback test'); END"
            )
        (self.root / "api.ts").unlink()
        (self.root / "extra.js").write_text("export function extra() {}")
        self.assertIn("rollback test", self.run_cli("sync", fail=True))
        self.assertEqual(self.run_cli("query", "add")[0]["name"], "add")

    def test_mcp(self):
        for compat in [False, True]:
            with self.subTest(compat=compat):
                extra = ["--compat", "codegraph"] if compat else []
                with sp.Popen(
                    [APP, "serve", "--mcp", *extra],
                    cwd=self.root,
                    env=self.env,
                    stdin=sp.PIPE,
                    stdout=sp.PIPE,
                    text=True,
                ) as server:

                    def send(method, params, number=None):
                        message = {"jsonrpc": "2.0", "method": method, "params": params}
                        if number is not None:
                            message["id"] = number
                        server.stdin.write(json.dumps(message) + "\n")
                        server.stdin.flush()
                        if number is not None:
                            self.assertTrue(
                                select.select([server.stdout], [], [], 5)[0],
                                "server timeout",
                            )
                            reply = json.loads(server.stdout.readline())
                            self.assertEqual(reply["id"], number)
                            return reply["result"]

                    try:
                        version = "2024-11-05" if compat else "2025-06-18"
                        init = send(
                            "initialize",
                            {
                                "protocolVersion": version,
                                "capabilities": {},
                                "clientInfo": {"name": "smoke", "version": "1"},
                            },
                            1,
                        )
                        self.assertEqual(init["protocolVersion"], version)
                        send("notifications/initialized", {})
                        names = [t["name"] for t in send("tools/list", {}, 2)["tools"]]
                        prefix = "codegraph_" if compat else "bloodgraph_"
                        self.assertEqual(len(names), 1 if compat else 14)
                        self.assertTrue(all(n.startswith(prefix) for n in names))

                        def explore(root, n, **kwargs):
                            return send(
                                "tools/call",
                                {
                                    "name": prefix + "explore",
                                    "arguments": {
                                        "query": "inc",
                                        "projectPath": str(root),
                                        **kwargs,
                                    },
                                },
                                n,
                            )

                        self.assertIn(
                            "x + 1", explore(self.root, 3)["content"][0]["text"]
                        )
                        self.assertTrue(explore(self.root.parent, 4)["isError"])
                        self.assertIn("x + 1", explore(".", 5)["content"][0]["text"])
                        self.assertTrue(explore(".", 6, maxFiles=0)["isError"])
                        self.assertTrue(explore(".", 7, maxFiles=21)["isError"])
                        self.assertTrue(explore(".", 8, maxFiles="1")["isError"])
                        self.assertTrue(explore(".", 9, unexpected="x")["isError"])
                        src = self.root / "a.blood"
                        try:
                            src.write_text(SOURCES["a.blood"].replace("+ 1", "+ 9"))
                            self.assertTrue(explore(".", 10)["isError"])
                            (self.root / "z.ts").write_text(
                                "export function inc() { return 100 }"
                            )
                            self.run_cli("sync")
                            answer = explore(".", 11, maxFiles=1)["content"][0]["text"]
                            self.assertIn("x + 9", answer)
                            self.assertNotIn("z.ts", answer)
                            self.assertIn(
                                "z.ts",
                                explore(".", 12, maxFiles=2)["content"][0]["text"],
                            )
                        finally:
                            (self.root / "z.ts").unlink(missing_ok=True)
                            src.write_text(SOURCES["a.blood"])
                            self.run_cli("sync")
                    finally:
                        server.stdin.close()
                        server.wait(timeout=5)
                    self.assertEqual(server.returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
