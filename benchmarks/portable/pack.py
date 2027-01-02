"""Build the external kit from an explicit list, never from benchmark output trees."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "benchmarks/Bloodgraph-Benchmark.zip"
QUICK = "Bloodgraph-Quickcheck.zip"
REVIEWED = "d86b3b6bb388955ebd22ba91348cbd2f89317a3cc9c9796b81c936238fa41f79"
SCRIPTS = """cpp_constructors.py fixtures/cpp147/local.cpp fixtures/cpp147/shadows.cpp
competitive.py dense.py dispatch_sites.py edit_matrix.py edit_score.py
edits.py test_edit_score.py timing_guard.py language_cells.py
language_depth.py language_links.py mixed_sites.py mixed_sites.cjs m1.py pilot.py prepare.py questions.cjs quickcheck.py
score.py sdk-open.cjs test_m1.py""".split()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def members(root, quick):
    if digest(quick) != REVIEWED:
        raise ValueError("unrecognized Quickcheck archive")
    folder = root / "benchmarks"
    files = {QUICK: quick, "LICENSE": (root / "LICENSE").read_bytes()}
    for page in ("launch.html", "preview.html"):
        files[page] = (folder / page).read_bytes()
    for name in ("README.md", "__main__.py"):
        files[name] = (folder / "portable" / name).read_bytes()
    for name in SCRIPTS + ["dispatch/case." + ext for ext in
                           "dart ets go java pas py rb rs swift".split()]:
        files["benchmarks/" + name] = (folder / name).read_bytes()
    files["manifest.json"] = json.dumps({k: digest(v) for k, v in files.items()},
                                        sort_keys=True, indent=2).encode() + b"\n"
    return files


def package(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name, data in sorted(files.items()):
            # Stored bytes and fixed metadata make this independent of zlib and the host.
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quickcheck", type=Path, help="original reviewed ZIP, if bootstrapping")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.quickcheck:
        quick = args.quickcheck.read_bytes()
    else:
        with zipfile.ZipFile(ARCHIVE) as z:
            quick = z.read(QUICK)
    data = package(members(ROOT, quick))
    checksum = f"{digest(data)}  {ARCHIVE.name}\n".encode()
    companion = ARCHIVE.with_suffix(".zip.sha256")
    if args.check:
        if ARCHIVE.read_bytes() != data or companion.read_bytes() != checksum:
            raise SystemExit("external benchmark kit drift; rebuild with benchmarks/portable/pack.py")
    else:
        ARCHIVE.write_bytes(data)
        companion.write_bytes(checksum)
    print(checksum.decode(), end="")


if __name__ == "__main__":
    main()
