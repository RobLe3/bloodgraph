"""Check object calls against compiler bytecode without running project code."""
import ast
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory
import zipfile

from edit_guards import ARCHIVE, ROOT, digest
from review_calls import arguments, compare


def fixtures(archive, language):
    if digest(archive) != ARCHIVE:
        raise ValueError("unrecognized archive")
    with zipfile.ZipFile(archive) as z:
        code = ast.parse(z.read("Bloodgraph-108-Evidence/testnext/probe_static.py"))
        rows = json.loads(gzip.decompress(z.read(ROOT + "languages.json.gz")))
    call, = [n for n in ast.walk(code) if isinstance(n, ast.Call) and
             isinstance(n.func, ast.Name) and n.func.id == "add" and n.args and
             isinstance(n.args[0], ast.Constant) and n.args[0].value == language]
    for variant in ("duplicate", "distinct"):
        files = {}
        for arg in call.args[1:4]:
            path, src = ast.literal_eval(arg)
            if variant == "distinct" and path.startswith("Reserve."):
                src = src.replace("commonStone", "commonStonex")
            files[path] = src.strip() + "\n"
        row, = [r for r in rows if r["language"] == language and r["variant"] == variant]
        if {p: hashlib.sha256(s.encode()).hexdigest() for p, s in files.items()} != row["bytes"]:
            raise ValueError("fixture identity mismatch")
        yield variant, files


def compilers(home):
    manifest = Path(__file__).with_name("jvm-compilers.sha256")
    jars = []
    for line in manifest.read_text().splitlines():
        sha, name = line.split()
        jar = (home / name).resolve()
        if digest(jar) != sha:
            raise ValueError(f"unexpected compiler dependency: {name}")
        jars.append(jar)
    return jars


def disassemble(tree, language, jars, *targets):
    java, javap = shutil.which("java"), shutil.which("javap")
    if not java or not javap:
        raise ValueError("JDK required")
    kotlin = language == "Kotlin"
    compiler = "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler" if kotlin else "scala.tools.nsc.Main"
    lib, = [str(j) for j in jars if j.name.startswith("kotlin-stdlib-" if kotlin else "scala-library-")]
    classpath = os.pathsep.join(str(j) for j in jars if j.name.startswith("scala-") != kotlin)
    with TemporaryDirectory() as td:
        cmd = [java, "-Xmx512m", "-Duser.home=" + td, "-cp", classpath, compiler]
        if kotlin:
            cmd += ["-no-stdlib", "-no-reflect"]
        cmd += ["-classpath", lib, "-d", td, *sorted(p.name for p in tree.iterdir())]
        sp.run(cmd, check=True, timeout=40, cwd=tree, env={"HOME": td, "PATH": ""})
        return sp.check_output([javap, "-p", "-c", "-classpath", td, *targets], text=True,
                               timeout=15, cwd=tree, env={"HOME": td, "PATH": ""})


def methods(code):
    # javap does not insert a blank line between adjacent class files.
    return re.split(r"(?m)(?=^  (?:public|private|protected) )", code)


def verify(tree, evidence, language, jars):
    evidence.mkdir()
    target = "marble.CounterKt" if language == "Kotlin" else "marble.Counter$"
    code = disassemble(tree, language, jars, target)
    (evidence / "bytecode.txt").write_text(code)
    observed = {}
    for block in methods(code):
        m = re.search(r"int (mint\w+)\(\);", block)
        if m:
            observed[m[1]] = re.findall(r"// Method ([^:]+):\(\)I", block)
    owner = "marble/Quarry" + ("$." if language == "Scala" else ".")
    if observed != {"mintHere": ["localStone"], "mintFresh": [owner+"freshStone"],
                    "mintNamed": [owner+"commonStone"], "mintValue": []}:
        raise ValueError(observed)


def scope(evidence, language, jars):
    folder = Path(__file__).resolve().parents[1] / "tests/fixtures/jvm" / language
    kotlin = language == "Kotlin"
    targets = (["ledger.UseKt", "store.AliasKt"] if kotlin else
               ["ledger.Display$", "ledger.Invoice$", "store.Alias$"])
    with TemporaryDirectory() as td:
        tree = Path(td)
        for stem in ("Alias", "Prices", "Use"):
            name = stem + (".kt" if kotlin else ".scala")
            shutil.copyfile(folder / name, tree / name)
        code = disassemble(tree, language, jars, *targets)
    (evidence / "scope.txt").write_text(code)
    observed = {}
    for block in methods(code):
        m = re.search(r"int (live|counted|quote|shadow|masked|bill)\(", block)
        if m:
            observed[m[1]] = re.findall(r"// Method ledger/([^:]+\.rate):\((I?)\)I", block)
    price = "Prices.rate" if kotlin else "Prices$.rate"
    expected = {key: [(price, "")] for key in ("live", "quote")}
    expected["counted"] = [(price, "I")]
    expected.update({key: [("Tariff.rate", "")] for key in ("shadow", "masked", "bill")})
    if observed != expected:
        raise ValueError(observed)


if __name__ == "__main__":
    args = arguments(__doc__)
    home = Path(os.environ["JVM_TOOLS"])
    jars = compilers(home)
    root = args.evidence
    root.mkdir()
    for lang, suffix in (("Kotlin", "kt"), ("Scala", "scala")):
        args.evidence = root / lang
        expected = Counter([("mintHere", "Counter."+suffix, "localStone"),
                            ("mintFresh", "Quarry."+suffix, "freshStone"),
                            ("mintNamed", "Quarry."+suffix, "commonStone")])
        compare(args, lambda z: fixtures(z, lang), lambda t, e: verify(t, e, lang, jars),
                "Counter."+suffix, expected, {"language": lang, "compilers": digest(
                    Path(__file__).with_name("jvm-compilers.sha256"))})
        scope(root / lang, lang, jars)
