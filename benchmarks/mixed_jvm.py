"""Compile reduced cross-family controls. Never run generated classes."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

from jvm_objects import compilers
from language_depth import extract_graph
from m1 import references
from pilot import ROOT

PACKAGE = "com.example.torture"
SOURCES = {
    "Marker.java": """package com.example.torture;
@interface Marker {
    String value() default "";
}
""",
    "Provider.kt": """package com.example.torture
@Marker
class WidgetK(val size: Int)
object Registry {
    val instances = mutableListOf<WidgetK>()
    fun register(w: WidgetK) { instances.add(w) }
}
""",
    "Calls.scala": """package com.example.torture
class WidgetS {
    def send(): Unit = Registry.INSTANCE.register(new WidgetK(1))
}
""",
    "Shapes.kt": """package com.example.shapes
class Item : Marker
""",
    "Delegation.kt": """package com.example.torture
interface IFoo
private fun delegated(delegate: IFoo) = object : IFoo by delegate, Marker {}
""",
    "Invalid.scala": """package com.example.torture
class BadWidget {
    def render(): Unit = Registry.register(this)
    def reads(): Unit = Registry.register(null)
}
""",
}


def run(tools, root):
    jars = compilers(tools)
    env = {"HOME": str(root), "PATH": "", "LC_ALL": "C"}
    binaries = {name: shutil.which(name) for name in ("javac", "java", "javap")}
    if not all(binaries.values()):
        raise ValueError("JDK required")

    def execute(tool, *args, reject=False):
        result = sp.run([binaries[tool], *args], cwd=root, env=env, text=True,
                        timeout=45, capture_output=True)
        if (result.returncode != 0) != reject:
            raise ValueError(f"{tool}: {result.stderr}")
        return result.stderr if reject else result.stdout

    def compile_files(kotlin, *files, reject=False):
        main = "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler" if kotlin else "scala.tools.nsc.Main"
        cp = os.pathsep.join(str(j) for j in jars if j.name.startswith("scala-") != kotlin)
        libs = [str(j) for j in jars if j.name.startswith(("kotlin-stdlib-", "scala-library-"))]
        flags = ["-no-stdlib", "-no-reflect"] if kotlin else []
        return execute("java", "-Xmx512m", "-Duser.home=" + str(root), "-cp", cp, main,
                       *flags, "-classpath", os.pathsep.join([".", *libs]), "-d", ".",
                       *files, reject=reject)

    for name, source in SOURCES.items():
        (root / name).write_text(source)
    execute("javac", "--release", "17", "-proc:none", "-d", ".", "Marker.java")
    compile_files(True, "Provider.kt")
    compile_files(False, "Calls.scala")
    provider = execute("javap", "-v", "-classpath", ".", PACKAGE + ".WidgetK")
    body = execute("javap", "-c", "-classpath", ".", PACKAGE + ".WidgetS")
    if PACKAGE + ".Marker" not in provider or not all(pattern in body for pattern in (
        "Registry.INSTANCE:", "WidgetK.\"<init>\":(I)V", "Registry.register:(Lcom/example/torture/WidgetK;)V", "invokevirtual"
    )):
        raise ValueError("missing positive JVM controls")
    bad_kt = compile_files(True, "Shapes.kt", "Delegation.kt", reject=True)
    bad_scala = compile_files(False, "Invalid.scala", reject=True)
    # Compiler warnings contain local paths; retain only verified diagnostics.
    diagnostics = [s for s in (bad_kt + "\n" + bad_scala).splitlines() if ": error:" in s]
    if sorted(diagnostics) != sorted([
        "Delegation.kt:3:68: error: this type is final, so it cannot be extended.",
        "Shapes.kt:2:14: error: unresolved reference 'Marker'.",
        "Invalid.scala:3: error: value register is not a member of object com.example.torture.Registry",
        "Invalid.scala:4: error: value register is not a member of object com.example.torture.Registry",
    ]):
        raise ValueError(f"unverified negative controls: {diagnostics}")
    return dict(annotation=PACKAGE + ".Marker", call=PACKAGE + ".Registry.register",
                errors=sorted(diagnostics))


# The constructor and receiver use are distinct from the invocation.
# WidgetK starts at its annotation (line 2), not the class keyword.
EXPECTED = sorted([
    ("Calls.scala", "send", "calls", 3, "Provider.kt", "register", 6),
    ("Calls.scala", "send", "references", 3, "Provider.kt", "Registry", 4),
    ("Calls.scala", "send", "instantiates", 3, "Provider.kt", "WidgetK", 2),
    ("Provider.kt", "WidgetK", "decorates", 2, "Marker.java", "Marker", 2),
])


def score(sites):
    observed = Counter()
    for site in sites:
        key = tuple(site[k] for k in ("source_file", "source_name", "relation", "line",
                                      "target_file", "target_name", "target_line"))
        observed[key] += site["occurrences"]
    return dict(found=sorted((Counter(EXPECTED) & observed).elements()),
                missing=sorted((Counter(EXPECTED) - observed).elements()),
                extra=sorted((observed - Counter(EXPECTED)).elements(), key=str))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, required=True)
    parser.add_argument("--node", required=True)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--diagnose", action="store_true", help="retain failing candidate data")
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        print(json.dumps(run(args.tools, Path(work).resolve())))
    failed = []
    engines = references(args)
    for name, inputs in (("valid", ("Marker.java", "Provider.kt", "Calls.scala")),
                         ("with-errors", tuple(SOURCES))):
        with TemporaryDirectory() as work:
            base = Path(work).resolve()
            tree = base / "fixtures"
            tree.mkdir()
            files = {}
            for file in inputs:
                (tree / file).write_text(SOURCES[file])
                suffix = Path(file).suffix
                files[file] = (suffix, suffix)
            for engine, command in engines.items():
                sites = []
                graph = extract_graph(engine, command, tree, base, files, sites=sites, cross=True)
                paths = {p for (_, metric), paths in graph.items() if metric == "files" for p in paths}
                if paths != set(inputs):
                    raise ValueError("incomplete JVM inputs")
                declarations = {(row[4], row[2], row[5]) for (_, metric), rows in graph.items()
                                if metric == "declarations" for row in rows}
                if not all((file, name, line) in declarations
                           for *_, file, name, line in EXPECTED):
                    raise ValueError(f"{engine}: missing JVM destination")
                answer = score(sites)
                print(json.dumps(dict(engine=engine, layout=name, **answer)))
                if engine == "bloodgraph" and (answer["missing"] or answer["extra"]):
                    failed.append(name)
    if failed and not args.diagnose:
        raise SystemExit(f"JVM interop mismatch: {failed}")


if __name__ == "__main__":
    main()
