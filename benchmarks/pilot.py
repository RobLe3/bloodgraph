"""Small end-to-end CLI comparison, NOT the M1 acceptance suite."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
import os
import shutil
import subprocess as sp
import sys
import sqlite3
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
PIN = "84428f9836c126e8fff812c0e4bb592d0bc3f13f"
CASES = [
    ("parseNameList", "src/index.ts", 172),
    ("parseSynthMinIntervalEnv", "src/index.ts", 187),
    ("databaseOpenFailureText", "src/mcp/tools.ts", 141),
    ("normalizeQuerySpelling", "src/mcp/tools.ts", 225),
    ("contract_info", "codegraph-kernel/src/lib.rs", 273),
    ("grammar_info", "codegraph-kernel/src/lib.rs", 292),
    ("generic_angle_re", "codegraph-kernel/src/rustlang.rs", 71),
    ("is_rust_ident", "codegraph-kernel/src/rustlang.rs", 1806),
]


def invoke(argv, work, home):
    start = perf_counter_ns()
    run = sp.run(
        argv,
        cwd=work,
        text=True,
        capture_output=True,
        timeout=600,
        env=dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_NO_UPDATE_CHECK="1",
            CODEGRAPH_TELEMETRY="0",
        ),
    )
    elapsed = (perf_counter_ns() - start) / 1e6
    if run.returncode:
        raise RuntimeError(f"{argv}: {run.stderr[-700:]} {run.stdout[-300:]}")
    return elapsed, run.stdout


def facts(work, bg, extensions=(".ts", ".rs")):
    """Only for the closed, disposable DBs produced by this trial."""
    path = work / (".bloodgraph/index.sqlite" if bg else ".codegraph/codegraph.db")
    wal = Path(str(path) + "-wal")
    if wal.exists() and wal.stat().st_size:
        raise RuntimeError("uncheckpointed index")
    with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
        nodes = set(
            db.execute(
                "SELECT id,kind,name,q,path,start,end,col FROM symbols"
                if bg
                else "SELECT id,kind,name,qualified_name,file_path,start_line,end_line,start_column FROM nodes"
            )
        )
        calls = set(
            db.execute(
                "SELECT src,dst FROM edges WHERE kind IN ('calls','callback_calls')"
                if bg
                else "SELECT source,target FROM edges WHERE kind='calls'"
            )
        )
    result = {}
    for ext in extensions:
        symbols = {r for r in nodes if r[4].endswith(ext)}
        ids = {r[0] for r in symbols}
        result[ext, "declarations"] = symbols
        result[ext, "calls"] = {r for r in calls if r[0] in ids}
    return result


def main():
    source = Path(os.environ.get("CODEGRAPH_SRC", ROOT.parent / "codegraph")).resolve()
    systems = {"bloodgraph": [str(ROOT / "dist/bloodgraph")], "release": ["codegraph"]}
    if len(sys.argv) > 1:
        systems["development"] = sys.argv[1:]
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        src = base / "source"
        src.mkdir()
        archive = sp.check_output(
            ["git", "-C", source, "archive", PIN, "src", "codegraph-kernel/src"]
        )
        sp.run(["tar", "-xf", "-", "-C", src], input=archive, check=True)
        for file in src.rglob("*"):
            if file.is_file() and file.suffix not in {".ts", ".rs"}:
                file.unlink()
        for name, path, line in CASES:
            if name not in (src / path).read_text().splitlines()[line - 1]:
                raise ValueError(f"source mismatch: {name}")
        print(
            json.dumps(
                {"corpus": PIN, "files": sum(p.is_file() for p in src.rglob("*"))}
            ),
            flush=True,
        )
        for trial, order in enumerate([list(systems), list(reversed(systems))]):
            for label in order:
                work = base / f"{trial}-{label}"
                home = base / f"home-{trial}-{label}"
                home.mkdir()
                shutil.copytree(src, work)
                bg = label == "bloodgraph"
                cmd = systems[label]
                init = ["index"] if bg else ["init", "--local-only", "-y", "."]
                elapsed, log = invoke(cmd + init, work, home)
                print(
                    json.dumps(
                        {
                            "trial": trial,
                            "engine": label,
                            "init_ms": elapsed,
                            "report": json.loads(log)
                            if bg
                            else log[-500:].replace(str(base), "<test-root>"),
                        }
                    ),
                    flush=True,
                )
                for name, path, line in CASES:
                    elapsed, raw = invoke(cmd + ["query", name, "--json"], work, home)
                    hits = json.loads(raw)
                    item = hits[0] if hits else {}
                    row = item if bg else item.get("node", {})
                    actual = [
                        row.get("name"),
                        row.get("path" if bg else "filePath"),
                        row.get("first" if bg else "startLine"),
                    ]
                    print(
                        json.dumps(
                            {
                                "trial": trial,
                                "engine": label,
                                "query": name,
                                "language": Path(path).suffix,
                                "ms": elapsed,
                                "correct": actual == [name, path, line],
                                "top": actual,
                            }
                        ),
                        flush=True,
                    )

            candidate = facts(base / f"{trial}-bloodgraph", True)
            for label in systems:
                if label == "bloodgraph":
                    continue
                oracle = facts(base / f"{trial}-{label}", False)
                for key, rows in candidate.items():
                    ref = oracle[key]
                    print(
                        json.dumps(
                            {
                                "trial": trial,
                                "against": label,
                                "language": key[0],
                                "fact": key[1],
                                "shared": len(rows & ref),
                                "candidate_only": len(rows - ref),
                                "reference_only": len(ref - rows),
                            }
                        ),
                        flush=True,
                    )


if __name__ == "__main__":
    main()
