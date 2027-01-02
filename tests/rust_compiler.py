"""Small independent Rust MIR oracle for the dependency-free Paint fixture."""

from collections import Counter
import argparse
import os
import sys
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess as sp
from contextlib import closing
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "dist/bloodgraph"


def calls(mir):
    # Textual MIR is unstable. Fail on unfamiliar syntax or an incomplete
    # fixture rather than treating an unreadable graph as an empty one.
    found = Counter()
    generic = []
    caller = None
    for line in mir.splitlines():
        if line.startswith("fn "):
            caller = line[3:].split("(")[0]
            if "<impl at " in caller:
                owner = re.search(r"\(_1: &(\w+)\)", line)
                if not owner:
                    raise ValueError("unrecognized method owner")
                caller = owner[1] + "::" + caller.split("::")[-1]
        elif " -> [return:" in line:
            m = re.fullmatch(r"\s*_\d+ = (.+?)\(.*\) -> \[return: .+\];", line)
            if not m or not caller:
                raise ValueError("unrecognized call in compiler evidence")
            target = m[1]
            trait = re.fullmatch(r"<(\w+) as Paint>::paint", target)
            if trait:
                if trait[1] == "T":
                    generic.append(caller)
                    continue
                target = trait[1] + "::paint"
            if target.startswith("painter::"):
                file, target = "src/painter.rs", target.split("::", 1)[1]
            elif target.startswith("Ink::"):
                file = "src/painter.rs"
            elif re.fullmatch(r"(?:Brush::)?\w+", target):
                file = "src/lib.rs"
            else:
                raise ValueError("unrecognized fixture target")
            found[caller, target, file] += 1
    if generic != ["render"] or len(found) != 11 or sum(found.values()) != 12:
        raise ValueError(
            f"review fixture or rustc MIR format: {len(found)}, {sum(found.values())}, {generic}"
        )
    return found


def reference(cmd, root, expected):
    work = root / "work"
    home = root / "home"
    home.mkdir(parents=True)
    shutil.copytree(
        ROOT / "tests/fixtures/rust",
        work,
        ignore=shutil.ignore_patterns("target", ".bloodgraph", ".codegraph"),
    )
    env = dict(
        os.environ,
        HOME=str(home),
        CODEGRAPH_TELEMETRY="0",
        CODEGRAPH_NO_DAEMON="1",
        CODEGRAPH_NO_UPDATE_CHECK="1",
    )
    sp.run(
        cmd + ["init", "--local-only", "-y", "."],
        cwd=work,
        env=env,
        capture_output=True,
        check=True,
        timeout=60,
    )
    with closing(
        sqlite3.connect(
            (work / ".codegraph/codegraph.db").as_uri() + "?mode=rw", uri=True
        )
    ) as db:
        db.execute("PRAGMA query_only=ON")
        rows = Counter(
            db.execute("""SELECT a.qualified_name,b.qualified_name,b.file_path
             FROM edges e JOIN nodes a ON a.id=e.source JOIN nodes b ON b.id=e.target
             WHERE e.kind='calls' AND a.qualified_name NOT IN ('dispatch','separate_imports')""")
        )
    # CodeGraph represents the generic bound and possible implementations as
    # call edges. Compare those separately rather than counting them as extras.
    dispatch = Counter(
        {
            ("render", "Paint::paint", "src/painter.rs"): 1,
            ("Paint::paint", "Brush::paint", "src/lib.rs"): 1,
            ("Paint::paint", "Ink::paint", "src/painter.rs"): 1,
        }
    )
    return rows - (dispatch + expected), (dispatch + expected) - rows


REFERENCES = {}


class RustCompiler(unittest.TestCase):
    def test_record_variant_creation_is_not_pattern_matching(self):
        source = """enum Mode { A, C { x: u32 } }
fn apply(mode: Mode) -> u32 {
    match mode {
        Mode::A => 0,
        Mode::C { x } => x,
    }
}
fn create(x: u32) -> Mode { Mode::C { x } }
#[cfg(any())]
fn disabled(x: u32) -> Mode { Mode::C { x } }
trait Store { fn put(&mut self, key: &str) {} }
struct Config { inner: Host }
struct Host;
struct Channel;
impl Host { fn store(&self) -> Channel { Channel } }
impl Channel { fn put(&mut self, key: &str) {} }
fn chains(s: &Config) { s.inner.store().put("k"); }
"""
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "probe"
            work.mkdir()
            (work / "lib.rs").write_text(source)
            out = root / "proof.mir"
            cmd = ["rustc", "-Awarnings", "--edition=2021", "--crate-type=lib",
                   "--emit=mir", "lib.rs", "-o", out]
            sp.run(cmd, cwd=work, check=True, timeout=30)
            mir = out.read_text()
            apply = mir.split("fn apply(", 1)[1].split("\n}", 1)[0]
            create = mir.split("fn create(", 1)[1].split("\n}", 1)[0]
            chains = mir.split("fn chains(", 1)[1].split("\n}", 1)[0]
            self.assertNotIn("fn disabled(", mir)
            self.assertIn("discriminant(", apply)
            self.assertNotIn(" = Mode::C {", apply)
            self.assertIn(" = Mode::C {", create)
            self.assertIn(" = Host::store(", chains)
            self.assertIn(" = Channel::put(", chains)
            sp.run([APP, "index"], cwd=work, check=True, capture_output=True)
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                rows = db.execute("""SELECT a.q,b.q,e.kind,e.line FROM edges e
                    JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
                    WHERE e.kind='instantiates' OR (a.q='chains' AND e.kind='calls')""").fetchall()
            self.assertCountEqual(rows, [("create", "Mode::C", "instantiates", 8),
                                         ("chains", "Host::store", "calls", 17),
                                         ("chains", "Channel::put", "calls", 17)])
            # A shared trait receiver is eligible before auto-borrowing
            # mutably for the inherent method. Never claim the latter.
            competing = source.replace("trait Store { fn put(&mut self",
                                       "trait Store { fn put(&self") + "impl Store for Channel {}\n"
            (work / "lib.rs").write_text(competing)
            sp.run(cmd, cwd=work, check=True, timeout=30)
            dispatch = out.read_text().split("fn chains(", 1)[1].split("\n}", 1)[0]
            self.assertIn(" = <Channel as Store>::put(", dispatch)
            sp.run([APP, "sync"], cwd=work, check=True, capture_output=True)
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                targets = db.execute("""SELECT b.q FROM edges e JOIN symbols a ON a.id=e.src
                    JOIN symbols b ON b.id=e.dst WHERE a.q='chains' AND e.kind='calls'""").fetchall()
            self.assertCountEqual(targets, [("Host::store",), ("Store::put",)])
            override = competing.replace("impl Store for Channel {}",
                "impl Store for Channel { fn put(&self, key: &str) {} }")
            (work / "lib.rs").write_text(override)
            sp.run(cmd, cwd=work, check=True, timeout=30)
            dispatch = out.read_text().split("fn chains(", 1)[1].split("\n}", 1)[0]
            self.assertIn(" = <Channel as Store>::put(", dispatch)
            sp.run([APP, "sync"], cwd=work, check=True, capture_output=True)
            with closing(sqlite3.connect(work / ".bloodgraph/index.sqlite")) as db:
                targets = db.execute("""SELECT b.q,b.start FROM edges e JOIN symbols a ON a.id=e.src
                    JOIN symbols b ON b.id=e.dst WHERE a.q='chains' AND e.kind='calls'""").fetchall()
            self.assertCountEqual(targets, [("Host::store", 15), ("Channel::put", 18)])
            (work / "lib.rs").write_text(source.replace("inner: Host", "retries: u32"))
            bad = sp.run(cmd, cwd=work, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("E0609", bad.stderr)

    def test_child_receiver_does_not_override_a_by_value_trait_method(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "probe"
            work.mkdir()
            (work / "types.rs").write_text(
                "pub struct Alpha;\nimpl Alpha { pub fn score(&self) -> i32 { 1 } }\n")
            trait = ("pub trait Own { fn score(self) -> i32; }\n"
                     "impl Own for types::Alpha { fn score(self) -> i32 { 3 } }\n")
            for extra, target in [("", "Alpha::score"), (trait, "<Alpha as Own>::score"),
                                  ("", "Alpha::score")]:
                (work / "lib.rs").write_text(
                    "mod types;\n" + extra +
                    "pub fn query(item: types::Alpha) -> i32 { item.score() }\n")
                out = root / "proof.mir"
                sp.run(["rustc", "--edition=2021", "--crate-type=lib", "--emit=mir",
                        "lib.rs", "-o", out], cwd=work, check=True, timeout=30)
                mir = out.read_text().split("fn query(", 1)[1].split("\n}", 1)[0]
                self.assertIn(f" = {target}(", mir)
                op = "sync" if (work / ".bloodgraph").exists() else "index"
                sp.run([APP, op], cwd=work, check=True, capture_output=True)
                with closing(sqlite3.connect(
                    (work / ".bloodgraph/index.sqlite").as_uri() + "?mode=ro&immutable=1", uri=True
                )) as db:
                    rows = db.execute("""SELECT b.q FROM edges e JOIN symbols a ON a.id=e.src
                        JOIN symbols b ON b.id=e.dst WHERE e.kind='calls' AND a.name='query'
                        AND b.path='types.rs'""").fetchall()
                self.assertEqual(rows, [] if extra else [("Alpha::score",)])

    def test_external_module_calls_follow_rustc_not_a_public_decoy(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "probe"
            work.mkdir()
            (work / "lib.rs").write_text(
                "mod jobs;\nmod spare;\n"
                "pub fn request() -> i32 { jobs::send() + jobs::send() }\n"
                "pub fn indirect() -> i32 { use spare as jobs; jobs::send() }\n"
                "pub fn disabled() { #[cfg(any())] jobs::send(); }\n"
                "pub fn later() -> i32 { let n = jobs::send(); use spare as jobs; n }\n"
            )
            (work / "jobs.rs").write_text("pub fn send() -> i32 { 3 }\n")
            (work / "spare.rs").write_text("pub fn send() -> i32 { 9 }\n")
            out = root / "proof.mir"
            sp.run(["rustc", "--edition=2021", "--crate-type=lib", "--emit=mir",
                    "lib.rs", "-o", out], cwd=work, check=True, timeout=30)
            mir = out.read_text()
            request = mir.split("fn request(", 1)[1].split("\n}", 1)[0]
            indirect = mir.split("fn indirect(", 1)[1].split("\n}", 1)[0]
            self.assertEqual(request.count(" = jobs::send() ->"), 2)
            self.assertIn(" = spare::send() ->", indirect)
            later = mir.split("fn later(", 1)[1].split("\n}", 1)[0]
            self.assertIn(" = spare::send() ->", later)
            disabled = mir.split("fn disabled(", 1)[1].split("\n}", 1)[0]
            self.assertNotIn("jobs::send()", disabled)
            sp.run([APP, "index"], cwd=work, check=True, capture_output=True)
            with closing(sqlite3.connect(
                (work / ".bloodgraph/index.sqlite").as_uri() + "?mode=ro&immutable=1", uri=True
            )) as db:
                rows = db.execute("""SELECT a.name,b.path,b.name,e.line
                    FROM edges e JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
                    WHERE e.kind='calls' AND b.name='send'""").fetchall()
            self.assertEqual(rows.count(("request", "jobs.rs", "send", 3)), 2)
            self.assertNotIn(("indirect", "jobs.rs", "send", 4), rows)
            self.assertNotIn(("request", "spare.rs", "send", 3), rows)
            self.assertFalse(any(row[0] == "disabled" for row in rows))
            self.assertCountEqual(rows, [("request", "jobs.rs", "send", 3)] * 2
                                  + [("indirect", "spare.rs", "send", 4),
                                     ("later", "spare.rs", "send", 6)])

    def test_local_values_are_not_runtime_calls(self):
        src = """#![allow(dead_code)]
struct Task { cost: u32 }
struct Plan { job: Task }
fn notify() {}
fn save(f: fn()) -> fn() { f }
fn prepare(input: &Task) -> Plan {
    let _callback = save(notify);
    Plan { job: Task { cost: input.cost } }
}
fn masked(notify: fn()) -> fn() { save(notify) }
"""
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            work = root / "probe"
            work.mkdir()
            (work / "lib.rs").write_text(src)
            out = root / "probe.mir"
            sp.run(
                ["rustc", "--edition=2021", "--crate-type=lib", "--emit=mir",
                 "lib.rs", "-o", out],
                cwd=work, check=True, timeout=30,
            )
            mir = out.read_text().split("fn prepare(", 1)[1]
            body, masked = mir.split("fn masked(", 1)
            self.assertRegex(body, r"^_1: &Task\) -> Plan")
            self.assertIn(" = Task { cost:", body)
            self.assertIn(" = Plan { job:", body)
            self.assertRegex(body, r" = notify as fn\(\)")
            self.assertNotIn(" = notify() ->", body)
            self.assertNotIn(" = notify as fn()", masked)
            sp.run([APP, "index"], cwd=work, check=True, capture_output=True)
            with closing(sqlite3.connect(
                (work / ".bloodgraph/index.sqlite").as_uri() + "?mode=ro&immutable=1", uri=True
            )) as db:
                rows = db.execute("""SELECT a.name,e.kind,b.name,e.line
                    FROM edges e JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
                    WHERE a.name IN ('prepare','masked') AND b.name IN ('notify','Task','Plan')
                    AND e.kind IN ('references','calls','instantiates')""").fetchall()
            self.assertCountEqual(rows, [
                ("prepare","references","Task",6), ("prepare","references","Plan",6),
                ("prepare","references","notify",7), ("prepare","instantiates","Plan",8),
                ("prepare","instantiates","Task",8),
            ])

    def test_module_and_method_calls(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            work = root / "fixture"
            shutil.copytree(
                ROOT / "tests/fixtures/rust",
                work,
                ignore=shutil.ignore_patterns("target", ".bloodgraph"),
            )

            def run(*cmd):
                return sp.check_output(cmd, cwd=work, text=True, timeout=60)

            manifest = json.loads(
                run(
                    "cargo",
                    "metadata",
                    "--format-version",
                    "1",
                    "--offline",
                    "--no-deps",
                )
            )
            (package,) = manifest["packages"]
            (target,) = package["targets"]
            self.assertEqual(package["dependencies"], [])
            self.assertEqual(Path(target["src_path"]), work / "src/lib.rs")
            dest = root / "compiled.mir"
            run(
                "rustc",
                "--edition=" + target["edition"],
                "--crate-type=lib",
                "--emit=mir",
                "-A",
                "dead_code",
                "src/lib.rs",
                "-o",
                dest,
            )
            expected = calls(dest.read_text())
            for label, cmd in REFERENCES.items():
                with self.subTest(reference=label):
                    self.assertEqual(
                        reference(cmd, root / label, expected), (Counter(), Counter())
                    )
            self.assertEqual(json.loads(run(APP, "index"))["incomplete"], 0)
            with closing(
                sqlite3.connect(
                    (work / ".bloodgraph/index.sqlite").as_uri() + "?mode=rw", uri=True
                )
            ) as db:
                db.execute("PRAGMA query_only=ON")
                actual = Counter(
                    db.execute("""SELECT a.q,b.q,b.path FROM edges e
                  JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst
                  WHERE e.kind='calls' AND a.q NOT IN ('dispatch','separate_imports')""")
                )
            self.assertEqual(
                (expected - actual, actual - expected), (Counter(), Counter())
            )
            self.assertEqual(json.loads(run(APP, "callees", "render", "--json")), [])
            self.assertEqual(
                [
                    x["qualified"]
                    for x in json.loads(run(APP, "needs", "render", "--json"))
                ],
                ["Paint::paint"],
            )
            self.assertEqual(
                sorted(
                    x["qualified"]
                    for x in json.loads(
                        run(APP, "implementations", "Paint::paint", "--json")
                    )
                ),
                ["Brush::paint", "Ink::paint"],
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", help="also compare both pinned CodeGraph builds")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    args = parser.parse_args()
    if args.node:
        REFERENCES.update(
            release=["codegraph"],
            development=[
                args.node,
                str(args.oracle.resolve() / "dist/bin/codegraph.js"),
            ],
        )
    unittest.main(argv=[sys.argv[0]])
