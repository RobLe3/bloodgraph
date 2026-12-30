# M2 development and holdout protocol

Use the [frozen M1 sources and compiler](LOOKUPS.md). Run `python3 benchmarks/freeze.py --node "$NODE24"` once per new experiment. It generates a new split, not a reconstruction of another machine's holdout. Keep the original local files and publish their fingerprints before testing a candidate. The generator refuses to replace an existing destination.

The compiler reads only the source manifest, without standard library definitions or host dependencies. It never loads an engine. It collects uniquely named functions and methods with bodies, excludes M1 question names and uses resolved call signatures. It does not attribute nested functions' calls to the enclosing function. This is a partial static oracle, not ground truth for dynamic dispatch, callbacks or external packages.

| Snapshot | Development per task | Withheld per task |
|---|---:|---:|
| CodeGraph | 30 | 10 |
| TypeScript | 30 | 10 |
| Excalidraw | 15 | 5 |
| Total across four tasks | 300 | 100 |

Within each project, source files are randomly partitioned before question selection. No queried declaration or scored graph endpoint belongs to both partitions. The engines still index the same complete public source snapshots. This withholds evaluation questions, not source code.

Run `python3 benchmarks/semantic.py` for a candidate development pass. Add `--paired --node "$NODE24"` for both reference builds. Redirect output to a local JSONL file under `benchmarks/results/`. The runner checks the development fingerprint and has no option to open the holdout. Directory and file permissions discourage accidental reads and changes; the same OS user is not an independent evaluator.

- **Lookup:** the first returned location must match path and first line.
- **Source:** the reply must contain the entire compiler-selected declaration byte for byte. Verify the frozen source digest first. Only declarations up to 4,096 bytes qualify. This checks inclusion, not absence of extraneous context.
- **Callers and callees:** compare returned name/file pairs within the same eligible partition. Require exact set equality and report missing and extra endpoints. Exclude marked callback registrations and other non-call relationships. These are bounded first-page answers, not unbounded database queries. Inspect disagreements before changing the resolver.

The first development measurements are single-client correctness runs, not latency evidence. Freeze a candidate and the evaluation protocol before a separate holdout run. Do not select fixes from withheld cases or reuse an exposed holdout for a new acceptance claim.

## Development load test

Run `python3 benchmarks/semantic.py --load --paired --node "$NODE24" > benchmarks/results/load.jsonl`. Without `--paired` the same workload runs on Bloodgraph alone. This is separate from the single-pass baseline. The runner warms each connection once, rotates requests across 30 repetitions and waits for each batch of one or eight clients before scoring. Each engine indexes a new disposable root per project. Engine order rotates by project. The references use direct mode at one client and their shared daemon at eight. Watching is disabled and the source tree is fixed throughout. This measures repeated reads, not strict freshness or cold query cost. Check every answer for correctness independently of latency.

Use `python3 benchmarks/load_score.py benchmarks/results/load.jsonl` to validate all engine, case, client and repetition keys. `always_exact` counts questions that pass on every repetition. Item precision, recall and F1 use all attempts. Timing percentiles and paired intervals use the [lookup protocol](LOOKUPS.md). Do not treat different response caps or content as equivalent work.

**Source caveat.** The original raw inclusion test fails on line-numbered text. CodeGraph 1.6.7 and the development reference prefix source lines with a line number and tab. A separate `located_source` field checks the expected file and line, verifies the numbered sequence, removes the labels and starts at the compiler's UTF-16 column. Bloodgraph already starts at the declaration. Require byte-for-byte inclusion without normalizing internal whitespace. This supplemental measure does not change the original exact field. Never count a display mismatch as evidence of missing code.

## Project-scale strict freshness

Run `python3 benchmarks/edits.py --fresh --clients 8 --project typescript`, then repeat with one client. Each client must see the right location or explicit absence after every edit without a separate sync. Time from edit through the last reply, not the fastest client. An unchanged control must still answer. The 321-file TypeScript snapshot is copied to a disposable directory; a permanent control and one changing file are added.

Add `--linked` to keep a second caller file in the project. Its import must resolve after addition and disappear after a rename or removal. The timed interval includes an extra CLI read of the callee edge. This is more demanding than isolated edits. Neither mode simulates a watcher, races with simultaneous source writes, or qualifies all kinds of refactors.

## Small import components

Run the linked edit workload above at eight clients for each of `codegraph`, `typescript` and `excalidraw`. On this shared Mac, the new worker passed all 30 changes in each project. Times are milliseconds from the write through the final graph check.

| Project | Passed | Median | Worst |
|---|---:|---:|---:|
| CodeGraph | 30/30 | 193 | 215 |
| TypeScript | 30/30 | 194 | 217 |
| Excalidraw | 30/30 | 262 | 277 |

The before run on CodeGraph at `f05bc3c` passed 30/30 with median 794 and maximum 919 ms. These are sequential diagnostics, not counterbalanced comparisons. The synthetic dependency is a small, separate component in a large workspace. **This does not measure editing the project's own densely connected core.**

The worker forms an undirected component using relative imports in both the previous and current file manifests. It resolves small JS/TS components in memory with the ordinary resolver, then replaces their derived edges and bindings in the update transaction. Other languages, whole-project components or more than 32 files fall back to global resolution. Expanding resolution beyond the relative-import model requires expanding the component calculation or disabling the optimization.

## Supplemental callback diagnostic

The frozen Bloodgraph measure continues to score all returned name/file pairs including calls inside callbacks. As of index v15 the worker can label calls inside anonymous function arguments separately. The extra `direct_exact`, `direct_missed` and `direct_extra` fields remove only marked callback-only neighbors from native results. The scorer records both new misses and gains. No equivalent classification of anonymous callback bodies has been verified on the references. Do not rank engines with this supplemental measure.

The first development pass retained 67/75 inclusive caller sets and 66/75 inclusive callee sets. Filtering the labels gave 73/75 and 71/75 respectively. Thirteen extra endpoints were attributed to callbacks. No previously exact answer was lost. This does not resolve interface or overload ambiguity.

## Editing a heavily imported file

Run `python3 benchmarks/dense.py --project typescript --clients 8` and repeat for `codegraph` and `excalidraw`. Use the default ten cycles; `--cycles 1` is a smoke test only. The driver chooses the non-vendor, non-declaration TS or TSX file with the most distinct importers in the candidate's file graph. It uses only disposable copies. It adds, renames and removes a synthetic exported function inside the file, leaving a separate caller in place.

Each interval includes the write, the last of eight strict MCP lookup results and a CLI call-edge check. An unchanged control must also answer. Outside the timed interval, all six graph tables are compared with clean rebuilds after each first-cycle change.

| At 7260304 | Importers | Correct | Within 2 s | Median / worst (ms) | Rebuilds |
|---|---:|---:|---:|---:|---:|
| CodeGraph | 157 | 30/30 | 28/30 | 1,390 / 2,642 | 3/3 |
| TypeScript | 213 | 30/30 | 3/30 | 2,184 / 3,825 | 3/3 |
| Excalidraw | 143 | 30/30 | 30/30 | 703 / 890 | 3/3 |

These are separate stress diagnostics, not the small-component test above. The host was shared and compilation overlapped parts of this run. The exported name is synthetic, not a production refactor of all consumers.

### Repeat at ab37f26

The callback-aware resolver exposed a costly SQLite plan: for each import binding it walked every reference in that file. In a separate TypeScript profile, a one-file sync took 6.44 s. Binding calls by path and alias and caching completed export lookups per resolution pass reduced the diagnostic to 1.27 s. All six fact tables matched before and after the optimization on the same input. A plan test now checks the alias lookup.

| Eight clients | Importers | Correct | Within 2 s | Median / worst (ms) | Rebuilds |
|---|---:|---:|---:|---:|---:|
| CodeGraph | 157 | 30/30 | 30/30 | 934 / 1,107 | 3/3 |
| TypeScript | 213 | 30/30 | 30/30 | 1,616 / 1,901 | 3/3 |
| Excalidraw | 143 | 30/30 | 30/30 | 656 / 824 | 3/3 |

Same protocol, not a counterbalanced release comparison. The slowest TypeScript edit left only 99 ms of headroom. Rerun on the candidate. A successful response sequence does not prove that no write race can serve stale data.

## Matched compatibility requests

Run the development workload twice, keeping the binaries, input fingerprints and host fixed:

```sh
python3 benchmarks/semantic.py --profile compat --load --paired --node "$NODE24" > benchmarks/results/forward.jsonl
python3 benchmarks/semantic.py --profile compat --load --paired --reverse --node "$NODE24" > benchmarks/results/reverse.jsonl
```

All engines receive the same CodeGraph tool names and arguments relative to their temporary workspace: ten search hits, twenty callers or callees and explicit source inclusion. The second run reverses the order within each project. Report both orders, not the faster one. These are first-page measurements. A missing endpoint beyond the page boundary is still a miss. Different formatting, omitted fields and file coverage still need separate review. Keep raw exact and verified located-source counts separate.

Without `--profile`, the native development benchmark retains its original defaults. `--profile direct` asks the native server to filter callback-only edges before pagination. It is an unpaired product diagnostic and cannot be combined with `--paired`. The held-out sample remains closed.

Run `python3 benchmarks/matched.py benchmarks/results/forward.jsonl benchmarks/results/reverse.jsonl` with the two replay paths (substitute the actual filenames). It verifies opposite engine orders, matching revisions, binary and entry-point digests, and complete client/repetition coverage. Each reference row counts exact answers gained and lost by Bloodgraph against that reference. A question must pass every repetition. For source changes use verified location and content rather than raw inclusion. The raw inclusion columns remain unchanged. A blank interval means insufficient paired samples. No gate closes automatically.

## Single-use M2 evaluation

The original split is committed by digest in [PROGRESS.md](../PROGRESS.md). Never inspect the private questions, run a smoke test on them or tune a later build on their answers. A generated 100-question fixture tests the evaluator without consulting the real split.

1. From a clean candidate revision run the full suite, both live profile controls, active-write checks, strict edits at both loads and rebuild comparisons. Review the upstream delta. Keep the candidate binaries unchanged. Run the two development compatibility orders above.
2. Run `python3 benchmarks/qualification.py plan FORWARD REVERSE --node "$NODE24"` on the two local JSONL files. This command reads development evidence only. It refuses changed candidates, missing or unstable results, lost exact answers, reduced graph precision or recall, and TypeScript repository median or p95 upper ratio bounds above 0.8. It does not certify the other checks.
3. Review the resulting metadata against the actual candidate and its build provenance. Record it as `benchmarks/M2-candidate.json` in the next commit, optionally with PROGRESS.md only. Record the candidate, evaluator and evidence in #26 before evaluation. No registration is a release authorization.
4. Only then substitute `evaluate-once` for `plan`. The guard verifies the registration and replays the development checks first. It reserves a private directory **before reading** the withheld sample. A failed or interrupted attempt consumes the reservation. Never delete or bypass it. Both orders run in that one invocation: 100 questions × 30 repeats × two loads × three engines × two orders = 36,000 replies.
5. Review the private aggregate cells against the same criteria, including file coverage, source locations, errors and missing intervals. Never silently combine the 300 and 100 to mask a regression. If a candidate fails, develop from independent examples and preregister a new untouched sample for any further acceptance claim.

This is protection against accidental disclosure or reuse, not independent custody. Entry-point hashes do not identify every dependency. Keep the pinned builds, verify their kernels and record host load separately. A same-user file guard cannot prove the absence of earlier reads.

### Strict refresh at cfe82c3

The eight-client high fan-in test repeated with the second content check and language-presence guard. All nine sampled six-table rebuild comparisons matched. Each row is a separate 30-edit development sequence, not a head-to-head speed claim.

| Project | Correct within 2 s | Median / worst (ms) |
|---|---:|---:|
| CodeGraph | 30/30 | 949 / 1,095 |
| TypeScript | 30/30 | 1,564 / 1,939 |
| Excalidraw | 30/30 | 774 / 1,061 |

The worst TypeScript case left only 61 ms. Do not treat this host-specific maximum as a general guarantee or an improvement over the previous worst case.

## Receiver regression controls

Run `python3 benchmarks/receivers.py --node "$NODE24"` after preparing the reference builds. This uses a separate, authored TypeScript program. The compiler must type-check it before the test compares directed call sets by file, declaration line and name. The examples deliberately reuse a method name across two modules, three classes, and a static and instance method. They cover re-exports, parameter properties, optional access, injected constructors, field initialization and block shadowing.

The v17 index found 3/11 edges with no extras. The v18 worker found all 11 with no extras. Both CodeGraph builds found 6/11 and added one wrong edge (static to instance). These are regression controls, not evidence that the retired questions now pass. Factory returns, mutable local flow, arbitrary nested scopes and dynamic dispatch still need independent testing. The normal contract suite also rejects nine unsupported or invalid calls and checks an edited re-export against a rebuilt index.

## Preserving development answers

Compare single-pass runs on the same development sample and profile:

```sh
python3 benchmarks/development_delta.py benchmarks/results/previous.jsonl benchmarks/results/candidate.jsonl
```

Run separately for the original and second development samples. The checker verifies the development commitment and question inventory. It rejects duplicate or missing replies and compares Bloodgraph by project, task and name. A gain cannot cancel a lost exact answer, lost source location, new endpoint miss or new extra endpoint, including in the direct-only reading. A new endpoint error on an already imperfect answer fails too. It does not compare timing, judge unseen endpoints, confirm build provenance or independently validate compiler labels.

The [compiler](semantic.cjs) excludes calls from a declaration to itself. Do not equate that external-neighbor metric with complete [call parity](../docs/PARITY.md#calls-between-definitions-with-the-same-name). Keep both checks, including failures.
