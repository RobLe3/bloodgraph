# Node reader diagnostics

Local issue drafts for [#34](https://github.com/RobLe3/bloodgraph/issues/34) and [#35](https://github.com/RobLe3/bloodgraph/issues/35). No remote status change. macOS ARM64, Node 24.20.0, format 57. See the [original kit](LANGUAGE-KIT.md) for historical results.

## P0: simultaneous opens

On the 2180164 adapter, one-file readers failed at the first user-version read with SQLite extended error 261. This is consistent with concurrent WAL recovery, not an invalid format. Reproduce in a disposable workspace after building:

```bash
"$NODE24" benchmarks/sdk-open.cjs > .build/open-check.jsonl
"$NODE24" tests/sdk_lifecycle.cjs
```

All clients reach the open phase before anyone searches or closes. Twelve rounds per load exercise a committed, quiescent index. Every valid open must succeed and every query must return the expected name and path. Skipped queries fail the test. The diagnostic exits 2 on any failure.

| Clients | Original successful opens | After fix, three repeats |
|---:|---:|---:|
| 1 | 12/12 | 36/36 |
| 8 | 74/96 | 288/288 |
| 32 | 382/384 | 1,152/1,152 |

Use SQLite's 100 ms connection-local busy handler before touching the schema. No application retry loop, immutable mode, change to lock ownership or new writer. Every available query was correct. The independent lifecycle test checks the committed view during a writer transaction, rejects a committed wrong format, recovers after repair, sees an updated ranking after sync and rejects a replaced database. A persistent busy database must still fail explicitly. Keep this blocker under observation pending sustained, cross-platform tests.

## P1: SDK search latency

On the clean TS/Rust scan the original adapter spent 6.27 ms per median search versus 0.188 ms for the faster peer at one client. Each call started the Blood CLI. Measure startup separately from ordering and hydration. Require exact ordered nodes, scores and error behavior before accepting speed, and at most half the stronger peer's elapsed time at each load. See [the diagnostic record](LANGUAGE-KIT.md).

## Investigation: mixed-language refresh

The 2180164 trace changed branches on 18/18 non-JS-family substitutions. Neither an exactness failure nor a repeatable slowdown was established. Keep the existing guard. Before changing it, reproduce a cost increase in reversed order, demonstrate the affected work on real inputs and compare full rebuilds including duplicate edges. See [the ring control](LANGUAGE-KIT.md#what-one-unrelated-file-changes).

### Phase probes and implementation

Run `"$NODE24" benchmarks/sdk-profile.cjs > .build/sdk-profile.jsonl`. This creates 1,000 temporary declarations. Twenty warmed measurements per probe reverse the probe order every round. The boundaries overlap; do not subtract them to infer pure ranking or IPC costs. On d77ccf0, median microseconds were 1,763 for a CLI version process, 3,050 for a direct worker query, 4,834 for CLI ranking including worker and transport, 8.8 for a prepared ID, 6.5 for a format snapshot, 54 for checked node hydration, 3.0/3.7 for JSON decoding/encoding and 5,302 for SDK search.

The first single-result shortcut scanned the symbol table (272 µs). The indexed row-ID union instead used the name, qualified name and FTS indexes. Streaming the union permits early exit on a second distinct symbol. The [chosen design](../docs/adr/076.md) measured **74 µs** for a unique query and **118 µs** for a repeated broad prefix (previously 5,609 µs). The latter reuses a ranked order. This excludes the first ambiguous lookup and is not a comparison with CodeGraph.

`"$NODE24" tests/sdk_ranking.cjs` failed the original implementation's no-spawn check (20 launches). It now checks actual CLI identities and scores, truncation, duplicate names, punctuation, Unicode, case, prefix matches, caller mutation and cache invalidation after edits. The lifecycle test also replaces the database with a populated rank cache. The latest one-file run passed all 492 opens and searches.

## Matched scan at 5debc6a

Same M3 Max, AC power and short isolated scanner (`1.0-local3`) as the previous AC retry. A clean checkout reused the exact original native binaries after checking that sources and scripts were identical. The immutable preflight comparison allowed only the candidate revision and SDK digest to change. New local evidence: `.build/sdk-m5/recheck/evidence/`, outside the frozen kit. Three serial shards took about 90 seconds. All **7/7** eligible cells were clean, previously 5/7. Each candidate cell passed 32/32 SDK searches across one and eight clients. All four shared peer loads had attachment evidence.

Median SDK latency in microseconds, 16 observations per cell. Original eight-client TS and Blood results are not comparable because they lost one client. Each peer comparison uses the same run as the candidate.

| Ring | Clients | Bloodgraph | Release | Development | 2× threshold |
|---|---:|---:|---:|---:|---:|
| TS | 1 | 127.2 | 176.1 | 213.2 | 88.0 |
| TS | 8 | 344.1 | 406.1 | 370.1 | 185.1 |
| TS + Rust | 1 | 135.5 | 204.1 | 185.2 | 92.6 |
| TS + Rust | 8 | 324.3 | 373.8 | 363.5 | 181.8 |
| TS + Blood | 1 | 115.0 | N/A | N/A | N/A |
| TS + Blood | 8 | 279.7 | N/A | N/A | N/A |

All four comparable medians improved past the faster peer, **none reached 2×**. Against development on TS + Rust with eight clients, p95 lost 426.1 vs 403.7 µs and p99 lost 476.6 vs 417.2 µs. Investigate host variance, snapshot checks and bridge overhead before changing ranking again. The kit includes JSONL transport and scheduling; direct in-process probe times are not equivalent. The first TS cold index took 740.5 ms, the second 116.0 ms with identical native artifacts. Retain the outlier; do not infer a native improvement or assign a cause from this scan.

Run the following on an existing local3 dashboard directory, not on live projects:

```bash
python3 -B benchmarks/competitive.py .build/sdk-m5/recheck/evidence/report > .build/sdk-matrix.csv
```

[Matrix](competitive.py): GREEN meets the per-metric target, YELLOW wins below target, RED loses or fails, GREY lacks comparable evidence or ties outside target, N/A has no eligible peer. Compare each percentile to the strongest pin independently. Kit data are synthetic. Unsupported Blood comparisons never excuse candidate failures. Missing workloads, incomplete loads, unverified shared sessions and response equivalence cannot earn timing or payload credit. No real-project, independent evaluation or release gate is inferred.

## P0 local draft: reader follows a relocated index

A separate workspace identity defect reproduced on d83616a (macOS ARM64, Node 24.20.0). Run `"$NODE24" tests/sdk_lifecycle.cjs`. With a warm search, rename the synthetic project, create a new directory at the original path and move the intact companion directory there. The old reader accepted queries because the canonical string and database device/inode still matched. A reader must reject the new workspace **before returning results**, including cached rankings.

The adapter now checks the device and inode of the project, storage directory and database before each read. Only the path strings and opening identities persist. Canonicalization, symlink checks, format validation and generation checks remain mandatory. The negative control failed before this change. It now rejects lookup and ranking, then accepts the restored original root. A separate control rejects a replacement index and verifies a newly opened reader. These are local identity checks, not a guarantee against filesystem races or an assertion about ownership of a database supplied at first open.

### Reader checks on format 58

Run the original simultaneous-open test, then `"$NODE24" benchmarks/sdk-open.cjs . --live > .build/live.jsonl`. Live mode keeps each cohort open for 12 edits: four add, rename and removal cycles. Before each edit a separate connection holds an uncommitted incompatible version; readers must still see the previous committed state. After rollback, CLI sync publishes the edit and all readers must see the new ordered IDs, paths, lines and scores. The probe checks the CLI against explicit fixture names and paths. No skipped slots or retries.

| Readers | New connections and queries | Uncommitted checks | After sync |
|---:|---:|---:|---:|
| 1 | 12/12 | 12/12 | 12/12 |
| 8 | 96/96 | 96/96 | 96/96 |
| 32 | 384/384 | 384/384 | 384/384 |

These checks passed locally. This is not a two-second timing test, a crash test, a private project pilot or platform qualification. Keep #27, #28 and the broader SDK gates open. The old and new probes and failure output are retained locally under `.build/sdk-m5/`.

## Identity guard scan at c05671c

A focused follow-up on the two comparable rings after changing reader identity and storage format. The same offline local3 harness, machine, power class and peer artifacts ran the two shards serially in 76 s of measured shard time. Both had 1,000 files, two cold trials and 16 SDK requests per engine and load. A clean checkout used the local format-58 pair after source comparison. The preflight allowed only the candidate revision, SDK, worker and format to change. Recompute with `python3 -B benchmarks/competitive.py .build/sdk-m5/load58/evidence/report`. Raw measurements and hashes stay local.

All 6/6 selected engine cells passed the kit checks, including 64/64 Bloodgraph SDK requests. The table shows microseconds, including JSONL transport and scheduling. The target is half the best pin at that percentile.

| Case | Clients | Percentile | BG | Release | Dev | Target | Diagnostic |
|---|---:|---|---:|---:|---:|---:|---|
| ts~rs | 1 | p50 | 117.0 | 199.8 | 178.8 | 89.4 | YELLOW |
| ts~rs | 1 | p95 | 207.7 | 375.4 | 558.3 | 187.7 | YELLOW |
| ts~rs | 1 | p99 | 285.2 | 657.0 | 581.0 | 290.5 | GREEN |
| ts~rs | 8 | p50 | 351.9 | 393.3 | 417.4 | 196.6 | YELLOW |
| ts~rs | 8 | p95 | 475.6 | 515.1 | 547.2 | 257.6 | YELLOW |
| ts~rs | 8 | p99 | 484.6 | 530.5 | 577.4 | 265.2 | YELLOW |
| ts~ts | 1 | p50 | 113.2 | 191.7 | 189.3 | 94.7 | YELLOW |
| ts~ts | 1 | p95 | 224.6 | 398.8 | 570.8 | 199.4 | YELLOW |
| ts~ts | 1 | p99 | 300.5 | 565.7 | 630.9 | 282.8 | YELLOW |
| ts~ts | 8 | p50 | 336.5 | 376.1 | 417.9 | 188.1 | YELLOW |
| ts~ts | 8 | p95 | 527.9 | 438.9 | 485.3 | 219.4 | RED |
| ts~ts | 8 | p99 | 540.1 | 459.0 | 489.4 | 229.5 | RED |

**Four median wins, zero at target.** The two eight-client tail losses moved from TS/Rust to pure TS. In the mixed case the candidate p95 actually rose from 426.1 to 475.6 µs; both peers slowed more. This is not a demonstrated fix. With 16 requests the tail estimates are sensitive to individual delays. Keep the P1 open. Separate transport and scheduler cost from adapter time using matched requests before changing the consistency boundary. Local identity probes did not justify replacing canonical checks with a different platform API. Do not equate this narrow scan with performance on real projects.

## Format 59 reader ownership

Two P0 failures reproduced on ea296c2 in macOS ARM64 disposable copies before the [format transition](../docs/adr/079.md). Run `"$NODE24" tests/sdk_ownership.cjs` after rebuilding. Moving a closed database between unrelated roots preserved its file identity. Opening the new root succeeded instead of refusing foreign facts. Separately, renaming the edge table left a valid-looking version and a functioning symbol lookup but broke traversal.

The new adapter rejected both fixtures on synchronous open, asynchronous open and initialization detection. Native status and sync also rejected the mismatched owner. The restored original and a separately indexed second project returned their respective symbols. Lifecycle, ranking, 492/492 fresh open cycles and 984/984 live answers passed on the first format-59 pair. This validates the tested projection on macOS, not every malformed schema or OS. Do not use the digest as a trust certificate.

### Format 60 regression

A separate macOS ARM64 build passed the ownership and schema fixture, ranking, lifecycle and the same 1/8/32-reader controls. Twelve rounds per count: 492/492 opens and queries, then 492/492 uncommitted and 492/492 committed observations. This is finite evidence for a synthetic valid index, not performance or pilot qualification. Use the matching SDK; an older SDK must reject the new index.

## Format 60 reader projections

At 2a74716, renaming the full-text search table in a disposable current-version index still allowed a synchronous SDK open. The old fallback could invoke the very CLI query that needs the missing table. A live reader also had no general projection check after a schema change.

Reproduce with `"$NODE24" tests/sdk_ownership.cjs`. For both `terms` and `edges`, start with a successful search. Rename the table, require rejection by synchronous and asynchronous opens, initialization detection, and the same reader's search and symbol lookup. Restore the original table and require exactly the original result from that reader and a successful new open. This test changes only synthetic Bloodgraph databases.

The SDK now checks the file, symbol, traversal and search projections inside the first snapshot and after a changed SQLite data version. Rank caching and CLI generation checks reuse that version. This adds a version query on non-search reads. The checks do not certify every trigger, FTS posting, index page or semantic relationship. They do not prove source freshness.

macOS ARM64, Node 24.20.0, [retained worker](EDITS.md#keep-clean-lexical-calls-in-place): ownership, schema recovery, lifecycle, ranking, lookup, source, traversal, context, cycles and reopen passed. The one-file diagnostic passed 12/12, 96/96 and 384/384 opens and searches at 1, 8 and 32 readers. The live test observed 492/492 correct pre-commit and 492/492 correct post-commit answers. No timeout increase. The earlier speed measurements are not evidence for the updated reader.

## Format 61 local recheck

The matching Node 24.20.0 adapter (SHA-256 `7080ad7ef34555ba098dd512d6206dc2a24f893fb8c1c51a8098b3e56d6c5b36`) and clean macOS ARM64 development build passed ownership and schema recovery, lifecycle, ranking, lookup, traversal, context, cycles and reopen. A fresh run at 1/8/32 readers passed all 492 opens and searches and 984 live observations. These one-file controls do not establish throughput, tail latency, durability under prolonged load or cross-platform compatibility. The [format-60 checks](#format-60-reader-projections) describe what the reader validates.

## Warm SDK diagnostic on 15466d2

[Latency by case, engine, concurrency and percentile](sdk-v61-leaf.csv), macOS ARM64, Node 24.20.0. Four batches of 128 searches per engine and cell, reversing the engine order on alternate batches. Both pinned 1.6.7 builds, the reader bridge and Node matched the retained kit hashes. The 1,000-file synthetic graphs passed the kit assertions and did not change during reads. All 6,144 measured top names and paths matched. These are warm JSONL round trips, not in-process calls. The kit's eight questions rotate on one client; at eight clients each repeats one question. Do not compare the absolute times with the older 16-observation scan or infer general tail superiority.

| Case | Clients | Bloodgraph p50 µs | Best peer µs | 2× threshold µs |
|---|---:|---:|---:|---:|
| TS ring | 1 | 94.292 | 127.459 | 63.730 |
| TS ring | 8 | 288.667 | 312.459 | 156.230 |
| TS ring plus Rust | 1 | 91.791 | 124.791 | 62.396 |
| TS ring plus Rust | 8 | 283.875 | 306.042 | 153.021 |

All four medians and all eight tail measurements were lower than both peers. Only the two single-client p99s reached 2×. Percentiles use the nearest rank; the numerical targets are descriptive, not confidence bounds. The single-client p99s represent very few tail observations. The tests do not compare whole response contracts or qualify missing, ambiguous or vendor queries.

Reproduce locally from the retained kit and clean 15466d2 build using the archived `sdkprobe.py` and `sdk-start.sh` in `.build/next61/`. The diagnostic uses kit `workloads.generate`, `bench.fresh` and `readers.measure` with the scan questions, no application code and no other timed jobs. Rescore using `python3 -B benchmarks/sdk_diagnostic.py .build/next61/sdk-baseline.jsonl`. Ownership and lifecycle tests passed; the 1/8/32-reader controls again passed 492/492 opens and 984/984 live answers. [Linked edits](EDITS.md#linked-edit-check-on-15466d2) are a different workload.

### Rejected single-hit cache

An experimental separate 64-entry map retained only successful single-hit identities, invalidated by the same data version as Blood's ranked results. No reader checks were removed. Repeated in-process lookups fell from about 31 to 23 µs. Six alternating 256-request pairs on the TypeScript ring cut the one-reader SDK median from 84.33 to 76.58 µs. But p99 rose from 190 to 201 µs; eight-reader p95 rose from 404 to 410 µs and p99 from 469 to 483 µs. At 32 readers median fell from 902 to 884 µs. Only the one-reader median had a paired interval excluding equality. The experiment passed the lifecycle and 1/8/32 controls. Do not add a second cache for an uncertain multi-reader gain. The adapter in 15466d2 remains unchanged.

## Format 63 reader controls

On macOS ARM64, Node 24.20.0: lifecycle and ownership passed, 492/492 open-query-close cycles at 1/8/32 readers and 984/984 correct live observations across uncommitted and committed states. Use `benchmarks/sdk-open.cjs BUILD` and repeat with `--live` under Node 24. These controls check synthetic indexes, not latency or daily use.

## Format 64 reader controls

Repeated the [format-63 procedure](#format-63-reader-controls) on the staged Dart build with matching SDK. Lifecycle and workspace checks passed. At 1, 8 and 32 readers: 492/492 open-query-close cycles, 492/492 uncommitted and 492/492 committed observations. The format constant changed, not the ranking algorithm. Do not assign prior performance measurements to this build.

## Format 64 page hydration

[Paired results](sdk-pages-v64.csv) · [Runner](sdk-pages.cjs) · [Decision](../docs/adr/091.md). macOS ARM64, Node 24.20.0. Same launcher, worker, 257-file index and SDK contract. The previous reader at 98c8429 used 64 point reads for a full page. Its new regression test failed at the eight-item threshold (eight reads instead of one). Array projection alone improved broad pages. Batching helped at 20 and 64 items but was slower than array point reads at four. The retained version batches from eight.

| Warm operation | Before µs | After µs | Reduction |
|---|---:|---:|---:|
| Single-match search | 31.91 | 30.01 | 5.9% |
| Top 20 | 88.73 | 45.86 | 48.3% |
| Top 64 | 240.33 | 102.02 | 57.6% |
| File with 66 nodes | 172.52 | 83.03 | 51.9% |
| 64 direct callers | 270.53 | 134.65 | 50.2% |

Run `"$NODE24" --no-warnings benchmarks/sdk-pages.cjs BASE CANDIDATE` with checkout roots containing identical format-64 pairs. The runner compares every page including all node fields, order, edges and scores. Two warmups, then 14 alternating pairs of 128 requests per operation: 16,128 measured requests per adapter. Table values are medians of batch means. CSV intervals are paired 95% bootstrap ratios from `score.paired`. No clear change for empty searches. These are **not** per-request tails, CLI startup or CodeGraph comparisons.

SDK SHA-256 `0f37d840c118adc3e6758e17e42acdfe809b2e104b014a87a43e96ec0d89c23a` → `46ae7a0fd4e695077670d6582d316645446cb53995b6c11fe500ae1f9b08a58b`. Raw measurements in `.build/sdk64/pages.jsonl`. Ownership, lifecycle, ranking, traversal, context, source, cycles and reopen passed. Separate 1/8/32-reader rerun: 492/492 opens and queries, 984/984 correct live answers.

## Format 64 reader tails on 17bf866

The [CodeGraph replay](sdk-v64-pages.csv) used the same two public 1,000-file rings, harness, Node and pinned reference builds as the [earlier diagnostic](#warm-sdk-diagnostic-on-15466d2). All 6,144 measured top names and paths matched; all graph audits passed. At 512 timed round trips per engine per cell, **1/12 green, 8/12 yellow, 3/12 red**. All four medians were below both peers but none was half the better peer's time. The only green was one-reader mixed p99.

| Eight clients | Bloodgraph µs | Best peer µs | Target µs |
|---|---:|---:|---:|
| TS p99 | 522.042 | 513.750 | 256.875 |
| TS + Rust p95 | 476.083 | 452.583 | 226.292 |
| TS + Rust p99 | 543.000 | 516.833 | 258.417 |

A [separate comparison](sdk-v64-reader-pairs.csv) against the pre-change 98c8429 adapter held the two native binaries constant. Six alternating 256-request pairs per workload. All 9,216 answers were correct. Pure TS eight-reader p95 rose in all six batches (400.208 → 421.167 µs pooled, paired ratio of batch p95 medians 1.037, 95% bootstrap interval 1.018–1.078). The other eight paired intervals included equality. The three pooled p99s rose; do not dismiss or extrapolate these small tails. Keep SDK-TAIL open.

The kit requests single matches, so it does not exercise the broad-page SQL. A separate four-pair trace timed the SDK call inside the JSONL adapter; for the candidate the median was 108.1 µs inside vs 265.0 µs end to end. Another instrumented pass found medians of 30.9 µs in canonicalization, 18.1 µs finding candidates and 8.6 µs loading results. The latter was 12.5 µs on the old reader. Instrumentation perturbs timing; these are not additive or causal estimates. No evidence justifies weakening per-read verification.

Rejected two experiments: Darwin native canonicalization improved some pure TS tails but worsened both mixed tails and both 32-reader tails, with all nine intervals including equality. A wider DISTINCT query merging candidate selection and hydration barely changed warm matches (29.24 → 28.90 µs) while empty lookups rose 23.53 → 24.97 µs in process. Neither shipped. Keep the demonstrated broad-page gain separate from the open concurrent-reader regression.

Retained scripts and raw evidence in `.build/sdk64/`. Use the clean local candidate and the earlier kit environment. Rescore using `python3 -B benchmarks/sdk_diagnostic.py .build/sdk64/page-peers.jsonl` and `PYTHONPATH=benchmarks python3 -B .build/sdk64/tails.py .build/sdk64/tail-check.jsonl`. This is a warm development diagnostic, not release or first-call qualification.

## Format 65 reader controls

Only the SDK format gate changed from 17bf866. On the staged pair, ownership, schema, lifecycle, ranking, page hydration, traversal, context, source, cycles and reopen passed. Separate 1/8/32-reader controls passed all 492 openings and queries plus 492 uncommitted and 492 committed observations. No new latency claim.

## Format 66 reader controls

On the isolated macOS ARM64 pair, ownership, lifecycle, ranking, batch counts, lookup, traversal, context, source, cycles and reopen passed. Initializations and queries: 492/492. Live responses: 984/984. The matching SDK changed the format gate only, with no speed claim.

## Format 67 reader controls

On macOS ARM64 the matching reader passed 492/492 opens and queries at 1, 8 and 32 readers, plus 492 uncommitted and 492 committed live observations. Ownership, lifecycle, ordered ranking, lookup, traversal, context, source, cycle and reopen checks passed. Only the format check changed. This does not update the [timing comparison](#format-64-reader-tails-on-17bf866).

## Format 68 reader controls

On macOS ARM64 with the matching reader, the 1/8/32-reader controls passed all 492 opens and queries and all 984 observations around live commits. Ranking, ownership, lifecycle, traversal, context, source, cycle and reopen checks passed. These checks cover correctness, not tail latency.

## Format 69 reader checks

The Python [live client fixture](../tests/python_clients.py) verified ordered one-edge traversal, impact, deletion and restoration, missing and unused targets and the coverage signal. The isolated Node 24 reader passed 492 open/query/close cycles and 984 live answers at 1, 8 and 32 readers, ownership, lifecycle, ranking and type checks. No warm speed retest or broader Linux equivalence is implied. See the [archived hot-ID finding](../docs/REVIEW-2027-01-01.md#p1-sdk-warm--explain-the-linux-sdk-losses-by-operation).

## Format 70 SDK paths

[Matrix](sdk-paths-v70.csv) · [Runner](sdk-paths.cjs) · [Scoring](sdk_paths.py) · [ADR 098](../docs/adr/098.md)

The January reader review motivated this diagnostic. It does **not** replay
the Linux graph. On macOS ARM64, Node 24.20.0, use a single warm reader,
a synthetic TypeScript file, 55 functions and 651 directed calls including
cycles. The harness verifies the directed call multiset per engine and
matches paths by node name, file, declaration line, edge kind and call
line. It also checks IDs against that engine's endpoints. Paired adapters
must return identical complete objects. This does not compare response
bytes or claim identical validation overhead across products.

| Path | Previous → current p50 µs, paired | Current / release / dev p50 µs, separate comparison |
|---|---:|---:|
| One edge | 36.0 → 32.6 | 30.83 / 5.92 / 5.79 |
| Three-edge chain | 41.0 → 39.5 | 37.04 / 15.13 / 14.83 |
| Three edges through two 24-wide layers | 1,154.8 → 519.8 | 523.25 / 1,163.88 / 1,162.17 |
| Unreachable across a cycle | 1,160.6 → 575.3 | 605.96 / 1,198.33 / 1,187.83 |
| Direct destination in a wide layer | 778.6 → 41.8 | 43.96 / 787.83 / 794.79 |

Against the stronger pin per cell, six latency cells reached 2×, three
won below target and six lost. Mean process CPU met the target on three
of five cases. One request at a time, two warm-up rounds, twelve measured
rounds of twenty calls per engine and case. Reverse paired order or rotate
through all six three-engine orders twice. CPU includes the measurement
loop, not result verification. Nearest-rank p99 has only 240 observations
per cell. These are diagnostic colors, not confidence bounds.

Profiled separately: early discovery cut the wide direct lookup from 19
expansions and 456 rows to one and 19. The unreachable case still read
648 edges but no longer decoded their full node records. The three-hop
case read 601 rows instead of 648. The first paired run with narrow rows
improved the wide median from 1,197.5 to 532.2 µs. The final paired run
above also showed adverse short-path tails: chain p99 142.4 → 180.7 µs,
one-edge p99 143.0 → 144.6 µs and one-edge CPU 48.6 → 50.8 µs. With 3,072
observations per sparse case and both starting orders, neither tail loss
repeated. Chain p99 was 88.7 → 50.7 and 48.9 → 47.5 µs. Keep short paths
open: even the faster adapter is slower than either pin.

Run each command serially. BASE is the isolated 927e29d build. BG is a
matching build with the new adapter and identical launcher and worker.
Set CG_RELEASE and CG_DEV to the [built pinned checkouts](LOOKUPS.md).
Preserve stdout as JSONL. Single-build mode counts scans without timing.
Two-build mode compares adapters. Three-build mode compares both pins.

```sh
"$NODE24" tests/sdk_paths.cjs
"$NODE24" benchmarks/sdk-paths.cjs "$BG"
"$NODE24" benchmarks/sdk-paths.cjs "$BASE" "$BG"
BG_PATH_SPARSE=1 "$NODE24" benchmarks/sdk-paths.cjs "$BG" "$BASE"
"$NODE24" benchmarks/sdk-paths.cjs "$BG" "$CG_RELEASE" "$CG_DEV" > .build/paths.jsonl
python3 -B benchmarks/sdk_paths.py .build/paths.jsonl
```

Local raw evidence: `.build/paths70/`, including failed-to-repeat tails,
the early-return experiment, input and binary identities. No new memory,
storage, multi-reader or maximum-load qualification.

## Format 71 ID reads

On 9056529, `getNodesByIds([])` failed with a missing-method error.
Both pinned CodeGraph libraries provide it. [ADR 101](../docs/adr/101.md)
adds the API and reuses transaction statements. [Uncached batch
comparison](sdk-ids-v71-uncached.csv), macOS ARM64, Node 24.20.0: all
12 cells red. BG hot-ID p50 22.042 µs and sweeping-ID p50 21.000 µs
vs 0.125 µs on both pins. One batch of 55 IDs took 83.250 µs vs 3.958
and 4.041 µs. This is a whole batch, not time per node. The pins can
serve these nodes from their in-memory query caches. BG still checks
the filesystem on every public read. No conclusion about larger working
sets follows from 55 functions.

Use the [path fixture](#format-70-sdk-paths) with `--ids` instead of
path requests. Check every declared function and the exact 651-call
multiset, then verify every returned object against its engine's record
and every name, kind, file and line against the fixture. The batch probe
also checks duplicates, missing IDs and empty input. Each of six engine
orders runs twice after two warmup rounds. A round makes 110 requests
per engine, giving 1,320 samples per operation and engine. CPU includes
the timing loop, not result verification. Sub-microsecond cache hits
approach clock resolution. Do not extrapolate precise speedup ratios.

```sh
"$NODE24" --no-warnings benchmarks/sdk-paths.cjs --ids "$BG" "$CG_RELEASE" "$CG_DEV" > .build/ids.jsonl
python3 -B benchmarks/sdk_paths.py .build/ids.jsonl
```

## Format 71 page reuse

[Adapter comparison](sdk-batches-v71.csv) against 7478e2e. One reader,
same native pair, 55 nodes, serial trials with both starting orders. A
prototype cached only identical ordered pages. Reversing the IDs or adding
one absent ID made it 2.9% or 2.4% slower with the baseline first; neither
loss was conclusive with the candidate first. One separate peer trial of
that prototype returned a zero-nanosecond release hot-ID duration. The
scorer rejected the run; no flooring or timing substitution.

[Keyed rows](../docs/adr/102.md) reduced the median of 14 batch means
(128 requests each, two warmup rounds) in both orders:

| Repeated input | Baseline first, µs | Candidate first, µs |
|---|---:|---:|
| Same IDs | 90.70 → 24.27 | 92.26 → 23.96 |
| Alternating directions | 93.47 → 24.53 | 91.02 → 23.26 |
| One extra missing ID | 89.01 → 27.73 | 91.32 → 27.26 |

This fixture includes map iteration. The separate [pinned comparison](sdk-ids-v71.csv)
times the public method only. All 12 cells are **red**. BG batch p50
was 24.000 µs vs 4.042 release and 3.916 development. Hot and sweeping
single-ID p50s were 21.584 and 21.167 µs. Do not compare a batch to
one single-ID query or treat clock-resolution differences as precise
ratios. Bound memory and validate every read before trying a larger cache.

[Regular pages](sdk-pages-v71.csv) against 9056529, same launcher and worker:
checked ID batch means fell from 21.58 to 20.30 µs and 22.73 to 19.95 µs.
[Individual latencies](sdk-page-latency-v71.csv), a separate 1,792 requests
per operation per adapter per order: 19 p50s fell, one tied and nine of 40
p95/p99 cells rose. The largest p99 loss was empty search with the new
adapter first, 32.042 → 45.084 µs. Caller, file, top-eight and top-20
tails also rose in at least one order. No individual adverse cell repeated
in both orders. These are short one-reader diagnostics, not the
eight-reader transport test, a Linux replay or proof of a stable tail win.

Use 7478e2e as BASE for `--batches`. Compare to 9056529 for regular
pages, omitting the flag for batch means or using `--latency` for
individual samples. Do not mix the two. The scorer reports 95% paired
bootstrap ratio intervals only for batch means. Run the separate
[ID comparison](#format-71-id-reads) for both pins.

```sh
"$NODE24" --no-warnings benchmarks/sdk-pages.cjs --batches "$BASE" "$BG" > .build/first.jsonl
"$NODE24" --no-warnings benchmarks/sdk-pages.cjs --batches "$BG" "$BASE" > .build/second.jsonl
python3 -B benchmarks/sdk_pages.py .build/first.jsonl .build/second.jsonl
```

Local evidence: `.build/reader71/`. Node 24.20.0 on macOS ARM64.
Final SDK SHA-256 `3eea5faac1d7ac288e62e85db57ed27a373067309ef2f71225ba96c2ca616051`.
No change to the worker or on-disk format. No RSS or multi-reader
speed claim. A shell wrapper failed on an unbound empty option array
after the first two pairs; only the outstanding default pair was rerun.

## Format 71 disjoint endpoints

**SDK-CHURN · #34, #35.** On macOS ARM64, abde31a made alternating
disjoint batches of 55 IDs [6.0% and 5.0% slower](sdk-churn-v71-eager.csv)
than 7478e2e. Each miss built and retained an extra lookup map. Keep
the [bounded page](../docs/adr/102.md#admission-after-reuse) only after
evidence of reuse.

[Paired against abde31a](sdk-churn-v71.csv): disjoint batch time fell
93.14 → 90.35 µs with the old reader first and 95.10 → 89.00 µs with
the new reader first. Both paired intervals exclude equality. With
[7478e2e as baseline](sdk-churn-v71-selective.csv), disjoint medians
were still 0.7% and 1.6% higher, both intervals spanning equality.
Same and reversed pages were 11–12% slower than abde31a when it ran
first, faster when the candidate ran first. Partial-page intervals
included equality both ways. The earlier pilot showed the same order
sensitivity. Keep SDK-CHURN open. Check the first two requests and
longer disjoint streams before calling the issue resolved.

In two fresh processes per build (old/new/new/old), 32 readers in one
Node process alternated disjoint ID sets eight times. After two explicit
GCs the new process used ~5.09 MB JS heap vs ~5.78 MB and 71.0–71.2 MB
RSS vs 77.5 MB. With the same page repeated four times, both used
~5.78 MB heap. These are point samples, not peaks or evidence of
general savings. No memory target credited. Local scripts and raw data:
`.build/churn71/`. Use the page commands above with `--churn` in
both orders. Same 14 pairs and 128 queries per trial. Validate ordered
node identities, missing IDs, mutation isolation, generation changes
and owner restoration. Do not extrapolate the preceding pin comparisons.

## Format 85 macOS path checks

Node 24.20.0, macOS ARM64. Compare the adapter at 7227707 against
[ADR 116](../docs/adr/116.md) with the same format-85 binaries. On a
one-file index, the median of 16 batch means (256 reads each) was
19.98 µs for a hot ID. Resolving the workspace path alone took 8.67 µs.
Five more directory levels raised those values to 27.36 and 15.17 µs.
These separate measurements are not additive. The native realpath API
alone reduced the shorter path check to 7.66 µs but increased 10/20
single-query p99s, so we rejected that variant.

[Batch comparison](sdk-pages-v85.csv): all 20 median batch means fell.
The paired interval excluded equality in 19 cells; baseline-first
callers remained inconclusive. [Individual queries](sdk-page-latency-v85.csv)
improved in 20/20 p50, 20/20 p95 and 18/20 p99 cells. Same 10 operations,
two starting orders, 1,792 measured requests per operation per reader
per order. Both adapters returned identical ordered pages.

| Operation | Baseline first, p50 µs | Candidate first, p50 µs |
|---|---:|---:|
| By ID | 19.375 → 16.458 | 19.250 → 16.417 |
| Warm search | 27.208 → 24.250 | 27.125 → 24.084 |

**Remaining tail risk:** candidate-first top-four p99 rose 30.208 →
34.500 µs and top-64 rose 113.542 → 114.083 µs. A [focused repeat](sdk-focused-v85.csv)
in reversed starting order retained a smaller top-four loss (34.750 →
34.875 µs) but not the top-64 loss. This does not isolate a cause.

[Both pins](sdk-ids-v85.csv): 0/12 ID targets met. Hot-ID p50 was
18.708 µs versus 0.125 µs on both; batch p50 was 20.875 µs versus
3.875 and 3.916 µs. This is a different fixture. The scorer rejected
one zero-duration release hot-ID measurement in round 11 of the first
run. The second complete run passed validation. No timing was replaced.

Use the [page commands](#format-71-page-reuse) with the old and new SDK
directories and identical binaries. Omit `--batches` for batch means;
use `--latency` for individual queries. For the focused check restrict
the loop to top4 and top64, keeping all other checks. Use the
[ID commands](#format-71-id-reads) separately. Raw JSONL, profile,
rejected runs and binary hashes: `.build/identity85/`. No multi-reader
speed or system-wide memory claim.

## Format 146 ranked pages

On macOS ARM64, Node 24.20.0, repeated SDK searches were loading
the same rows from SQLite after Blood had already ranked them.
On 256 TypeScript files, 64 results took 98.33 µs per call versus
76.86 µs for the prepared ordered row lookup alone (median of 16
128-request batch means). Boundaries overlap. No subtraction.

[ADR 178](../docs/adr/178.md) compares the new SDK with b143027
using the same format-146 binaries and frozen synthetic index.
The fixture has 257 files. Both starting orders use two warm-ups
and 14 alternating pairs of 128 requests. Full returned objects,
including order and scores, must match. These are warm in-process
queries, not initial ranking, multiple clients or a CodeGraph comparison.

| Repeated page | p50 µs, old first | p50 µs, new first |
|---|---:|---:|
| 8 results | 28.167 → 16.458 | 28.375 → 16.334 |
| 20 results | 43.291 → 17.125 | 43.167 → 17.000 |
| 64 results | 100.500 → 20.291 | 101.125 → 18.667 |

[Per-request p50/p95/p99](sdk-page-latency-v146.csv): for 64 results,
p95 fell from 121.417 to 37.250 µs and 122.250 to 25.833 µs. p99 fell
from 165.750 to 116.000 µs and 157.208 to 78.708 µs. Eight-result p99
rose from 50.041 to 50.791 µs with the new reader first but fell in
the other order. [Batch intervals](sdk-pages-v146.csv) exclude equality
in both orders only for the three broad pages. Small pages, callers and
empty lookups showed some slower samples. No general improvement claimed.

[Alternating two different rankings](sdk-rotate-v146.csv) replaces
the one saved page every request. No consistent difference across orders.
For 64 results the baseline-first batch median rose 99.48 → 101.25 µs;
candidate-first fell 103.76 → 101.73 µs. Both paired intervals include
equality. Keep tail latency and disjoint queries open.

[Retained memory](sdk-page-heap-v146.jsonl): four fresh processes,
old/new/new/old. Each opened 32 readers, ranked once, then repeated
a 64-result query five times. After two explicit collections the new
readers used 6.11 MB JS heap versus 5.33 MB (~24 KiB more per reader).
Warm RSS was 74.76–74.84 versus 72.17–72.24 MB. Closing readers reduced
heap but not RSS in these samples. These are point samples, not peaks.

To repeat, use old and new SDK checkouts with **identical** native
pairs in their dist directories. Set OLD, NEW, OUT and NODE24 first.
Use a fresh output directory and run serially:

```sh
for mode in pages latency rotate; do
  set --
  if [ "$mode" != pages ]; then set -- "--$mode"; fi
  "$NODE24" benchmarks/sdk-pages.cjs "$@" "$OLD" "$NEW" > "$OUT/$mode-a.jsonl"
  "$NODE24" benchmarks/sdk-pages.cjs "$@" "$NEW" "$OLD" > "$OUT/$mode-b.jsonl"
  python3 -B benchmarks/sdk_pages.py "$OUT/$mode-a.jsonl" "$OUT/$mode-b.jsonl"
done
for dir in "$OLD" "$NEW" "$NEW" "$OLD"; do
  "$NODE24" --expose-gc benchmarks/sdk-page-heap.cjs "$dir"
done
```

Local evidence: `.build/pages146/`. The first shell wrapper stopped
after latency on an unset empty array. The batch-only rerun used no
mode argument. The separate rotation control was replayed with
`--rotate`. No timing was substituted.

## Format 146 shared page budget

Revision 3 vs e52c61a, macOS ARM64, Node 24.20.0. Same binary pair and
[page commands](#format-146-ranked-pages). [Two alternating rankings](sdk-rotate-v146-r3.csv)
now share a 64-row budget. Median of 14 batch means in µs:

| Results per query | Old first | New first |
|---|---:|---:|
| 8 | 29.03 → 17.06 | 28.98 → 17.23 |
| 20 | 44.30 → 17.53 | 43.89 → 17.23 |
| 64 | 101.75 → 102.44 | 101.19 → 100.74 |

Paired intervals exclude equality at 8 and 20 in both orders. Two full
64-row pages still evict each other. [Repeated queries](sdk-pages-v146-r3.csv)
show no clear change: all 20 batch intervals include equality. Keep
[per-request tails](sdk-page-latency-v146-r3.csv) separate. File p99
rose 129.625 → 151.125 µs with the old reader first but fell 170.459 →
149.250 µs in reverse. This operation does not use ranked pages.
[Warm heap](sdk-page-heap-v146-r3.jsonl) fell from 6.11 to 5.95 MB
across 32 readers vs revision 2. That is still higher than the earlier
uncached sample. These are not peak or system-wide memory results.

### Direct comparison with both pins

One reader per engine. Same 55 functions and 651 calls as the [ID
test](#format-71-id-reads). Two warm-up rounds, six engine orders
twice, 110 requests per round. Search checks the ordered source sites
including kind, path and line. Every timed result must match that
engine's corresponding warm page including scores. The score scales
and response contracts differ. Compare the lookup workload, not
calibration, payload size, cold startup or general relevance.

| Warm search p50, µs | BG revision 2 | BG revision 3 | CG release¹ | CG development¹ |
|---|---:|---:|---:|---:|
| Exact name | 26.917 | 27.083 | 60.000 | 59.750 |
| Two alternating names | 25.500 | 25.750 | 59.459 | 58.542 |
| Missing | 19.917 | 20.208 | 43.875 | 43.542 |
| One 24-result prefix | 17.000 | 17.042 | 139.959 | 139.584 |
| Two alternating 24-result prefixes | 44.541 | 17.000 | 138.250 | 137.417 |

¹ Pin results from the [revision 3 run](sdk-search-v146-r3.csv).
The [revision 2 run](sdk-search-v146-r2.csv) used the same inputs but
was separate, not a paired estimate. Revision 3 meets 15/20 search
targets. Five wins fall short: CPU for exact and missing, p99 for
missing and p95/p99 for alternating names. [Direct ID reads](sdk-ids-v146-r3.csv)
lose all 12 latency and CPU comparisons. Hot ID p50 was 20.041 vs
0.125 µs on either pin. A 55-ID batch took 22.833 vs 6.000 and
6.041 µs. Do not equate name search with lookup by a cached ID.

[Independent cost probes](sdk-identity-v146-r3.jsonl) use 16 alternating
rounds of 256 calls after four warm-ups. With eight ancestors, median
batch means were 18.627 µs for a hot ID, 16.747 for an empty validated
batch, 2.351 for a standalone prepared lookup, 7.173 for ancestor
checks and 6.566 for the remaining filesystem probes. With 13 ancestors
the hot ID rose to 24.173 and the ancestor probe to 12.452 µs.
Do not add these overlapping boundaries or remove consistency checks.

Use both pinned builds, a disposable home and no concurrent timed runs:

```sh
for mode in search ids; do
  "$NODE24" --no-warnings benchmarks/sdk-paths.cjs "--$mode" "$BG" "$CG_RELEASE" "$CG_DEV" > "$OUT/$mode.jsonl"
  python3 -B benchmarks/sdk_paths.py "$OUT/$mode.jsonl"
done
"$NODE24" --no-warnings benchmarks/sdk-identity.cjs "$BG" > "$OUT/identity.jsonl"
```

Local evidence: `.build/rotation146/`. These are development diagnostics.

## Format 146 macOS identity

Experimental optional SDK build, macOS ARM64, Node 24.20.0. [Build and
check the helper](../sdk/node/README.md#optional-macos-workspace-check)
only in a disposable copy. The default SDK still uses its portable
path walk. Both modes passed 492 open/query/close cycles and 984 live
responses, separately, through the [external kit](portable/README.md).
The native kit requires evidence of the loaded function in every child.

[Paired adapter diagnostic](sdk-pages-v146-r4.csv) against d303db7:
same CLI and worker. Both orders alternate 14 pairs of batches, 128
requests per adapter in each pair. The paired intervals for the ID
batch means exclude equality in both orders. [Individual queries](sdk-page-latency-v146-r4.csv)
on the same fixture (1,792 per order per adapter):

| By ID, µs | Prior first | Optional first |
|---|---:|---:|
| p50 | 17.458 → 10.666 | 20.458 → 12.125 |
| p95 | 21.708 → 12.958 | 22.625 → 13.834 |
| p99 | 31.167 → 19.792 | 27.750 → 19.250 |

[Separate probes](sdk-identity-v146-r4.jsonl) measured 10.71 and 10.85 µs
per hot ID under eight and thirteen ancestors. The ancestor and file
probes in that script exercise the portable operations independently.
They are **not** timings of individual native calls.

[Direct ID results](sdk-ids-v146-r4.csv): 12/12 red. Hot p50 was
14.583 µs vs 0.125 µs on both pins; a 55-ID batch took 23.083 vs
8.125 µs. [Warm search](sdk-search-v146-r4.csv) met 20/20 diagnostic
targets on the 55-function graph. An [earlier run](sdk-search-v146-r4-trial.csv)
with a different build identifier met 19/20. Empty-search p99 was
28.666 µs vs a 28.105 µs target. That trial also showed some slower
tails vs the portable reader, including callers p99 (203.625 → 228.583
µs, prior first). Host load rose sharply around the final checks. Do
not pool these runs or claim stable tail superiority.

Follow the [page commands](#format-146-ranked-pages) with OLD at
d303db7 and NEW at this revision, then the [pinned comparisons](#direct-comparison-with-both-pins)
with BG set to NEW. Set `BLOODGRAPH_SDK_MACOS=1` for these commands
in a subshell. Verify the candidate's `workspace` hash in each JSONL
header. The prior checkout does not use this flag. For the control,
omit the flag. Keep the two modes separate.

Two local builds matched helper SHA-256
`648bd4e6fe9f6055fd8e9e4a55fddf4494a5493b2149d3d32a6b909215b02fa1`.
The original temporary output name changed the code signing identifier.
Using a fixed filename in a new temporary directory removed this source
of variation. This is not independent distribution qualification.
Local evidence, including rejected probes: `.build/identity146/`.

## Format 146 dense neighbors

Revision 5, portable reader, Node 24.20.0 on macOS ARM64. On a
24-by-24 call graph with a cycle, a three-hop query returned 49 nodes
but revision 4 decoded 648 joined rows going out and 624 coming in.
[Batching repeated endpoints](../docs/adr/181.md) cut these to 82
and 81 respectively. Edge scans fell from 49 to 14 and 17. On a
disjoint tree, all 48 declarations still cross the boundary.

Median µs, one warm reader, 12 alternating rounds of 20 per side:

| Query | 9663158 first → new | New first → 9663158 | New / CG release / CG dev |
|---|---:|---:|---:|
| Chain | 45.4 → 42.8 | 37.9 → 40.8 | 37.7 / 21.4 / 20.8 |
| 24 direct callers | 67.5 → 66.8 | 66.2 → 66.8 | 66.4 / 44.5 / 43.8 |
| Disjoint tree | 210.9 → 183.6 | 191.8 → 218.5 | 185.5 / 206.3 / 205.4 |
| Dense callees | 1,318.6 → 386.2 | 380.5 → 1,281.8 | 379.7 / 1,243.9 / 1,238.2 |
| Dense callers | 1,240.7 → 403.2 | 410.8 → 1,271.0 | 406.1 / 1,199.4 / 1,189.8 |

[CPU and percentiles](sdk-neighbors-v146-r5.csv) show some worse tails.
In the prior-first run direct caller p99 rose from 131 to 188 µs and
mean CPU rose from 77 to 96 µs. Both reversed with starting order.
Direct calls never entered the batch. Do not claim a tail improvement
there. Against the pins, the chain and direct cases are still slower.
All three indexes matched 699 call pairs across 104 functions. All
queries reached the same endpoint sets. Only the chain matched ordered
edge projections across products. CodeGraph also supplies extra edge
metadata. These times are descriptive, not equivalent-response wins.

Use separate built roots for OLD (9663158) and NEW, with identical
Bloodgraph binaries and no optional helper enabled. Use the same
two offline reference builds as for [search](#direct-comparison-with-both-pins).
Run serially with Node 24 from the candidate checkout:

```sh
neighbors() { "$NODE24" --no-warnings benchmarks/sdk-paths.cjs --neighbors "$@"; }
neighbors "$OLD" > old-profile.jsonl
neighbors "$NEW" > new-profile.jsonl
neighbors "$OLD" "$NEW" > ab.jsonl
neighbors "$NEW" "$OLD" > ba.jsonl
neighbors "$NEW" "$RELEASE" "$DEV" > pins.jsonl
python3 benchmarks/sdk_neighbors.py ab.jsonl ba.jsonl pins.jsonl
```

The harness checks every complete timed answer outside the clock.
The paired runs also compare full steps between revisions. The pinned
run rotates all six orders twice. The fixture checks call multiplicity
before querying. See `tests/sdk_neighbors.cjs` for first-edge selection,
cycles, missing files, source-line ties, callbacks and committed edits.
Local raw evidence: `.build/neighbors146/`. The initial sandbox omitted
the compiler oracle; the corrected run passed in both reader modes.
