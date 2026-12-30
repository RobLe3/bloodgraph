from pathlib import Path
import hashlib
import subprocess
from urllib.request import urlopen

g = Path(".build/grammar")
(g / "src").mkdir(exist_ok=True, parents=True)
base = "https://raw.githubusercontent.com/anomalyco/blood/c3b7430d145ebedb7248e0b92a86780d14c8c211/editors/tree-sitter/"
for path, digest in [
    ("grammar.js", "007a5a849c5c51ea44f922aa18b7c7f07eccc88c7fc68b976bda38326ef808f7"),
    (
        "src/scanner.c",
        "63b4bd8317f0d5f7c4eb933a6f0175ec2aeb244697b445eb07a72ac3d3705c5a",
    ),
]:
    p = g / path
    data = p.read_bytes() if p.exists() else urlopen(base + path, timeout=60).read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(path)
    if not p.exists():
        p.write_bytes(data)
if not (g / "src/parser.c").exists():
    subprocess.run(
        ["npx", "--yes", "tree-sitter-cli@0.25.10", "generate", "--abi", "14"],
        cwd=g,
        check=True,
    )
