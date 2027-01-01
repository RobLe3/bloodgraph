"""Audit added value edges against declaration changes in disposable Dart files."""
import argparse
from collections import Counter
import csv
import os
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory

from dart_imports import errors


def inventory(path):
    with path.open() as f:
        return Counter((Path(r["path"]).name, r["source_id"], r["target_id"], r["name"],
                        r["relation"], int(r["line"])) for r in csv.DictReader(f)
                       if r["engine"] == "bloodgraph" for _ in range(int(r["occurrences"])))


def audit(args):
    old, new = inventory(args.before), inventory(args.after)
    if old - new or not new - old:
        raise ValueError("lost sites or no new sites")
    added = sorted((new - old).elements())
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        root, home = base / "src", base / "home"
        root.mkdir()
        home.mkdir()
        env = dict(os.environ, HOME=str(home), DART_SUPPRESS_ANALYTICS="true")
        files = {f for f, *_ in added}
        for f in files:
            shutil.copyfile(args.root / f, root / f)
        dart = args.dart.resolve()
        baseline = set(errors(dart, root, env))
        decls = {}
        for file in files:
            path = root / file
            lines = path.read_text().splitlines(keepends=True)
            names = {r[3] for r in added if r[0] == file}
            for name in sorted(names):
                # Only simple, unique, column-one top-level declarations.
                pattern = re.compile(r"^\w+ (" + re.escape(name) + r")\(")
                (index,) = [i for i, line in enumerate(lines) if pattern.match(line)]
                decls[file, name] = index + 1
                lines[index] = pattern.sub(lambda m: m[0].replace(name + "(", "removed_" + name + "("),
                                           lines[index])
            path.write_text("".join(lines))
        changed = set(errors(dart, root, env)) - baseline
        result = []
        for f, src, dst, name, kind, n in added:
            if kind != "references" or not dst.startswith("function:"):
                raise ValueError("unexpected edge")
            line = (args.root / f).read_text().splitlines()[n - 1]
            # A quoted key and its value can have the same spelling.
            # Require exactly one whole token with a new analyzer error
            # at its UTF-16 position, never a substring or an unmarked key.
            tokens = re.finditer(r"(?<![\w$])" + re.escape(name) + r"(?![\w$])", line)
            columns = [len(line[:m.start()].encode("utf-16-le")) // 2 + 1 for m in tokens]
            (column,) = [c for c in columns if (f, n, c, "UNDEFINED_IDENTIFIER") in changed]
            result.append((f, src, dst, name, decls[f, name], n, column))
        if len({(f, n, c) for f, *_, n, c in result}) != len(added):
            raise ValueError("reuse of analyzer span")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("dart", "root", "before", "after"):
        parser.add_argument(key, type=Path)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["source", "source_id", "target_id", "name", "declaration", "line", "column"])
    writer.writerows(audit(parser.parse_args()))
