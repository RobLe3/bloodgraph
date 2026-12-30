"""Next.js static routing: isolated projects, with optional live CodeGraph peers."""

import argparse
from contextlib import closing
import os
import sqlite3
import subprocess as sp
import sys
import unittest

from coexist import client
import test_contracts as common
from test_contracts import canonical, cli

REFERENCES = {}
DETAIL = "app/(catalog)/products/[sku]/page.tsx"
HANDLERS = "app/api/reports/[id]/route.ts"
HOME = "app/page.tsx"
CONFIG = "next.config.js"
FILES = {
    CONFIG: "export default {};",
    DETAIL: "export default function Detail(){return <article/>}",
    HOME: "export default function Home(){return <a href='/products/42'>Visit</a>}",
    HANDLERS: "export function GET(){return 1}\nexport const POST = () => 2",
    "pages/api/sales.ts": "export default function Sales(){return 3}",
    "pages/about/index.jsx": "export default function About(){return <div/>}",
    "app/@modal/page.tsx": "export default function NoPage(){return null}",
    "app/layout.tsx": "export default function Layout(){return null}",
}
EXPECTED = [
    ("/products/:sku", DETAIL, 1, "calls", "Detail"),
    ("GET /api/reports/:id", HANDLERS, 1, "references", "GET"),
    ("POST /api/reports/:id", HANDLERS, 2, "references", "POST"),
    ("/", HOME, 1, "calls", "Home"),
    ("/about", "pages/about/index.jsx", 1, "calls", "About"),
    ("ANY /api/sales", "pages/api/sales.ts", 1, "references", "Sales"),
]


NAVIGATION = {
    CONFIG: FILES[CONFIG],
    DETAIL: FILES[DETAIL],
    "app/support/page.tsx": "export default function Help(){return null}",
    "app/logout/page.tsx": "export default function Exit(){return null}",
    "app/page.tsx": """import { redirect } from 'next/navigation'
export default function Home() {
    return redirect('/support')
}
""",
    "components/top.tsx": """import {useRouter} from 'next/navigation'
import Link from 'next/link'
export function Go() {
    const router = useRouter()
    router.push('/logout')
    return <Link href={`/products/${sku}`}>Show</Link>
}
export const Menu = () => <a href={'/support?tab=about'}>Support</a>
export function Shop(){ return <Link href={{pathname:'/products/[sku]',query:{sku}}} /> }
export function Actions(){ const history = []; history.push('/logout') }
""",
}
TRANSITIONS = sorted(
    [
        ("Go", "/logout"),
        ("Go", "/products/:sku"),
        ("Home", "/support"),
        ("Menu", "/support"),
        ("Shop", "/products/:sku"),
    ]
)


def inspect(root, native=True):
    database = root / (
        ".bloodgraph/index.sqlite" if native else ".codegraph/codegraph.db"
    )
    table, source, dest, path, line = (
        ("symbols", "src", "dst", "path", "start")
        if native
        else ("nodes", "source", "target", "file_path", "start_line")
    )
    with closing(sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        edges = f" FROM {table} a LEFT JOIN edges e ON a.id=e.{source} LEFT JOIN {table} b ON b.id=e.{dest}"
        rows = db.execute(
            f"SELECT a.name,a.{path},a.{line},e.kind,b.name"
            + edges
            + " WHERE a.kind='route'"
        ).fetchall()
        links = db.execute(
            "SELECT a.name,b.name" + edges + " WHERE e.kind='navigates'"
        ).fetchall()
    return sorted(rows), sorted(links)


class Routes(unittest.TestCase):
    setUp = common.Contract.setUp
    put = common.Contract.put

    def peers(self, files):
        for label, cmd in REFERENCES.items():
            with self.subTest(reference=label):
                home = self.root / (".home-" + label)
                home.mkdir()
                project = self.root / (".proj-" + label)
                for file, source in files.items():
                    self.put(project / file, source)
                sp.run(
                    cmd + ["init", "--local-only", "-y", "."],
                    env=dict(
                        os.environ,
                        HOME=str(home),
                        CODEGRAPH_TELEMETRY="0",
                        CODEGRAPH_NO_DAEMON="1",
                        CODEGRAPH_NO_UPDATE_CHECK="1",
                    ),
                    cwd=project,
                    capture_output=True,
                    check=True,
                    timeout=60,
                )
                yield label, inspect(project, False)

    def test_navigation(self):
        for file, source in NAVIGATION.items():
            self.put(file, source)
        for label, (_, links) in self.peers(NAVIGATION):
            # Preserve the measured mistakes rather than treating a peer as truth.
            print(
                label,
                "missing",
                sorted(set(TRANSITIONS) - set(links)),
                "extra",
                sorted(set(links) - set(TRANSITIONS)),
            )
        cli(self.root, "index")
        self.assertEqual(inspect(self.root)[1], TRANSITIONS)
        self.put("components/top.tsx", "export const Menu = () => <a href='/logout'/>")
        cli(self.root, "sync")
        self.assertEqual(
            inspect(self.root)[1], [("Home", "/support"), ("Menu", "/logout")]
        )
        incremental = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(incremental, canonical(self.root))
        (self.root / CONFIG).unlink()
        cli(self.root, "sync")
        self.assertEqual(inspect(self.root), ([], []))
        self.put(CONFIG, FILES[CONFIG])
        cli(self.root, "sync")
        self.assertEqual(canonical(self.root), incremental)

    def test_compare(self):
        for file, source in FILES.items():
            self.put(file, source)
        for label, graph in self.peers(FILES):
            self.assertEqual(
                graph, (sorted(EXPECTED), [("Home", "/products/:sku")]), label
            )
        cli(self.root, "index")
        self.assertEqual(
            inspect(self.root), (sorted(EXPECTED), [("Home", "/products/:sku")])
        )
        self.assertEqual(
            cli(self.root, "callers", "Detail")[0]["name"], "/products/:sku"
        )
        self.assertEqual(
            cli(self.root, "query", "GET /api/reports/:id")[0]["kind"], "route"
        )
        self.assertIn(
            "GET()", cli(self.root, "node", "GET /api/reports/:id")[0]["body"]
        )
        self.assertEqual(cli(self.root, "callees", "/about")[0]["name"], "About")
        self.assertEqual(cli(self.root, "query", "/")[0]["kind"], "route")
        for op, query, expected in [
            ("handlers", "GET /api/reports/:id", "GET"),
            ("handlers", "/", "Home"),
            ("navigates", "Home", "/products/:sku"),
        ]:
            self.assertEqual([x["name"] for x in cli(self.root, op, query)], [expected])
        with client(
            [common.APP, "serve", "--mcp"],
            self.root,
            dict(os.environ, PATH=""),
            native=True,
        ) as send:
            names = {t["name"] for t in send.tools}
            for i, (op, q, want) in enumerate(
                [
                    ("handlers", "POST /api/reports/:id", "function POST"),
                    ("navigates", "Home", "/products/:sku"),
                ],
                3,
            ):
                tool = "bloodgraph_" + op
                self.assertIn(tool, names)
                answer = send(
                    "tools/call", dict(name=tool, arguments=dict(symbol=q)), i
                )
                self.assertIn(want, answer["content"][0]["text"])
        (self.root / DETAIL).unlink()
        self.put(
            HANDLERS, "// export function PUT(){}\nexport function GET() {return 1}"
        )
        cli(self.root, "sync")
        rows, links = inspect(self.root)
        self.assertEqual(links, [])
        self.assertEqual(len(rows), 4)
        self.assertIn(("GET /api/reports/:id", HANDLERS, 2, "references", "GET"), rows)
        updated = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(updated, canonical(self.root))
        (self.root / CONFIG).unlink()
        cli(self.root, "sync")
        self.assertEqual(inspect(self.root), ([], []))

    def test_neighbor_and_nested_helpers_do_not_navigate_for_page(self):
        self.put(CONFIG, FILES[CONFIG])
        self.put(DETAIL, FILES[DETAIL])
        self.put(
            HOME,
            """const Also = () => <a href='/products/42'/>; export default function Page(){
          function Other(){return <a href='/products/12'/>}
          return <div/>
        }""",
        )
        cli(self.root, "index")
        self.assertEqual(
            inspect(self.root)[1],
            [("Also", "/products/:sku"), ("Other", "/products/:sku")],
        )
        self.assertEqual(cli(self.root, "navigates", "Page"), [])

    def test_import_identity_shadowing_and_concrete_paths(self):
        for file in (CONFIG, DETAIL, "app/support/page.tsx", "app/logout/page.tsx"):
            self.put(file, NAVIGATION[file])
        self.put(
            "components/navigation.tsx",
            """
import {useRouter as useNext, permanentRedirect as leave} from 'next/navigation'
export function Route() {
    const nav = useNext()
    nav.replace('/logout?from=menu')
    nav.prefetch('/support/')
    { const nav = []; nav.push('/products/wrong') }
}
export function Redirect(){ return leave('/logout#details') }
export function Wrong(leave: Function){ return leave('/support') }
export function Shadow(useNext: Function){ const r = useNext(); r.push('/support') }
const emoji="🐝"; export function Component(){return <NextLink href={`/products/${sku}`} />}
export function Decoys(){
    return <><a href='//support'/><a href={url}/><Link href='/support' {...props}/>
        <Link href={{pathname:'/logout',...opts}}/><a href={`/supp${x}`}/>
        <a href='https://example.test/logout'/></>
}
""",
        )
        self.put(
            "components/fake.ts",
            "import {redirect} from './other'; export function Other(){redirect('/logout')}",
        )
        cli(self.root, "index")
        self.assertEqual(
            inspect(self.root)[1],
            [
                ("Component", "/products/:sku"),
                ("Redirect", "/logout"),
                ("Route", "/logout"),
                ("Route", "/support"),
            ],
        )
        self.put(
            "app/products/static/page.tsx",
            "export default function Static(){return null}",
        )
        cli(self.root, "sync")
        self.assertEqual(inspect(self.root)[1][0], ("Component", "/products/:sku"))
        (self.root / DETAIL).unlink()
        cli(self.root, "sync")
        self.assertNotIn("Component", [src for src, _ in inspect(self.root)[1]])

    def test_package_only_activation_and_fresh_reads(self):
        manifest = "projects/site/package.json"
        self.put("projects/site/" + DETAIL, FILES[DETAIL])
        self.put("projects/site/" + HOME, FILES[HOME])
        self.put("other/" + DETAIL, FILES[DETAIL])
        self.put(manifest, '{"name":"next"}')
        cli(self.root, "index")
        self.assertEqual(inspect(self.root), ([], []))
        self.put(manifest, '{"dependencies":{"next":"1"}}')
        cli(self.root, "sync")
        self.assertEqual(len(inspect(self.root)[0]), 2)
        with client(
            [common.APP, "serve", "--mcp", "--fresh"],
            self.root,
            dict(os.environ, PATH=""),
            native=True,
        ) as send:

            def read(seq):
                response = send(
                    "tools/call",
                    dict(name="bloodgraph_navigates", arguments=dict(symbol="Home")),
                    seq,
                )
                self.assertFalse(response.get("isError"))
                return response["content"][0]["text"]

            self.assertIn("/products/:sku", read(3))
            self.put(manifest, '{"dependencies":{"misc":"1"}}')
            self.assertEqual(read(4), "No matches.")
            self.put(manifest, '{"peerDependencies":{"next":"1"}}')
            self.assertIn("/products/:sku", read(5))
            (self.root / manifest).unlink()
            self.assertEqual(read(6), "No matches.")
        self.assertEqual(inspect(self.root), ([], []))

    def test_ambiguous_destinations_and_exact_precedence(self):
        for file in (CONFIG, HOME, DETAIL):
            self.put(file, FILES[file])
        self.put(
            "app/products/[code]/page.tsx",
            "export default function Other(){return null}",
        )
        cli(self.root, "index")
        self.assertEqual(inspect(self.root)[1], [])
        self.put(
            "app/products/42/page.tsx", "export default function Literal(){return null}"
        )
        cli(self.root, "sync")
        self.assertEqual(inspect(self.root)[1], [("Home", "/products/42")])
        self.put(
            "pages/products/42.jsx", "export default function Conflict(){return null}"
        )
        cli(self.root, "sync")
        self.assertEqual(inspect(self.root)[1], [])

    def test_scope_and_non_routes(self):
        for prefix in ("one", "two"):
            self.put(
                prefix + "/src/app/docs/[...all]/page.tsx",
                "export default function Docs(){return null}",
            )
        self.put(
            "one/src/app/@chat/page.tsx", "export default function Chat(){return null}"
        )
        self.put(
            "one/src/app/(.)profile/page.tsx",
            "export default function Profile(){return null}",
        )
        self.put(
            "one/src/app/page.tsx",
            """export default function Start(){
          const decoy = "<a href='/docs/x'>"; return <a href='/missing'>No</a>
        }""",
        )
        cli(self.root, "index")
        self.assertEqual(inspect(self.root), ([], []))
        self.put("one/next.config.ts", "export default {}")
        cli(self.root, "sync")
        rows, links = inspect(self.root)
        self.assertEqual([x[0] for x in rows], ["/", "/docs/:all*"])
        self.assertEqual(links, [])
        self.put(
            "one/src/app/page.tsx",
            """export default function Start(){return <a href='/docs/guide/start#edit'>Yes</a>}""",
        )
        cli(self.root, "sync")
        self.assertEqual(inspect(self.root)[1], [("Start", "/docs/:all*")])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node")
    args = parser.parse_args()
    if args.node:
        REFERENCES.update(
            release=["codegraph"],
            development=[
                args.node,
                common.APP.parents[1] / ".build/oracle/dist/bin/codegraph.js",
            ],
        )
    unittest.main(argv=[sys.argv[0]])
