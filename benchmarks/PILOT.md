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

## Receiver follow-up

Rebuilding `eab7721` from GitHub reproduced the symbol and call-pair counts above. A subsequent run on the same inputs preserved direct `this.method()` references and added owner-scoped resolution for Rust `self.method()` and `Self::method()`. Both trials and both references gave the following counts. The lookup outcomes and symbol sets were unchanged.

| Language | Shared calls | Bloodgraph only | CodeGraph only | Reference overlap |
|---|---:|---:|---:|---:|
| TypeScript | 15,311 | 54 | 4,241 | 78.3% |
| Rust | 11,108 | 248 | 9,350 | 54.3% |

Overlap is shared pairs divided by all reference pairs, not ground-truth accuracy. Rust gained 3,664 shared pairs, but candidate-only pairs increased from 31 to 248. Audit these independently, especially trait implementations and same-name methods.

`python3 benchmarks/fixtures.py` separately compares upstream parser fixtures to the installed release. The first run exposed a JavaScript Flow mismatch. Using the upstream pragma test and TSX grammar restored the missing declarations. All 445 tuples matched across 18 files: TS 49, TSX 119, JS 118, JSX 33 and Rust 126. Two malformed Unicode fixtures still carry recovery warnings. Blood is checked against its compiler fixture, not scored against CodeGraph.

## Rust module and trait follow-up

Reindexed the 148 Rust files from the same kernel snapshot and compared them to the saved closed release index. All 8,780 Rust symbol tuples matched. Shared call pairs rose from 11,108 to 11,467 of 20,458 (56.1%). None of the previously shared pairs disappeared. Bloodgraph had 251 additional pairs; 8,991 were reference-only. These are pair counts, not correctness labels.

The first file-level alias change lost 19 previously shared pairs. The missing references were in nested test modules or used parent imports. Keeping inline imports local and handling ordinary `super::` paths recovered those pairs. The Rust fixture now checks both nested and outer calls, trait implementations, typed parameters and ambiguous receivers. It also checks that removing a module and syncing gives the same graph as a rebuild. The extra syntax pass has not been timed independently.
