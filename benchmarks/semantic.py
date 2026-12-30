"""Score only the development split. No holdout option is exposed here."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
import re
import shutil
import subprocess as sp
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

from freeze import QUOTAS, TASKS
from m1 import MANIFEST, ROOT, check_inputs, definitions, emit, ms, references, session


def relations(text, bg, scope):
    if bg:
        entries = [
            (name.split("::")[-1], file)
            for file, name in re.findall(r"^(.+?):\d+:\d+  \S+ (.+)$", text, re.M)
        ]
    else:
        entries = re.findall(
            r"^-(?!.* — via ) (\w+) \([^)]+\) - (.+?):\d+.*$", text, re.M
        )
    return {name for name, file in entries if scope.get(name) == file}


def source(case, root):
    data = (root / case["file"]).read_bytes().decode("utf8").encode("utf-16-le")
    left = 2 * case["offset"]
    raw = data[left : left + 2 * case["length"]].decode("utf-16-le")
    if sha256(raw.encode()).hexdigest() != case["hash"]:
        raise ValueError("answer key drift")
    return raw


def located_source(case, text, needle, bg):
    """Check verbatim inclusion at the expected file and line, ignoring display labels."""
    file = re.escape(case["file"])
    start = case["line"]
    if bg:
        header = rf"^{file}:{start}:\d+  [^\n]+\n"
        return any(
            text.startswith(needle, m.end()) for m in re.finditer(header, text, re.M)
        )
    # CodeGraph prints full lines, including any indentation before the
    # declaration. Require the exact line label sequence, not arbitrary
    # whitespace normalization or a fuzzy match on the declaration name.
    header = rf"^\*\*Location:\*\* {file}:{start}\n"
    expected = needle.split("\n")
    for section in re.split(r"(?=^\*\*Location:\*\* )", text, flags=re.M):
        if not re.match(header, section):
            continue
        opening = re.search(r"^\x60{3}[^\n]*\n", section, re.M)
        if not opening:
            continue
        lines = section[opening.end() :].split("\n")
        if len(lines) < len(expected):
            continue
        body = []
        for i, line in enumerate(lines[: len(expected)]):
            label = f"{start + i}\t"
            if not line.startswith(label):
                break
            body.append(line[len(label) :])
        else:
            first = body[0].encode("utf-16-le")
            try:
                body[0] = first[2 * case["col"] :].decode("utf-16-le")
            except UnicodeDecodeError:
                continue
            if "\n".join(body).startswith(needle):
                return True
    return False


def assess(case, reply, root, bg, scope):
    error = bool(reply.get("isError"))
    text = "\n".join(x["text"] for x in reply["content"] if x["type"] == "text")
    task = case["task"]
    extra = {}
    if task == "node":
        needle = source(case, root)
        actual = {True} if needle in text else set()
        expected = {True}
        extra["located_source"] = not error and located_source(case, text, needle, bg)
        extra["normalized"] = not error and needle.replace(
            "\r\n", "\n"
        ) in text.replace("\r\n", "\n")
    elif task == "query":
        actual = set(definitions(text, bg)[:1])
        expected = {(case["file"], case["line"])}
    else:
        actual = relations(text, bg, scope)
        expected = set(case["targets"])
        # Preserve inclusive results. Independently check the direct-only
        # reading of native answers, retaining any lost positive as a miss.
        if bg:
            filtered = re.sub(
                r"^.+?:\d+:\d+  \S+\[callback\] .+$", "", text, flags=re.M
            )
            direct = set() if error else relations(filtered, True, scope)
            extra.update(
                direct_exact=not error and direct == expected,
                direct_missed=sorted(expected - direct),
                direct_extra=sorted(direct - expected),
                callback_only=sorted(actual - direct) if not error else [],
            )
    if error:
        actual = set()
    return dict(
        task=task,
        name=case["name"],
        suffix=Path(case["file"]).suffix,
        vendor=case["file"].startswith("vendor/"),
        error=error,
        bytes=len(text.encode()),
        exact=not error and actual == expected,
        hits=len(actual & expected),
        missed=sorted(expected - actual),
        extra=sorted(actual - expected),
        **extra,
    )


def request_for(case, work, bg, profile):
    op = case["task"]
    native = bg and profile != "compat"
    tool = (
        "bloodgraph_" + op
        if native
        else "codegraph_" + ("search" if op == "query" else op)
    )
    args = {
        "projectPath": str(work),
        "query" if op == "query" else "symbol": case["name"],
    }
    if not native and op == "node":
        args["includeCode"] = True
    if profile == "compat" and op != "node":
        args["limit"] = 10 if op == "query" else 20
    if profile == "direct":
        if not bg:
            raise ValueError("no verified direct-only mode on the references")
        if op in ("callers", "callees"):
            args["directOnly"] = True
    return tool, args


def run(
    label,
    cmd,
    project,
    snapshot,
    group,
    loads,
    rounds,
    profile="native",
    *,
    record_reply=emit,
):
    bg = label == "bloodgraph"
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        work = base / "work"
        home = base / "home"
        home.mkdir()
        shutil.copytree(snapshot / project, work)
        env = dict(
            os.environ,
            HOME=str(home),
            CODEGRAPH_TELEMETRY="0",
            CODEGRAPH_NO_DAEMON="1",
            CODEGRAPH_MCP_TOOLS="search,node,callers,callees",
            CODEGRAPH_NO_UPDATE_CHECK="1",
        )
        sp.run(
            cmd + (["index"] if bg else ["init", "--local-only", "-y", "."]),
            cwd=work,
            env=env,
            capture_output=True,
            check=True,
            timeout=600,
        )
        for clients in loads:
            shared = clients > 1 and not bg
            environment = dict(env)
            if shared:
                environment.update(
                    CODEGRAPH_NO_DAEMON="0", CODEGRAPH_DAEMON_IDLE_TIMEOUT_MS="1000"
                )
            with ExitStack() as stack:
                connections = []
                for _ in range(clients):
                    rpc = stack.enter_context(
                        session(
                            cmd,
                            work,
                            environment,
                            bg,
                            raw=True,
                            compat=bg and profile == "compat",
                        )
                    )
                    names = {t["name"] for t in rpc("tools/list", {})["tools"]}
                    connections.append((rpc, names))

                def request(connection, case):
                    rpc, names = connection
                    tool, args = request_for(case, work, bg, profile)
                    if tool not in names:
                        raise RuntimeError("unavailable tool: " + tool)
                    start = perf_counter_ns()
                    result = rpc("tools/call", {"name": tool, "arguments": args})
                    return result, ms(start)

                cases = group["cases"]
                if rounds > 1 or clients > 1:
                    for idx, conn in enumerate(connections):
                        request(conn, cases[idx % len(cases)])
                pool = stack.enter_context(ThreadPoolExecutor(max_workers=clients))
                for repeat in range(rounds):
                    ordered = (
                        cases[repeat % len(cases) :] + cases[: repeat % len(cases)]
                    )
                    for start in range(0, len(ordered), clients):
                        batch = [
                            (case, pool.submit(request, conn, case))
                            for conn, case in zip(
                                connections, ordered[start : start + clients]
                            )
                        ]
                        # Keep source decoding and scoring outside concurrent requests.
                        completed = [(case, future.result()) for case, future in batch]
                        for case, (result, duration) in completed:
                            record = assess(case, result, work, bg, group["scope"])
                            record_reply(
                                event="answer",
                                project=project,
                                engine=label,
                                clients=clients,
                                repeat=repeat,
                                wall_ms=duration,
                                **record,
                            )
                            yield clients, repeat, record
            if shared:
                for _ in range(150):
                    if not (work / ".codegraph/daemon.pid").exists():
                        break
                    sleep(0.1)
                else:
                    raise RuntimeError("temporary reference daemon did not exit")


def summarize(rows):
    buckets = defaultdict(list)
    for r in rows:
        buckets[r["task"], r["vendor"], r["suffix"]].append(r)
    for (task, vendor, suffix), group in buckets.items():
        tp = sum(r["hits"] for r in group)
        fp = sum(len(r["extra"]) for r in group)
        fn = sum(len(r["missed"]) for r in group)
        yield dict(
            task=task,
            suffix=suffix,
            vendor=vendor,
            n=len(group),
            correct=sum(r["exact"] for r in group),
            errors=sum(r["error"] for r in group),
            hits=tp,
            extra=fp,
            missed=fn,
            precision=tp / (tp + fp) if tp + fp else None,
            recall=tp / (tp + fn),
            f1=2 * tp / (2 * tp + fp + fn),
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / ".build/m1-src")
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--node", default="node")
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--paired", action="store_true")
    parser.add_argument(
        "--load",
        action="store_true",
        help="one and eight clients; 30 repetitions after warmup",
    )
    parser.add_argument(
        "--profile", choices=("native", "compat", "direct"), default="native"
    )
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="reverse engine order within each project",
    )
    args = parser.parse_args()
    check_inputs(args.source)
    development(args, ROOT / ".build/semantic", MANIFEST, QUOTAS)


def development(args, split, manifest, quotas, expected=None):
    if args.profile == "direct" and args.paired:
        raise ValueError("direct-only is a native diagnostic, not a paired comparison")
    if args.reverse and not args.paired:
        raise ValueError("--reverse needs --paired")
    loads, rounds = ([1, 8], 30) if args.load else ([1], 1)

    raw = (split / "development.json").read_bytes()
    fingerprint = sha256(raw).hexdigest()
    if (
        fingerprint
        != json.loads((split / "commitments.json").read_text())["development"]
    ):
        raise ValueError("modified development corpus")
    data = json.loads(raw)
    if expected is not None and fingerprint != expected:
        raise ValueError("development data differs from the public commitment")
    if data["manifest"] != manifest:
        raise ValueError("unexpected source manifest")
    cmds = (
        references(args)
        if args.paired
        else {"bloodgraph": [args.bin_dir.resolve() / "bloodgraph"]}
    )
    emit(
        event="start",
        development=fingerprint,
        profile=args.profile,
        reverse=args.reverse,
        engines=list(cmds),
        reference_files={
            k: sha256(Path(cmd[-1]).read_bytes()).hexdigest()
            for k, cmd in cmds.items()
            if k != "bloodgraph"
        },
        clients=loads,
        rounds=rounds,
        manifest=manifest,
        revision=sp.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        binaries={
            k: sha256((args.bin_dir / k).read_bytes()).hexdigest()
            for k in ("bloodgraph", "bloodgraph-worker")
        },
    )
    for i, (project, (n, _)) in enumerate(quotas.items()):
        group = data["projects"][project]
        if len(set(q["name"] for q in group["cases"])) != 4 * n or any(
            sum(q["task"] == task for q in group["cases"]) != n for task in TASKS
        ):
            raise ValueError("wrong development sample")
        labels = list(cmds)
        order = labels[i:] + labels[:i]
        for label in reversed(order) if args.reverse else order:
            records = defaultdict(list)
            for clients, repeat, record in run(
                label,
                cmds[label],
                project,
                args.source,
                group,
                loads,
                rounds,
                args.profile,
            ):
                records[clients, repeat].append(record)
            for (clients, repeat), responses in records.items():
                for stats in summarize(responses):
                    emit(
                        event="score",
                        engine=label,
                        project=project,
                        clients=clients,
                        repeat=repeat,
                        **stats,
                    )
    emit(event="complete")


if __name__ == "__main__":
    main()
