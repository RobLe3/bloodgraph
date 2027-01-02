"""Alternate two built context CLIs on identical inputs. POSIX diagnostic only."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import resource
import subprocess as sp
from tempfile import TemporaryDirectory
import time


def emit(**data):
    print(json.dumps(data), flush=True)


def identity(d):
    return [sha256((d / f).read_bytes()).hexdigest() for f in ("bloodgraph", "bloodgraph-worker")]


def cpu():
    r = resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime + r.ru_stime


def compare(dirs, rounds):
    builds = list(map(identity, dirs))
    if builds[0][1] != builds[1][1] or builds[0][0] == builds[1][0]:
        raise ValueError("need distinct launchers and the same worker")
    emit(builds=builds, os=platform.system(), arch=platform.machine(), rounds=rounds)
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        env = {"HOME": str(base), "PATH": ""}
        bins = [d / "bloodgraph" for d in dirs]
        for case, count, pad in [("ordinary", 24, 0), ("wide", 110, 720)]:
            work = base / case
            work.mkdir()
            source = ("function rootMarker(){return '🐝 café'}\n" + "".join(
                f"function caller{i}_{'x' * pad}(){{return rootMarker()}}\n"
                for i in range(count)
            )).encode()
            (work / "graph.ts").write_bytes(source)
            index = json.loads(sp.check_output([bins[0], "index", "--json"], cwd=work,
                                               env=env, timeout=15))
            if index["incomplete"] or index["calls"] != count:
                raise ValueError(index)
            emit(case=case, source=sha256(source).hexdigest(), index=index)
            for fmt in ("markdown", "json"):
                for code in (True, False):
                    args = ["context", "rootMarker", "-n", "100", "-f", fmt]
                    if not code:
                        args.append("--no-code")
                    expected = None
                    for i in range(-2, rounds):
                        for slot in ((1, 0) if i % 2 else (0, 1)):
                            used = cpu()
                            start = time.perf_counter_ns()
                            result = sp.check_output([bins[slot], *args], cwd=work,
                                                     env=env, timeout=15)
                            elapsed = time.perf_counter_ns() - start
                            consumed = round((cpu() - used) * 1e6)
                            if expected is None:
                                expected = result
                                if b"rootMarker" not in result or len(result) > 65536:
                                    raise ValueError("missing root or oversized response")
                                if case == "wide" and b"omitted" not in result:
                                    raise ValueError("did not exercise clipping")
                                if ("🐝".encode() in result) != code:
                                    raise ValueError("wrong code inclusion")
                                emit(case=case, fmt=fmt, code=code, bytes=len(result),
                                     sha256=sha256(result).hexdigest())
                            if result != expected:
                                raise ValueError((case, fmt, code, i, slot, "changed bytes"))
                            if i >= 0:
                                emit(case=case, fmt=fmt, code=code, round=i, slot=slot,
                                     elapsed_ns=elapsed, cpu_us=consumed)
    if list(map(identity, dirs)) != builds:
        raise ValueError("build changed")
    emit(verified=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist", type=Path, nargs=2)
    parser.add_argument("--rounds", type=int, default=20)
    args = parser.parse_args()
    if args.rounds < 2 or args.rounds % 2:
        parser.error("use an even number of rounds >= 2")
    compare([d.resolve() for d in args.dist], args.rounds)
