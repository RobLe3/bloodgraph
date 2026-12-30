# First CLI comparison

**Decision: keep CodeGraph available.** Matching names and locations did not imply matching call graphs. This is a small diagnostic run, not the [M1 benchmark](README.md).

## Sample

Two fresh indexes per engine on one ARM64 Mac. The second trial reversed the order. The inputs were 358 TypeScript and 148 Rust files from `src/` and `codegraph-kernel/src/` at CodeGraph `84428f98`. References: npm CodeGraph 1.6.7 and the development CLI built at `84428f98`. Both reported 1.6.7, so the revision matters. The candidate was the initial prototype with native Unicode recovery, before the final MCP discovery change.

## Symbol and call comparison

Compare sets, not just totals. Both references and both trials gave the following results. A symbol tuple includes ID, kind, name, qualified name, path, first and last line and start column. It does not include signatures or end columns. Calls are distinct directed ID pairs, grouped by the caller's language, not counts of call sites.

| Language | Shared symbols | Symbol differences | Shared calls | Bloodgraph only | CodeGraph only |
|---|---:|---:|---:|---:|---:|
| TypeScript | 19,163 | 0 | 13,855 | 130 | 5,697 |
| Rust | 8,780 | 0 | 7,444 | 31 | 13,014 |

An earlier run skipped three non-ASCII TypeScript files. The retry recovered 537 records across `queries.ts`, `cpp-type-aliases.ts` and `wire.ts`. They matched the tested tuples but remain flagged as incomplete. CodeGraph is a comparator, not an independent truth set. Audit examples from both sides of each call difference before changing resolution rules.

## Lookups and wall time

Each engine returned the intended first result for 4/4 TypeScript names and 3/4 Rust names in each trial. The named target for `generic_angle_re` was in `rustlang.rs`; all three returned another valid declaration in `go.rs`. The question lacked a qualifier. Keep this as an ambiguity diagnostic, not proof of a missed symbol. The eight names were selected during development, not held out.

| Engine | Fresh run 1 / 2 (s) | TypeScript CLI median (ms) | Rust CLI median (ms) |
|---|---:|---:|---:|
| bloodgraph | 4.06 / 4.92 | 6.94 | 6.68 |
| CodeGraph release | 6.46 / 6.82 | 110.05 | 107.06 |
| CodeGraph development | 6.66 / 6.51 | 109.71 | 113.28 |

Each median covers eight process launches, four distinct names twice. These are **not warm MCP timings**. Initialization includes different setup and resolution work. No cache flush, power controls, independent scoring, peak memory or freshness trial was used. Do not extrapolate these numbers to a replacement decision.

## Reproduce

Run `make test` first. Provide an upstream Git checkout containing the pinned revision and `codegraph` 1.6.7 on PATH. The optional second reference must be built separately from the pinned checkout with Node 24, `npm ci`, `npm run build` and `npm run build:kernel`.

```sh
mkdir -p benchmarks/results
export CODEGRAPH_SRC=/path/to/codegraph
python3 benchmarks/pilot.py node /path/to/pinned/dist/bin/codegraph.js \
  > benchmarks/results/pilot.jsonl
```

Omit the two final command arguments for release only. The runner creates independent temporary projects and homes. It reads only its disposable, closed SQLite files and refuses to compare uncheckpointed WALs.
