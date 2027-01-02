# Strict edit checks after expanding language support

For each of three pinned project copies, the [runner](edit_matrix.py) runs an eight-client high fan-in control and separate linked edits with one and eight live clients. Each cell has ten cycles of three edits. The high fan-in run edits the busiest eligible file. On the first cycle, compare the persisted graph after every edit with a fresh index. Linked edits also check that the caller gains or loses its dependency. No explicit refresh, no live user workspace and no retired questions.

Run `python3 benchmarks/edit_matrix.py --bin-dir dist` with prepared M1 inputs. The command keeps per-edit evidence under a new ignored directory, checks input and binary identity, and exits nonzero if any cell misses 30/30. Each row is a separate acceptance gate. Timings cover the edit through the final checked answer. A correct answer at or above 2,000 ms still fails. Use unrounded durations for the gate. With 30 edits, nearest-rank p95 is the second slowest observation and p99 is the slowest. These small samples are controls, not production tail estimates.

## eaa606a: missed the deadline

The last addition in the Microsoft TypeScript eight-client high fan-in test took 2,031 ms. The result and the live control were correct, but the row failed at 29/30. The target file had 213 importers. On this host the median for that row was 1,696 ms, compared with 1,494 ms in the [earlier M2 run](m2-second-edits.csv). The runs were not interleaved. Investigate rather than attributing the difference to a particular change.

[All nine cells](edits-eaa606a.csv). All 270 answers and their live controls were correct. All nine rebuild checks passed. Eight cells met the deadline on all 30 edits. The missed deadline remains a failure of this build.

## Investigating the writer

On a disposable copy of the Microsoft snapshot, a temporary instrumented worker timed discovery, extraction, graph resolution and commit separately. For a change to the most imported file, deleting and repopulating derived edges and bindings dominated the update. A 16 MiB SQLite page cache in the writer reduced the median of four exploratory syncs from 1.230 s to 1.122 s. A 32 MiB cache took 1.117 s. These were single-worker probes, not a live benchmark. Try the smaller setting only when recomputing the full graph. No extra cache for readers or for a no-change sync. Do not relax file verification, durability, transactions or timeouts.

## Whole-graph writer follow-up

[Second matrix](edits-v41-writer.csv): **30/30 in all nine cells**, with all nine fresh-index comparisons equal. In this experimental build the only change was the connection-local cache target for a writer that must recompute the full graph in an existing database. Existing readers and no-op updates do not acquire this cache. Index format stays v41.

| Eight clients, dense | Importers | Prior median → new median | New p95 | New maximum |
|---|---:|---:|---:|---:|
| CodeGraph | 157 | 1,209 → 1,068 ms | 1,176 ms | 1,251 ms |
| Microsoft TypeScript | 213 | 1,696 → 1,572 ms | 1,839 ms | 1,860 ms |
| Excalidraw | 143 | 866 → 811 ms | 950 ms | 967 ms |

The two complete matrix runs were sequential. They show a passing rerun, not a causal speed estimate. Linked results were mixed. CodeGraph single-client and Microsoft eight-client medians rose 1.3% and 1.4%. Excalidraw's one-client maximum rose 25% on a rename, although its rename median fell from 158 to 154 ms. Its eight-client p95 rose 11.2% while the median fell 1.0%. The linked projects exercise smaller dependency components. Keep the tail changes open for repeated paired runs rather than ascribing them to the full-graph cache.

To isolate one writer, run:

```sh
python3 benchmarks/sync_cost.py --previous /path/to/eaa606a/dist --project typescript
```

This separate diagnostic alternates the order of ten paired explicit syncs. It replaces a synthetic exported function on the same high fan-in path in each copy. It checks the expected marker and compares persisted graph tables after every pair, outside the timed interval. It includes CLI startup but not the source write, MCP, concurrent readers or automatic freshness. Sampled process-tree RSS can miss short spikes. The paired intervals use the same bootstrap as the cold comparison.

### Writer cache trade-off

All settings passed the graph comparisons against eaa606a. The initial local benchmark reader failed to open the WAL-mode disposable database read-only. Like the rebuild checker, the reader now permits SQLite to reopen its own temporary shared-memory file, then enables query-only mode. No user database is opened. Discarded the incomplete attempt.

| Writer page cache | Median elapsed | CPU | Sampled process-tree RSS |
|---|---:|---:|---:|
| [4 MiB](sync-v41-4m.csv) | −3.1% | −2.7% | +15.1% |
| [8 MiB](sync-v41-8m.csv) | −8.3% | −8.3% | +33.1% |
| [16 MiB](sync-v41-16m.csv) | −9.3% | −9.5% | +59.1% |

Each row has its own alternating baseline. The 16 MiB run was the one that passed the second live matrix. **Do not ship these settings based on the time improvement.** The memory increase is material even in a single writer. These are Bloodgraph build comparisons, not measurements against CodeGraph.

### Integer lexical keys

A second prototype sorted only reference rowid, symbol rowid and scope depth. It rejected conflicting targets by comparing the minimum and maximum rowids at the nearest depth, then looked up text fields for insertion. A new resolver test distinguishes repeated paths to the same target from genuine ambiguity.

[Ten paired syncs](sync-v41-integers.csv) showed median elapsed −1.3%, CPU −0.8%, sampled RSS −2.4% and storage −0.05%. All four intervals include equality. [The live run](edits-v41-integers.csv) still missed the Microsoft deadline: the eighth rename took 2,042 ms. The previous miss was an addition. Do not retain the extra joins without a demonstrated benefit. Both experiments leave the existing writer configuration and statement in place.

## Retry a committed snapshot without queuing for a second writer

A temporary instrumented build timed eight readers during an add, rename and removal in Microsoft TypeScript. On removal the updating process finished its sync at about 1,351 ms. The last waiting client acquired a write lock at about 1,535 ms, only to learn it did not need to write. These are elapsed times on separate clients, not a paired speed estimate.

[ADR 051](../docs/adr/051.md) lets a waiting client retry a read after another connection commits. The [contention test](../tests/sync_contention.py) held a second writer open. Both source variants timed out on the previous implementation. The new reader returns the expected symbol if the source matches again and refuses the stale answer otherwise. It still checks every hash. The default read path, explicit sync and cold indexing are unchanged.

For a matched comparison with eight live MCP clients per build:

```sh
python3 benchmarks/fresh_cost.py --previous /path/to/eaa606a/dist --project typescript
```

The two copies receive the same 30 changes, alternating which build goes first. Each action goes first five times per build. The timer includes writing the edit, all eight lookup responses and the CLI callee check. CPU sums the live clients and workers plus the reaped CLI child tree. Liveness controls and first-cycle rebuilds run outside the timed interval. A wrong answer, client loss or divergent rebuild invalidates the comparison. A missed candidate deadline returns failure with the scores intact. With ten pairs per action, p95 is the observed maximum. Treat the intervals as exploratory because edits share state within each build.

[Strict matrix with 15 ms polling](edits-v41-wait.csv): all nine workloads met 30/30 and all nine rebuilds matched. The slowest high fan-in change took 1,260 ms on CodeGraph, 1,677 ms on Microsoft TypeScript and 830 ms on Excalidraw. These repository names describe the inputs, not the engines. Every median was lower than the earlier eaa606a matrix, including all three single-client cases where there was no competing writer. That is a reason to compare interleaved runs rather than credit the change for the full difference.


### Fast polling cost

[Alternating against eaa606a](fresh-v41-poll.csv), the 15 ms retry version met all 30 Microsoft deadlines. So did eaa606a in this run. The new implementation improved median time by 1.8% for additions, 7.7% for renames and 3.5% for removals. **CPU increased by 17.9%, 19.2% and 12.9% respectively.** All three CPU intervals exclude equality. Addition p95 also rose from 1,752 to 1,843 ms. Reject fast polling. Retain the second-writer control and measure whether allowing SQLite to back off between version checks addresses the CPU cost.

[Allowing SQLite 75 ms of backoff](fresh-v41-backoff.csv) between checks improved elapsed medians by 4.5% for additions, 3.9% for renames and 9.8% for removals against a new alternating baseline. But CPU still increased by 13.5%, 17.9% and 16.9%. Each side met all 30 deadlines again. Less frequent polling did not resolve the CPU regression.

### CPU profile

To locate that cost, temporary builds read the process CPU clock around the stale check, lock acquisition, refresh and verified retry on six Microsoft edits each. In the 75 ms build the seven non-updating workers together spent 6–8 ms of CPU between detecting stale source and retrying. In contrast, the eight workers together spent **1,250–1,378 ms** on the retry, compared with **850–1,169 ms** in the original build. Those ranges come from separate profiling runs, not paired estimates. The problem was concentrated in rechecking files after a peer commit, not the wait loop itself.

The next version reuses a string buffer for one verification pass. It checks metadata once per path, bounds the actual read to detect a growing file and reads the project root once at the beginning and again at the end of the pass. It still checks the canonical path and hashes each file before and after the query. No content cache replaces a read.

[Ten new pairs per action](fresh-v41-scan.csv) against eaa606a on Microsoft TypeScript, eight clients. Both builds met all 30 deadlines and each passed three rebuild controls. This tested the revised worker before the separate CLI help change.

| Edit | Elapsed median, ms | 95% ratio interval | CPU median, ms | 95% ratio interval |
|---|---:|---:|---:|---:|
| Add | 1,663 → 1,480 | 0.844–0.921 | 2,505 → 2,555 | 0.948–1.062 |
| Rename | 1,678 → 1,526 | 0.864–0.958 | 2,574 → 2,530 | 0.934–1.066 |
| Remove | 1,723 → 1,535 | 0.841–0.968 | 2,530 → 2,587 | 0.958–1.091 |

Elapsed medians fell **11.0%, 9.1% and 10.9%**. The previously clear CPU penalty was no longer detected. CPU medians moved +2.0%, −1.7% and +2.2% respectively, and the intervals still allow smaller regressions. Do not claim a CPU improvement, a twofold speedup or a win over CodeGraph.

## Combined build 4797dd1

[Ten paired cold indexes](cost-v41-fresh.csv) of Microsoft TypeScript against eaa606a showed median elapsed −0.28%, CPU −0.11% and sampled RSS +1.23%. All three intervals include equality. Both had 57,385 calls. The index size median grew by 28,672 bytes (+0.043%). Its ratio interval narrowly excluded equality. Investigate rather than round it to zero.

In separate retained builds of the same snapshot, the two databases had identical canonical tables but 2,996 call and callback edge rows appeared in a different order. SQLite page counts shifted only in the path, source and destination edge indexes (+4, −5 and +3 pages respectively). These copies are not the timed trials. The observation identifies a source of variation, not a causal explanation for the full median difference.

[Strict matrix](edits-4797dd1.csv): **30/30 on each workload**, 270/270 correct and on time, all nine rebuild checks equal. Microsoft TypeScript with 213 importers and eight clients had a median of 1,514 ms, p95 of 1,631 ms and maximum of 1,725 ms. That clears this sample, not the broader release gate. The original 2,031 ms miss remains part of the record.

## Repeating namespace inserts

The namespace resolver grouped calls by importing file and iterated a randomized hash map. A [24-importer control](../tests/test_contracts.py) saw caller04 first rather than caller00. Visit paths in sorted order and references within each path in row order. Keep alias lookups hashed. This changes neither the resolver's targets nor the index format.

[Ten additional alternating pairs](cost-v41-ordered.csv) against 4797dd1: the previous index ranged from 66,322,432 to 66,387,968 bytes. The ordered build used **66,342,912 bytes on every trial**. This addresses variability in this sample, not the 30% storage goal or byte-for-byte reproducibility of arbitrary indexes. The elapsed, CPU, RSS and storage intervals all include equality. The candidate's worst elapsed time rose from 2,475 to 3,140 ms despite a lower median. Its CPU maximum fell. The aggregate data cannot identify a cause for that tail observation. Keep it open for replication and retain trial-level evidence.

## a4413e4: v42 edit replay

[All nine cells](edits-a4413e4.csv) passed 30/30 on macOS ARM64. Each edit returned correct results and kept the live control usable, with no silent stale answers. The three dense workloads matched fresh rebuilds at all nine checkpoints. Linked rows check dependencies instead. The slowest row was Microsoft TypeScript with 213 importers and eight clients: median 1,468 ms, p95 1,629 ms, maximum 1,643 ms. The previous run on 4797dd1 was not interleaved, so the lower observed maximum does not establish a speedup. Neither run measures competing watchers.

## 5883c8e: lexical capture replay

[Edit matrix](edits-5883c8e.csv). All nine workloads passed 30/30 on macOS ARM64, including live-session checks. All nine dense rebuild comparisons matched. Microsoft TypeScript dense edits at eight clients were slowest: median 1,473 ms, p95 1,639 ms and maximum 1,649 ms. That maximum is 6 ms higher than a4413e4. These runs were not interleaved, so the difference cannot establish the cost of the new resolver. The paired cold regression remains a separate finding.

## ff90e3c: transaction-local targets

[All nine cells](edits-ff90e3c.csv) passed 30/30. All nine dense rebuilds matched and the maximum was 1,646 ms. Versus the preceding, non-interleaved run, the Excalidraw linked median increased from 133 to 144 ms with one client and 300 to 328 ms with eight. Its dense median rose 5 ms. Linked medians on the other projects also rose by 0.3–12.5 ms. Investigate with alternating live edits before attributing these changes to the resolver.

## Alternating linked edits: 5883c8e vs ff90e3c

Run each project with one and eight clients. Each build has its own live sessions, temporary home and copy of the input. Alternate which build goes first, five times each per action. Time an edit through all live answers and verification of the caller's dependency. Check the persistent marker separately. CPU includes the clients, workers and one-shot dependency check. The sampler uses the build directory to distinguish the two sets of live processes. Use two different directories. No CodeGraph watcher is timed.

```sh
python3 benchmarks/fresh_cost.py --previous /path/to/5883c8e/dist --project excalidraw --linked --clients 8
```

[Six cells, 180 pairs](linked-ff90e3c.csv). Both versions passed 30/30 in every cell. The earlier linked slowdown was not established: no elapsed or CPU median had a 95% paired interval wholly above 1. Only Excalidraw additions at one client were clearly lower in this sample (elapsed −3.0%, CPU −2.7%). The other 34 intervals include equality. Multiple comparisons and ten samples per action limit interpretation. These results cannot exclude a smaller regression.

[Three repeat cells, 90 more pairs](linked-repeat-ff90e3c.csv). We repeated the conditions where the first candidate maximum rose by more than 5% for any action or metric. With ten observations the reported p95 is that maximum. The Microsoft one-client rename maximum changed from 222 vs 182 ms to 179 vs 185 ms. The CodeGraph eight-client delete maximum changed from 257 vs 236 ms to 234 vs 237 ms. For Excalidraw eight-client additions, CPU maxima were still higher (2,010 vs 1,987 ms), despite a lower median. Wall maxima reversed direction (374 vs 350 ms). All 90 pairs met their deadlines. Tail variability remains unresolved. Keep both runs; do not select the faster trial.

## a8d5528: sibling defaults

[All nine cells](edits-a8d5528.csv) passed 30/30 on macOS ARM64, with nine matching rebuilds. The slowest workload remained Microsoft TypeScript dense edits with eight clients: median 1,459 ms, p95 1,616 ms and maximum 1,635 ms. Relative to ff90e3c, dense medians rose 36–41 ms on all three projects. Linked medians fell with eight clients, while one-client CodeGraph and Microsoft medians rose 3–5 ms. The two matrices ran separately. These differences warrant alternating comparisons, not a claim about resolver cost.

## Alternating dense edits: ff90e3c vs a8d5528

The higher medians in the separate v44 run did not repeat consistently. We alternated two sets of eight live clients, ten pairs per action in each project, five in each order. Run `python3 benchmarks/fresh_cost.py --previous /path/to/ff90e3c/dist --candidate /path/to/a8d5528/dist --project typescript`, then repeat for `codegraph` and `excalidraw`.

[All 90 pairs](dense-a8d5528.csv) were correct and on time. All nine rebuilds per build matched. Relative median elapsed changes ranged from −2.1% to +0.9%, CPU from −2.9% to +2.1%. All 18 paired 95% intervals include equality. The largest elapsed observation was a Microsoft removal, 1,608 ms on a8d5528. Its addition maximum rose by 39 ms. Ten observations per action make p95 the maximum, so these runs cannot rule out tail regressions. These are comparisons between Bloodgraph builds, not against CodeGraph.

## d058fd6: MCP recursion and namesakes

[All nine cells](edits-d058fd6.csv) passed 30/30 on macOS ARM64. Nine dense rebuilds matched. The slowest workload remained Microsoft TypeScript dense edits at eight clients (median 1,470 ms, p95 1,623 ms, maximum 1,643 ms). The CodeGraph dense median fell 1 ms vs a8d5528. The other eight medians rose by 4–19 ms. The Microsoft one-client linked maximum rose from 174 to 227 ms, although p95 rose by only 4 ms. This matrix was not interleaved with a8d5528. Recheck these differences separately from the warm neighbor timings before attributing them to the new query logic.

## 9116dbb: failed freshness gate

[Original v45 run](edits-9116dbb.csv) on macOS ARM64. Eight workloads passed 30/30. Microsoft TypeScript dense edits with eight live clients passed **29/30**. The ninth rename of the probe in `src/compiler/types.ts` (213 importers) took 3,143 ms. All answers and dependency checks were correct, the clients remained usable, and all nine rebuild comparisons matched. A late answer still fails. Do not qualify this version from a passing rerun.

The median in this workload fell from 1,470 ms at d058fd6 to 1,460 ms, while p95 rose from 1,623 ms to 1,932 ms. Four edits following the miss took 1,832, 1,729, 1,710 and 1,932 ms. CodeGraph dense p95 also rose, from 876 to 999 ms. Separate runs cannot identify the cause. The original measurements do not separate the file write, live requests and one-shot dependency check.

### Isolating edit delays

Compare d058fd6 to 9116dbb: [30 alternating pairs](dense-9116dbb.csv), [timing breakdown](phase-9116dbb.csv). Both passed all 30, with three matching rebuilds each. All six median intervals include equality. The original outlier did not recur. Live requests took a median 94.5% of the v45 elapsed time. The separate dependency query grew from 15 to 161 ms over the run. The file write took less than 1 ms every time. These measurements do not identify the cause of the earlier 3,143 ms result.

Sample the on-disk main database and write-ahead log (WAL) after checking live clients, outside the deadline. The WAL length measures allocated bytes, not necessarily outstanding changes. A [first experiment](dense-early-checkpoint.csv) asked SQLite to truncate immediately after the automatic commit with zero busy wait. It worked with one updating client and an idle connection but failed to limit growth with eight concurrent clients. [Both builds](phase-early-checkpoint.csv) ended with 719,644,552 WAL bytes next to a 67,239,936-byte database. Reject that timing for the checkpoint.

Use `python3 benchmarks/fresh_cost.py --previous /path/to/9116dbb/dist --project typescript --phases /new/file.csv`. The two builds run independently in temporary roots. Each edit includes file write, the full live batch and one-shot dependency check. First and last client columns measure the shortest and longest individual RPC, not timestamps. The separate rebuild and session checks remain mandatory.

### Keep the automatic writer through verification

[ADR 055](../docs/adr/055.md) · [Paired results](dense-verified-read.csv) · [All measured edits](phase-verified-read.csv)

Run the same eight-client test on the Microsoft snapshot against 9116dbb. The stale request retains the connection it already opened for writing, **not** the write lock, while it verifies the final answer. After the read transaction ends, only the committing client requests a checkpoint without waiting on other snapshots.

| Action | Median elapsed before → after | Median CPU before → after | Slowest elapsed before → after |
|---|---:|---:|---:|
| Add | 1,471 → 1,316 ms | 2,583 → 2,437 ms | 1,622 → 1,479 ms |
| Rename | 1,523 → 1,348 ms | 2,607 → 2,470 ms | 1,649 → 1,413 ms |
| Remove | 1,506 → 1,324 ms | 2,571 → 2,420 ms | 1,642 → 1,382 ms |

Both builds passed 30/30 and all three rebuilds matched for each. Median elapsed improved 10.5–12.1%, process-tree CPU 5.3–5.9%. Each paired 95% interval favored the candidate. At ten pairs per action, p95 is the maximum. Repeated edits share state, so these intervals do not establish production tail reliability.

On the final edit the dependency check fell from 164 to 8.5 ms. The candidate WAL was absent or empty after 28/30 checks. The largest observed length fell from 719,644,552 to 26,672,912 bytes. These are samples after answering, not peak usage during the write. The main database ended at 67,239,936 bytes on both. This experiment isolates accumulating cost. It does not explain the entire 3,143 ms outlier, guarantee bounded WAL growth with long-lived readers, or establish a win over CodeGraph.

## 0d93795: full matrix after writer changes

[All nine workloads](edits-0d93795.csv) passed 30/30 on macOS ARM64, with 9/9 matching dense rebuilds. The slowest workload remained Microsoft TypeScript dense edits at eight clients. Its median was 1,326 ms, p95 1,417 ms and maximum 1,426 ms. No incorrect or silent stale answers occurred. The WAL was empty or absent after all 30 Microsoft edits, all 30 CodeGraph edits and 28/30 Excalidraw edits. These are post-edit observations, not peak values or guarantees under continuous writes.

Relative to the separate 9116dbb matrix, all dense medians fell. Linked medians rose by 1.0 ms for Microsoft with one client and 3.5 and 13.9 ms for Excalidraw with one and eight clients respectively. CodeGraph one-client p95 rose 4.2 ms despite a lower median. These were the four conditions selected for alternating-order checks.

[120 alternating linked pairs](linked-0d93795.csv) against 9116dbb passed on both builds. At one client the candidate took 3.4% longer on median additions to both CodeGraph and Excalidraw. These were the only two of 24 elapsed and CPU median ratio intervals excluding equality. On [60 more pairs](linked-repeat-0d93795.csv) both builds passed again. The same two medians changed by +1.5% and −2.2% respectively and all 12 intervals included equality. These are exploratory intervals, not a simultaneous significance test.

The slowest single-client Excalidraw addition took longer on the candidate in both runs (163 vs 145 ms, then 167 vs 160 ms). With ten observations per action, p95 is the maximum. Keep that tail open. A trial removing explicit checkpoints while retaining the writer failed the idle-reader regression test (123,632 bytes left instead of zero). Discarded it and reran all seven contention tests on the restored, byte-identical worker.

## f63981d: typed getters

[Full matrix](edits-f63981d.csv) on macOS ARM64: 30/30 on each workload, 270/270 total and 9/9 matching dense rebuilds. No incorrect or silent stale responses. Compared with 0d93795 in separate runs, dense medians rose by 7.7 ms on CodeGraph and 29.5 ms on Microsoft TS and fell 16.3 ms on Excalidraw. Three of six linked p95s rose by more than 5 ms (Microsoft with one and eight clients and CodeGraph with eight).

Microsoft TS dense p95 rose 248 ms and maximum rose 350 ms. Its first cycle accounted for all three slowest edits. The first rename took 1,776 ms including 1,766 ms waiting for live clients and 10 ms for a dependency check. All eight clients took at least 1,724 ms. The post-edit log was empty or absent. That is different from the earlier accumulating-log symptom.

[30 alternating pairs](46b-ms-dense.csv) · [Per-edit phases](46b-ms-phases.csv) on the Microsoft dense workload at eight clients, 0d93795 vs f63981d. Both builds met all deadlines, matched each rebuild and had empty or absent logs at all 60 post-edit checks. The highest elapsed times were 1,450 and 1,447 ms respectively. None of the six median elapsed or CPU intervals excluded equality. The candidate had a higher maximum CPU cost on additions and a higher elapsed maximum on removals. The earlier 1,776 ms rename did not repeat. Its cause is still open.

## 7815578: batch construction

[Full macOS ARM64 matrix](edits-7815578.csv): all nine cells passed 30/30 and all nine dense rebuilds matched. No stale or incorrect answers. The largest elapsed time was 1,428 ms for Microsoft TS, compared with 1,776 ms in the separate f63981d run. Each linked median and p95 was lower. Dense medians were higher by 4 ms on CodeGraph, 18 ms on Microsoft TS and 10 ms on Excalidraw. CodeGraph dense p95 rose 16 ms, Excalidraw p95 rose 3 ms and Microsoft p95 fell 240 ms. The two matrices alone cannot establish that the build caused these changes.

[90 alternating dense pairs](dense-7815578.csv) against f63981d: both builds passed all edits and each of the nine full-rebuild comparisons. Of 18 median intervals, 16 included equality. The Excalidraw rename was the exception: median elapsed fell 3.6% and CPU fell 5.5%. The higher medians from the separate runs did not recur consistently.

At ten pairs per action, p95 is the maximum. Elapsed maxima increased for CodeGraph rename and removal, Microsoft rename and Excalidraw removal by 3–14 ms. All three Microsoft CPU maxima increased (5–63 ms), as did Excalidraw removal CPU (+145 ms). Keep the tails open even though every edit passed.

[Storage after edits](dense-storage-7815578.csv): after the thirtieth edit, the candidate main database was smaller by 192 KiB on CodeGraph, 372 KiB on Microsoft and 252 KiB on Excalidraw. Both builds had an empty or absent log at the final check. The candidate had one nonempty post-edit sample on Microsoft (26.6 MB) and the previous build had one on Excalidraw (5.6 MB). These observations after responding are not peak storage estimates or an upgrade test.

## 96ce6f2: scoped receiver changes

[All nine workloads](edits-96ce6f2.csv) passed on macOS ARM64: 30/30 correct and timely in each, 270/270 total, with all clients still connected and all nine dense rebuild checks equal. The slowest observed answer was a Microsoft TypeScript dense rename at 1,392 ms. No incorrect or silent stale response was observed.

Compared with the separate [7815578 run](edits-7815578.csv), dense medians fell by 6 ms on CodeGraph, 59 ms on Microsoft TS and 10 ms on Excalidraw. CodeGraph and Excalidraw dense maxima rose 16 and 4 ms respectively. Both occurred on removals. The Microsoft dense maximum fell 36 ms.

Two linked medians rose: CodeGraph with eight clients (+6.9 ms) and Excalidraw with one (+4.2 ms). All three single-client maxima rose. The largest increase was Microsoft TS, 171 to 228 ms, on a rename. Its ten renames had a median of 163 ms. The CodeGraph eight-client maximum also rose 15 ms. These are unpaired observations. Repeat in alternating order before attributing the shifts to resolution cost. This matrix does not cover sustained daily use.

## Index v48: missed deadlines during concurrent development

[Early stress matrix](edits-v48-early-stress.csv), worker SHA-256 `b03b26dffdf65b2d59937bda8210cc7ad6de7205e544046adb616a33aa5339c1`. This was the development worker after captured constructors and before factory chains. A separate TypeScript indexing benchmark and other development work overlapped. Do not compare these timings as a paired trial with 96ce6f2.

**Failed: 8/9 workloads.** Each linked cell and both other dense cells passed 30/30. Microsoft TS dense with eight readers passed only 27/30. All 270 answers were correct, all clients stayed connected, and all nine rebuild checks matched.

| Zero-based cycle | Edit | Total ms | Reader range ms | Dependency check ms |
|---:|---|---:|---:|---:|
| 6 | Remove | 2,800 | 2,727–2,789 | 11 |
| 7 | Add | 2,938 | 2,783–2,915 | 22 |
| 7 | Remove | 2,334 | 2,299–2,324 | 10 |

The source write took under 0.3 ms each time. Even the fastest reader missed the deadline. The dependency check followed the live query, so neither the write nor a single slow reader accounts for the misses. The shared update and host load need separate measurements. A subsequent pass would not erase this failure.

## Index v48: alternating dense edits

[30 matched pairs](v48d-dense.csv) · [Per-edit phases](v48d-dense-phases.csv). The next comparison ran the revised worker (SHA-256 `cc8c58cfe73233b26feb13e816d3be2988df695fadc91404f13836fa4f0d6156`) against 96ce6f2 on Microsoft TypeScript with eight live readers. The separate cold indexing run continued. This was not the identical load or worker from the failed stress run. Both builds passed 30/30 and all three rebuild checks. No change to the two-second threshold.

| Change | v47 → v48 median ms | CPU ms | v47 → v48 maximum ms |
|---|---:|---:|---:|
| Add | 1,370 → 1,385 | 2,399 → 2,486 | 1,514 → 1,455 |
| Rename | 1,347 → 1,370 | 2,434 → 2,485 | 1,459 → 1,404 |
| Remove | 1,353 → 1,369 | 2,446 → 2,425 | 1,440 → 1,385 |

All three elapsed medians rose. CPU rose for additions and renames. All six paired intervals include equality. Lower maxima in these ten pairs per action do not establish better tails. Reproduce the earlier burst with controlled competing load and instrument the shared writer before attributing the missed deadlines to a particular change.

[Full replay on the revised worker](edits-v48-replay.csv): **9/9 workloads passed**, 30/30 in each. All 270 answers were correct and timely. All nine dense rebuilds matched. Slowest response: 1,415 ms on Microsoft TS. The separate TypeScript indexing benchmark continued but no additional build was running. This does not isolate a cause or reproduce the full competing workload.

Against the separate v47 run, Microsoft and CodeGraph dense medians rose 56 and 27 ms. Excalidraw dense median fell 12 ms but its maximum rose 47 ms. All three linked single-client medians rose by 2–8 ms. Linked eight-client medians rose 8 ms on CodeGraph and 3 ms on Microsoft and fell 22 ms on Excalidraw. These unpaired changes warrant follow-up rather than credit as improvements.

## Dense publication and controlled load

On a disposable copy of Microsoft TypeScript, the busiest file had 213 importers. A timing probe in the revised v48 writer attributed 974 ms of one 1,216 ms explicit sync to global resolution. Deleting derived edges and bindings took 136 ms. Binding took 232 ms and the general call statement took 374 ms, including insertion. These are exploratory timings, not an attribution of the original scheduling delays. [ADR 063](../docs/adr/063.md) retains complete resolution but skips rewriting unchanged edge groups.

With the M1 sources and both pins prepared, build the worker and populate Cargo's local dependency cache first. Set `NODE24` to the Node 24 executable used by the development reference. Run from the repository root:

```sh
python3 benchmarks/stress.py --node "$NODE24" --bin-dir dist > .build/stress.csv
```

This is deliberately expensive. The runner starts clean, six-job offline release builds of the current native source in temporary target directories. It indexes separate copies with the CodeGraph 1.6.7 release, using isolated homes, no daemon and the cold vendor policy. After two seconds it starts the dense changes. If one process remains, the runner can start a second build after 20 seconds or a second index after 55 seconds. It waits for successful child exits before reporting. Each edit must overlap at least one continuously live process of each kind. This verifies process lifetimes, not identical CPU utilization or scheduling. It does not time CodeGraph as a competitor.

| macOS ARM64, 8 readers | Timely | Median ms | p95 ms | p99 / max ms | Rebuilds |
|---|---:|---:|---:|---:|---:|
| [Original v48 stress worker](stress-v48-early.csv) | 27/30 | 1,615 | 2,034 | 2,074 | 3/3 |
| [Staged v48 writer](stress-v48-staged.csv) | 30/30 | 1,462 | 1,717 | 1,741 | 3/3 |

All answers were correct and all clients stayed connected. Both runs had process overlap on all 30 edits. The original run had two builds throughout 24 edits and two index jobs throughout seven. The staged run had two builds throughout 24 edits and two index jobs throughout four. The original worker missed three additions (cycles 3, 8 and 9). The earlier failure involved an addition and two removals. The deadline failure reproduced, not its exact timing or edit sequence. The two stress trials are not paired: different v48 semantics, build inputs and load overlap. A passing cell is not evidence for the other eight cells or sustained use.

Worker SHA-256: original `b03b26dffdf65b2d59937bda8210cc7ad6de7205e544046adb616a33aa5339c1`; staged `0bb4a3ab5ce14a1942a1f4c544c9239321b63d6bd623304fc6e66adb2f9e7630`. Both used client `36f81a7644a59d842046812538c30d5bd0f995fcc3e8ca06ae6382d20f2d1001`. Rebuild comparisons now include `next_roots` as the seventh table. The runner, scorers and progress check all reject 2,000 ms exactly.

### Paired writer comparison

[Alternating dense edits](v48-staged-dense.csv) · [Per-edit phases](v48-staged-dense-phases.csv). Without intentional background load, compare the worker from 28e3937 (`cc8c58cf…`) with the staged worker on separate identical Microsoft copies, eight live clients per build. Ten pairs per action, alternating order. Both passed 30/30 plus three rebuilds each.

| Action | Median elapsed ms, prior → staged | Median CPU ms, prior → staged | Slower-tail elapsed ms, prior → staged |
|---|---:|---:|---:|
| Add | 1,343 → 1,134 | 2,497 → 2,205 | 1,354 → 1,148 |
| Rename | 1,340 → 1,129 | 2,476 → 2,231 | 1,367 → 1,145 |
| Remove | 1,339 → 1,135 | 2,469 → 2,248 | 1,383 → 1,217 |

Median elapsed fell 15–16% and measured CPU fell 9–12%. All six paired intervals excluded equality. The tail column is nearest-rank p95, the maximum of only ten observations per action. Removal still had the highest maximum. This measures a writer change, not the release comparison to CodeGraph.

```sh
python3 benchmarks/fresh_cost.py --previous /path/to/28e3937/dist --candidate dist --project typescript --clients 8 --phases .build/staged-phases.csv
python3 benchmarks/sync_cost.py --previous /path/to/28e3937/dist --candidate dist --project typescript
```

[Ten paired explicit syncs](sync-v48-staged.csv) cut the median from 1,200 to 950 ms and CPU from 1,186 to 943 ms. All seven graph tables matched after each pair. The median index shrank 98,304 bytes (0.15%). Median sampled RSS **rose** 81,920 bytes (0.19%). Its ratio interval, 0.987–1.067, includes equality. Temporary tables and sorts can consume space even when the persistent index shrinks. The size of SQLite temporary files was not sampled. Do not infer a memory saving or a 30% storage improvement.

### Standard matrix and regression checks

The [serial replay](edits-v48-staged.csv) passed 30/30 separately in all nine workloads. All 270 edits had correct answers, live controls and elapsed times below two seconds. All nine dense rebuild checks matched. The maximum, 1,201 ms, was on Microsoft TypeScript. The [seven-table cold comparison](equivalence-v48-staged.csv) against 28e3937 matched on all 1,444 input paths, including the 211-file language matrix with its existing 16 diagnostics. These checks test different things: equal initial graphs do not establish equal updates.

Compared with the unpaired [previous matrix](edits-v48-replay.csv), all three dense medians and maxima fell. The eight-reader linked Excalidraw median rose 309 → 338 ms and maximum rose 332 → 357 ms. The CodeGraph single-reader median rose 0.9 ms; the Microsoft and Excalidraw single-reader p95s rose by less than 0.1 ms. These linked workloads use the small-component path, not staged publication. Repeat each affected workload with alternating order.

[120 alternating linked pairs](v48-staged-linked.csv) passed for both builds. To repeat, add `--linked` to the fresh-cost command above, omit `--phases` and use one client on each project, then eight on Excalidraw. The eight-reader median increase did not repeat: separate action medians fell by 0.3–2.5 ms. The addition maximum rose by 7.7 ms and sampled CPU maximum by 81 ms. CodeGraph single-reader removal maxima rose 2–3 ms. These are ten observations per action, not sustained tail estimates.

Two action pairs had median intervals excluding equality: Excalidraw single-reader renames improved by about 1.5%, but Microsoft single-reader additions regressed by 2.5% elapsed and 2.7% CPU (about 4 ms each). Keep both observations even when a reversal does not reproduce them.

[Reversed the first build](v48-staged-linked-reversed.csv) on Microsoft with one client: here `previous` is staged and `candidate` is 28e3937. The staged addition was now 1.9 ms faster and used 2.0 ms less CPU. All six intervals included equality. The direction depended on the trial; neither a reproducible linked regression nor an improvement is established. Keep the workload in the longer session suite.

## Scope-aware TypeScript worker v50

[Standard matrix](edits-v50-replay.csv): 270/270 timely and correct. Each cell passed 30/30 and all nine rebuild comparisons matched. The maximum was a Microsoft dense addition at 1,213 ms: 1,144 ms for the live check, 69 ms for dependent queries and under one millisecond for the edit. The SDK and client were not changed during measurement.

Compare the [previous standard matrix](edits-v48-staged.csv) as an unpaired diagnostic only. Dense median latency rose by 9 ms on CodeGraph and 2 ms on Microsoft, and fell 25 ms on Excalidraw. CodeGraph's dense maximum rose by 46 ms on a rename, of which 703 ms was the live check. The new rules scan extra field annotations during full resolution. The timings alone do not establish their cost. Repeat dense updates in alternating order and profile the resolution work before changing caching.

Linked medians fell except on eight-reader Microsoft (+1.8 ms). The largest increases in linked maxima were a Microsoft addition with eight readers (+53 ms), an Excalidraw rename with one (+34 ms) and a CodeGraph removal with one (+27 ms). CodeGraph's eight-reader maximum also rose 6 ms. These are small-component updates, not a full graph rebuild. Keep the tail comparison open. No relative CPU, memory or throughput improvement is established by this matrix.

**Concurrent load failed.** [Microsoft dense stress](stress-v50.csv) passed only 27/30. Every query was correct, eight readers survived and all three rebuilds matched. Median 1,552 ms, p95 2,314 ms, maximum 2,419 ms. The cycle 7 removal (2,027 ms), cycle 8 addition (2,419 ms) and rename (2,314 ms) all overlapped two builds and two index jobs. So did four passing edits, including the next removal at 1,999.854 ms. All eight readers exceeded two seconds on the addition and rename. Two seconds is still a failure, even though the console rounds the passing removal to 2,000.

On each miss the edit took under one millisecond, dependent queries under 19 ms, and the live check over two seconds. This points to work shared by readers or system contention, not just a slow dependent query. It does not isolate a cause. The earlier staged stress success had only four edits overlapping two index jobs. Do not attribute this entire difference to scope resolution. Profile the common writer under load and repeat before proposing any pilot.

Worker SHA-256 `778c01315e6a79a97cca5ea8869e5165232ad10ca509c86ddb4430d2721097b7`; client unchanged from the staged v48 stress trial.

## Controlled load on 81b3830

[Thirty edits](stress-v51.csv) met the strict deadline. The median was 1,479 ms, p95 1,791 ms and maximum 1,863 ms (last removal). Eight readers stayed connected, all answers were correct and all three rebuilds matched. Every edit overlapped a build and an index. Five overlapped two builds and two indexes, versus seven in the v50 failure. The [guarded factory change](RECEIVERS.md#guarded-reassignment-v51) was not a contention fix. This passing sample does not rule out the observed failure.

Worker SHA-256 `585f80528561ec209d506f91757e42e778aa55e1d75ea0e016eea86d362d8a4f`. Same client and launcher as the v50 stress run. The progress monitor checks timing components, overlap, rebuild positions and client outcomes before reporting this one cell separately from either nine-cell matrix.

## Nearest scope comparison v51

[Decision: rejected](../docs/adr/067.md) · [Initial graphs](equivalence-v51-levels.csv) · [Explicit sync](sync-v51-levels.csv) · [Reverse order](sync-v51-levels-reversed.csv) · [Live readers](v51-levels-dense.csv) · [Phases](v51-levels-phases.csv)

Compare 81b3830 to a disposable build replacing only the final part of `CALLS` in `native/src/resolve.rs`. Replace the text from `), lexical AS (` through the final SQL semicolon with:

```sql
), levels AS (
    SELECT k,path,src,relation,line,depth,
           CASE WHEN min(dst)=max(dst) THEN min(dst) END dst
    FROM choices GROUP BY k,depth
), nearest AS (
    SELECT path,src,dst,relation,line,max(depth) FROM levels GROUP BY k
) INSERT INTO edges SELECT path,src,dst,relation,line,1 FROM nearest
  WHERE dst IS NOT NULL;
```

Build both pairs separately. Use the paired writer commands above with the unmodified pair as `--previous`. Repeat explicit sync with the paths exchanged. Seven tables matched on 1,444 input paths, and after each of 20 paired explicit syncs. On Microsoft TS, the grouped query reduced median explicit elapsed time 2.6% in the first ten pairs and 0.8% with the build labels reversed. CPU fell 2.1% and 1.2% respectively, but the first interval included equality. Sampled median RSS rose 0.7% and 1.8%, with both intervals spanning equality. No persistent size change.

Both versions passed all 30 eight-reader edits without background compilation. Median rename time fell 18 ms, removals fell 8 ms and additions rose 1 ms. Only the rename elapsed interval excluded equality. Median rename CPU rose 8 ms. Addition and removal CPU maxima rose 28 and 69 ms. The high addition sample occurred on the first pair and the live check took 1,168 of 1,177 ms. With only ten pairs per action and no clear CPU difference, do not claim a concurrency fix. This experiment did not change the distributed source query or index version.

## Standard replay on cbd6514

[Serial matrix](edits-v52-replay.csv): 270/270 correct and timely, 30/30 separately and all nine rebuilds equal. The Microsoft dense maximum rose 123 ms over the unpaired v50 trial, to 1,336 ms (cycle 3 removal). The Excalidraw dense maximum rose 192 ms to 805 ms (cycle 9 rename). The live checks accounted for 1,327 and 795 ms respectively. The three dense medians differed by less than 1 ms from v50. These tail observations do not establish either a stable regression or a fix.

CodeGraph linked eight-reader median rose 226 → 255 ms, with a 298 ms addition maximum. CodeGraph and Microsoft single-reader p95s rose by 11 and 19 ms, and Excalidraw eight-reader p95 by 8 ms. The latter three medians fell. Compare the affected workloads in alternating order before assigning a cause. No build/index stress trial ran on this pair.

## Standard replay on 871692b

[All nine cells](edits-871692b.csv) passed for v55, with all eight clients retained where requested, 270/270 timely and correct answers and 9/9 rebuild comparisons. Maximum 1,378.638 ms on Microsoft TS. This was not the simultaneous compilation and indexing stress test.

Compared with the unpaired v52 series, dense median latency rose on all three projects: CodeGraph 671 → 723 ms, Microsoft TS 1,141 → 1,206 ms and Excalidraw 594 → 648 ms. All single-client linked medians rose too. Eight-client linked medians rose on Microsoft TS and Excalidraw but fell on CodeGraph. The slowest single-client Excalidraw edit rose from 147 to 208 ms. Repeat with alternating order before assigning causes. No deadline or correctness criteria changed.

## Controlled load on 0f6d063

[Microsoft TypeScript, eight readers](stress-v56.csv): **29/30** under simultaneous release compilation and CodeGraph indexing. Cycle 8 addition failed at 2,405.118 ms. All eight readers took between 2,279 and 2,386 ms. The live phase consumed 2,386.428 ms, the write 2.696 ms and the dependency check 15.993 ms. All answers were correct, all clients stayed connected, and all three rebuilds matched. The p95 of 1,879.126 ms hides the failure.

All 30 edits overlapped at least one full build and one index job. Six, including the miss, overlapped two of each. That correlates with the v50 misses, but five edits in the same overlap class met the deadline. Reader timing alone cannot separate time waiting for the writer from CPU scheduling, SQLite waits or allocation costs. Keep this failure separate from the passing v55 standard matrix.

Reproduce with `python3 benchmarks/stress.py --node "$NODE24" --bin-dir dist` on the checked-out build. SHA-256: Bloodgraph `36f81a7644a59d842046812538c30d5bd0f995fcc3e8ca06ae6382d20f2d1001`, worker `1e266e398d1a15a2cee2639f1b697d4f635977974936dd182d502d487072a461`, release load launcher `e888db479d999529005bfeea18b9a631f720b528624c6fa7ae735001f956392d`.

## Wide re-export search on v56

An instrumented Microsoft TypeScript explicit sync took 1,055 ms, including 774 ms resolving the graph. Binding took 232 ms, of which 133 ms covered the import lookup and insert loop. One file with 213 importers exercises many repeated `export *` paths. Time in that loop is not a measurement of star search alone.

We ran ten alternating explicit-sync pairs **per variant** against the 0f6d063 worker above. Each trial changed one file. [All seven graph tables](equivalence-v56-shared.csv) matched row for row for all three variants on 1,444 inputs. The edit comparisons also checked the resulting graphs. All kept 66,977,792 median index bytes. Compare within each pair, not absolute times across trials.

| Search variant | Wall median, ms | CPU median, ms | Sampled RSS change (95% interval) |
|---|---:|---:|---:|
| [Copied names](sync-v56-owned.csv) | 988 → 904 | 978 → 893 | +3.06% (+1.49 to +6.91%) |
| [Sorted keys](sync-v56-compact.csv) | 1,068 → 968 | 1,052 → 959 | +1.90% (+0.24 to +3.65%) |
| [Sorted keys and shared declarations](sync-v56-shared.csv) | 1,049 → 954 | 1,040 → 946 | −1.57% (−5.69 to +2.20%) |

Reject the first two for higher sampled RSS. The last version saves about 9% each in elapsed time and CPU. Its RSS interval includes equality. It shares immutable declaration sets and drops completed import caches before namespace resolution. No memory saving is established. See [ADR 073](../docs/adr/073.md).

[Eight-reader paired results](live-v56-shared.csv) and [phases](phases-v56-shared.csv) compare the final worker against 0f6d063, without background compilation. Both passed 30/30. The p95 is the largest of ten observations per action, not a sustained tail estimate.

| Action | Median ms | p95 ms | Median CPU ms |
|---|---:|---:|---:|
| Add | 1,234 → 1,146 | 1,293 → 1,183 | 2,377 → 2,247 |
| Rename | 1,242 → 1,151 | 1,271 → 1,199 | 2,401 → 2,359 |
| Remove | 1,248 → 1,148 | 1,322 → 1,194 | 2,416 → 2,315 |

All three elapsed intervals exclude equality (median reductions 7.1–8.0%). Only the addition CPU interval excludes equality. This is a Bloodgraph comparison, not a CodeGraph performance pass. All three builds used the same Blood executable as 0f6d063. Worker SHA-256 values in table order:

- `6f6e98695cf4ea4fc3348c496fc5439ea967da398992824a90078dc4a5b85c10` (discarded)
- `333ff4a0f265df73ebb45cb8bea1726f42407d3e798921a661896bbe2366dc72` (discarded)
- `8eddc2e8e20380d9a1b28c8d09ba98f1ece87b7a7656eb67398dc5a9faa51e29` (selected)

With the pinned sources and two separate executable pairs:

```sh
python3 benchmarks/graph_equivalence.py --previous "$OLD_PAIR" --candidate dist
python3 benchmarks/sync_cost.py --previous "$OLD_PAIR" --candidate dist --project typescript
python3 benchmarks/fresh_cost.py --previous "$OLD_PAIR" --candidate dist --project typescript --clients 8 --phases .build/new-phases.csv
```

## Controlled load with shared declarations

**[26/30 timely](stress-v56-shared.csv), not qualified.** The selected worker completed all 30 edits correctly, retained every client and passed 3/3 rebuilds. The same compiler and indexing workload as 0f6d063 overlapped every edit. Seven edits spanned two builds and two indexes, versus six at 0f6d063. The p95 rose from 1,879 to 2,440 ms, with a 2,444 ms maximum. These trials were not paired.

Cycle 1 addition took 2,264 ms under two builds and one index. Cycle 7 removal took 2,033 ms. Cycle 8 addition and rename took 2,444 and 2,439 ms. The latter three overlapped two builds and two indexes. Live reads accounted for at least 99% of each miss. The first miss rules out requiring two simultaneous indexes for failure. None of the four writes took even 1 ms. The shared writer and reader scheduling still need direct traces under this load. Keep [#27](https://github.com/RobLe3/bloodgraph/issues/27) open. Do not use the isolated speedup to cancel the regression.

## Shared writer trace on 6b0e9c1

A disposable instrumented worker (`db99b58823611f53911f09f94e4da610a649edccd0218dcb38a6c02de7e58435`) ran the [full compiler/index overlap workload](stress-v56-probe.csv). This is diagnostic evidence, not qualification of the uninstrumented binary. All 30 edits were correct. **29/30 timely**, 3/3 rebuilds, one cycle 9 addition at 2,043.637 ms under two builds and two indexes. Five edits had this level of overlap.

[Phase timings in ms](writer-v56-probe.csv) use monotonic elapsed times, not CPU. For each of eight disposable workers, reset the timer on entry to `fresh_read`. Record the stale check, lock acquisition, return from the writer loop, verified answer and checkpoint completion. In the writer record entry to global resolution, binding, ancestry, receiver, owner, lexical, factory and publish operations, then return from resolution and start of commit. Emit only successful retry timings after the last timestamp. Align the 30 rows per worker by edit order, requiring one writer per edit. `peer_wait` and `peer_verify` are maxima across seven other readers. The elapsed deadline also includes request and dependency-check overhead outside these timers.

| Phase | Median ms | Late addition ms |
|---|---:|---:|
| Writer acquisition after detecting stale input | 0.2 | 0.2 |
| Discovery, parsing, storage and invalidation | 264 | 372 |
| Module bindings | 176 | 253 |
| Ancestry | 40 | 122 |
| Receiver resolution | 183 | 346 |
| Lexical calls and source index | 303 | 343 |
| Commit through writer-loop exit | 23 | 21 |
| Entire locked writer interval | 1,218 | 1,725 |
| Longest peer wait, overlapping writer | 1,223 | 1,724 |
| Writer verification after update | 192 | 263 |

Peer waiting tracked the writer. On the missed edit, writer acquisition and the final checkpoint each took less than 1 ms. Ancestry, receiver handling and parsing slowed together. The largest median phase was not the sole cause. Do not add peer waits to writer time or infer CPU scheduling from elapsed intervals alone. Keep both content checks.

## Rejected lexical streams

[Decision and follow-up](../docs/adr/074.md).

To remove two temporary SQLite sorts, we tried streaming candidates by reference rowid. Each retained the nearest eligible scope, refused different same-depth destinations and accepted duplicate paths to one target. All matched [seven stored tables](equivalence-v56-shared.csv) on 1,444 inputs. Ten alternating Microsoft TypeScript explicit-sync pairs per implementation, relative to 6b0e9c1:

| Variant | Wall | CPU | Sampled RSS (100 ms) | Separate 10 ms RSS trial |
|---|---:|---:|---:|---:|
| [Reread winning rows](sync-v56-reread.csv) | −4.15% | −4.39% | +5.97% | not run |
| [Own candidate strings](sync-v56-owned-stream.csv) | −5.72% | −5.94% | +7.78% | [+5.53%](sync-v56-owned-stream-fine.csv) |
| [Bind SQLite values](sync-v56-bound-stream.csv) | −4.12% | −4.44% | +8.61% | [+7.32%](sync-v56-bound-stream-fine.csv) |

The reread series overlapped the tail of background builds and is not a controlled comparison. In the other two, higher sampled memory persisted at ten times the polling frequency. The 95% RSS ratio intervals excluded equality. Reject all three for this checkpoint. The mechanism behind the higher peak remains unconfirmed. Keep the 100 ms protocol unchanged. To investigate sampling sensitivity only, append `--sample-ms 10` to both sides of the paired `sync_cost.py` run. Never pool sampling rates.

[Changing only the local join order](sync-v56-join.csv) kept the original lexical window and looked up the symbol before the file language. It produced no clear gain: median wall +0.86%, CPU +0.79% and sampled RSS −1.28%, all intervals spanning equality. No persistent size difference. The local resolver and both executables were restored to 6b0e9c1.

## Standard replay on v57

[All nine cells](edits-v57-replay.csv) met their individual deadlines, 270/270 correct, all clients alive and 9/9 rebuild comparisons equal. The maximum was 1,255.640 ms. Pair SHA-256: Blood `36f81a7644a59d842046812538c30d5bd0f995fcc3e8ca06ae6382d20f2d1001`, worker `1ed9cccc295d12c8c8571ed4aab48734002f1b3b22c6a49506e2ff7683f86144`.

Compared with [the v55 series](edits-871692b.csv), all three dense medians and maxima fell. These were separate runs, not an attribution test for the callback change. Linked reads had the following increases:

- Excalidraw with eight readers: median +19.38 ms, p95 +21.60 ms, maximum +34.67 ms (cycle 8 addition, 361.011 ms). With one reader only the median rose, by 0.26 ms.
- CodeGraph: p95 +0.77/+3.32 ms and maximum +11.24/+1.94 ms with one/eight readers. The slowest requests were renames in cycles 0 and 1. Both medians fell.
- Microsoft TS with one reader: median +1.41 ms, p95 +1.98 ms, maximum +1.10 ms (cycle 1 rename). Eight-reader measurements fell.

Repeat [the linked comparisons](https://github.com/RobLe3/bloodgraph/issues/41) in alternating order. No performance gate credit from unrelated runs or a passing standard matrix.

## Controlled load on v57

[Microsoft dense, eight readers](stress-v57.csv) on the same pair as the standard matrix: **25/30 timely**, 30/30 correct, 3/3 rebuilds, no dropped client. Median 1,647.485 ms, p95 2,283.058 ms, maximum 2,484.075 ms. The release load launcher matched the [0f6d063 run](#controlled-load-on-0f6d063).

All 30 edits overlapped compilation and indexing. Five of seven edits that spanned two builds and two indexes missed: cycle 7 removal, all three cycle 8 actions and cycle 9 rename. The remaining 23 edits spanned either one of each or two builds and one index. All met the deadline. The slowest request spent 2,468.696 ms in live reads, 0.447 ms writing and 14.932 ms checking dependencies.

The previous uninstrumented v56 trial had the same counts per overlap class but four misses instead of five. Durations and scheduling within each class were not controlled. This is a regression to investigate, not proof the parameter change caused it. [#27](https://github.com/RobLe3/bloodgraph/issues/27) remains open. Do not mix these observations with the instrumented run, standard matrix or linked tests.

## Linked edit order check on v57

[Issue #41](https://github.com/RobLe3/bloodgraph/issues/41) asks whether unpaired increases repeat. Use the exact v55 (871692b) and v57 (146675a) workers. Both Blood executables have SHA-256 `36f81a7644a59d842046812538c30d5bd0f995fcc3e8ca06ae6382d20f2d1001`. The workers are `c132e303c350f0661a202332d7a215060f0a7cb434e3477067804b1768190731` and `1ed9cccc295d12c8c8571ed4aab48734002f1b3b22c6a49506e2ff7683f86144` respectively.

Each run alternates the order within each action. Run a second series starting with the other build. Keep each series separate; the [reader](linked_recheck.py) verifies binary identity against the retained streams and normalizes both ratios to v57/v55. It cannot certify machine load or scheduling. The runner checks the new symbol or its absence, the dependent import and continued replies in each session. It does not check every relationship in the repository.

```sh
python3 benchmarks/fresh_cost.py --linked --clients 8 --project excalidraw --previous "$V55" --candidate "$V57"
python3 benchmarks/fresh_cost.py --linked --clients 8 --project excalidraw --previous "$V57" --candidate "$V55"
# Supply the two "Local evidence" directories printed above in that order.
python3 benchmarks/linked_recheck.py --previous "$V55" --candidate "$V57" --pair "$FORWARD" "$REVERSE"
```

Repeat with one client and on the CodeGraph and Microsoft TypeScript snapshots. Add one `--pair` per project and client count to report all cells together. The paired 95% bootstrap intervals describe the ratio of medians. There are ten pairs per action per direction, so the p95 is the observed maximum. Treat isolated intervals as diagnostic, not independent proof across many comparisons.

[Results](linked-v57-v55.csv): **360/360 per build**, 30/30 separately for each repository, reader count and starting build. All clients survived. The maximum for v57 was 544.976 ms on an Excalidraw addition. This tests linked edits only, not the concurrent build/index failure.

Changes below are v57 relative to v55. Each cell gives v55-first / v57-first. Positive means slower or higher CPU. A rounded 0.0% is not a guarantee of equality.

| Repository × readers | Edit | Median elapsed | Median CPU | p95 elapsed | p95 CPU |
|---|---|---:|---:|---:|---:|
| codegraph ×1 | add | -1.2% / -1.3% | -0.8% / -0.8% | -1.5% / +21.6% | -1.7% / -0.2% |
| codegraph ×1 | rename | -1.7% / +1.0% | -0.9% / +0.6% | -11.0% / -1.6% | -4.2% / -1.5% |
| codegraph ×1 | delete | -0.4% / +0.8% | +0.1% / +0.6% | -22.5% / +1.0% | -1.1% / +0.7% |
| codegraph ×8 | add | +2.2% / +0.3% | +1.0% / -0.5% | +8.2% / -17.0% | +6.6% / -4.5% |
| codegraph ×8 | rename | -1.1% / -0.1% | +0.1% / -0.2% | -9.5% / +20.7% | +1.1% / +21.1% |
| codegraph ×8 | delete | -0.6% / -1.0% | -2.1% / -2.5% | -3.4% / +11.8% | -5.6% / +5.4% |
| excalidraw ×1 | add | +1.1% / -0.6% | +8.7% / -0.7% | +5.2% / -20.2% | +5.2% / -1.8% |
| excalidraw ×1 | rename | -10.0% / -0.9% | -4.4% / -0.8% | -5.6% / -1.6% | -7.3% / -1.5% |
| excalidraw ×1 | delete | -4.2% / +0.4% | -4.2% / +0.4% | +8.0% / -13.6% | +1.2% / -2.1% |
| excalidraw ×8 | add | +5.6% / -3.1% | +8.8% / -2.3% | -3.1% / -3.3% | -8.6% / -5.9% |
| excalidraw ×8 | rename | -11.4% / +0.2% | -12.7% / +1.6% | -8.4% / +6.6% | +1.3% / +6.3% |
| excalidraw ×8 | delete | +5.5% / +5.3% | +6.4% / +9.2% | +0.0% / +7.0% | -0.9% / +8.9% |
| typescript ×1 | add | +1.5% / +0.3% | +1.1% / +0.5% | -3.0% / +9.0% | -3.4% / -0.3% |
| typescript ×1 | rename | +0.2% / +1.1% | +0.3% / +1.2% | -14.6% / +3.6% | -1.0% / +4.6% |
| typescript ×1 | delete | +1.5% / +0.3% | +0.3% / -0.3% | +10.7% / +0.6% | +0.7% / +0.6% |
| typescript ×8 | add | +2.2% / +0.9% | +4.8% / +1.4% | +14.6% / +3.9% | +4.5% / +4.5% |
| typescript ×8 | rename | -1.4% / +0.0% | +1.6% / -1.3% | +16.1% / -15.7% | +10.4% / +1.0% |
| typescript ×8 | delete | -5.7% / -1.4% | -10.0% / +2.9% | -1.4% / -5.7% | -3.5% / +5.5% |

No increase had a median interval entirely above equality. Six improvements excluded equality in the v55-first series, but none repeated in the reverse series. That is not evidence that the builds are interchangeable.

- Excalidraw eight-reader deletions merit the next trace. Both series increased median time (5.5% and 5.3%) and CPU (6.4% and 9.2%). Both addition and rename directions changed with starting order.
- Microsoft eight-reader additions increased median time, CPU and both maxima in both orders. Single-reader median time rose by up to 1.5% across all three edits. Separate file verification and component rebuild costs before assigning cause.
- On CodeGraph the single-reader rename maxima fell both times. The eight-reader rename elapsed maximum changed from a 9.5% improvement to a 20.7% regression. Retain the tails and repeat with longer sessions.

Keep #41 open. These internal comparisons do not establish superiority over either CodeGraph pin.

## Binding publication on format 58

Local #27 and #41 follow-up. At c05671c the high-fan-in TypeScript fixture has 213 importers of `src/compiler/types.ts`. Adding an unrelated exported function left the complete binding multiset unchanged. Yet the writer cleared and rewrote 16,097 rows across 240 files. The [change](../docs/adr/078.md) retains complete resolution but limits writes to changed importers.

Reproduce on disposable copies with the public M1 manifest. Run the first two commands separately on each pair. The trace adds triggers; never use its WAL size as a performance metric. The plain check pins a reader across one sync after truncating the disposable WAL. Compare the resulting graph hashes before interpreting byte differences. The [explicit-sync comparison](sync_cost.py) alternates two builds for ten pairs, checks the marker and graph after every pair, and can retain raw JSONL in a new file. Reverse the two directories and use another output path to check order effects.

```bash
python3 -B benchmarks/binding_writes.py --bin-dir "$PAIR" --trace
python3 -B benchmarks/binding_writes.py --bin-dir "$PAIR"
python3 -B benchmarks/sync_cost.py --previous "$OLD" --candidate "$NEW" \
  --project typescript --raw .build/binding-pairs.jsonl
```

The trace fell to **17 deletes and 17 inserts on one file**. The uninstrumented allocated WAL fell from 7,280,072 to 4,556,752 bytes (−37.4%). This is not a permanent storage saving: both explicit-sync series ended at 66,981,888 bytes per index. The first prototype held all value bindings in a map and raised median sampled RSS 5.0%. Rejected it in favor of one importer at a time.

| Ten alternating pairs per order | Old median | New median | Change |
|---|---:|---:|---:|
| Original first, elapsed ms | 903.45 | 896.30 | −0.8% |
| Original first, CPU ms | 890.98 | 886.20 | −0.5% |
| Candidate first, elapsed ms | 942.61 | 921.81 | −2.2% |
| Candidate first, CPU ms | 930.83 | 915.43 | −1.7% |

Neither elapsed interval excluded equality. The CPU interval excluded equality only in the first order. Sampled RSS rose 0.2% / 1.7%, both intervals spanning equality. The local evidence supports fewer writes, not a reliable speedup. Track memory during larger edits. First-order and rejected-variant runs retained aggregates only. The reversed run retained all 20 samples using the new `--raw` option. These are development builds, not measurements against CodeGraph or a repeat of the loaded-writer qualification.

## Controlled load on v58

[Thirty edits](stress-v58.csv), eight readers, same Microsoft TS dense path. **28/30 timely, 30/30 correct, 3/3 rebuilds, zero disconnected clients.** Median 1,555.280 ms, p95 2,142.809 ms, maximum 2,334.948 ms. The gate failed. Run `python3 -B benchmarks/stress.py --node "$NODE24" --oracle "$DEV_ROOT" --bin-dir "$PAIR"` with the pinned development build and a disposable copy of the pinned npm release first on PATH. The local run used a separate home, offline builds and disabled remote networking, downloads, watcher, daemon and updates. Only temporary project copies were indexed.

| Concurrent builds / indexes spanning an edit | Timely v57 | Timely v58 |
|---|---:|---:|
| 1 / 1 | 4/4 | 3/3 |
| 2 / 1 | 19/19 | 20/20 |
| 2 / 2 | 2/7 | 5/7 |

Both misses spanned two builds and two index jobs. Cycle 7 removal spent 2,129.186 ms waiting for live answers, 13.087 ms checking dependencies. Cycle 8 rename spent 2,318.159 and 16.528 ms respectively. The fastest reader on the rename needed 2,179.307 ms. Retry policy alone cannot explain this: profile time inside shared resolution and post-commit verification under the same overlap. No paired speed claim. The earlier 270/270 standard result belongs to v57.

SHA-256: Blood `36f81a7644a59d842046812538c30d5bd0f995fcc3e8ca06ae6382d20f2d1001`, worker `47c723035538e7194f050fc8f89ab3a76c6c4363252bbd5cda21a116e1c8f422`, release load launcher `e888db479d999529005bfeea18b9a631f720b528624c6fa7ae735001f956392d`.

### Keeping failed stress runs

The v58 CSV above records the fastest and slowest of eight readers per edit. It does not contain individual reader samples. Subsequent [stress runs](stress.py) also write a new ignored `.build/stress-*.jsonl` file. The runner prints its location to stderr and flushes each edit outside the timer. The log retains all client delays and the load slots present before and after the edit. Slot numbers are local to the job type and run, not operating system process IDs. Only the same job spanning both boundaries counts.

If a run stops early, keep the partial log. Without a final `audited` record with `accepted: true`, it cannot pass. The CSV and exit status still require identical binaries, every client, correct answers, rebuild checks, continuous overlap and 30/30 timely edits. The [progress monitor](../scripts/progress.py) shows each overlap group separately. Do not mix samples from different trials to fill gaps.

## Lexical invalidation on format 59

A temporary instrumented v58 worker on macOS ARM64 logged monotonic wall and writer-thread CPU time around each phase, outside the stored graph. One writer and seven peers handled each of 30 edits. [Phase medians and the missed removal](phases-v58.csv) are milliseconds, not additive percentiles. The locked interval includes resolution and commit; peer verification overlaps writer verification. The two read intervals cover the files before and after the changed path. They are not independent consistency passes.

At cycle 8 removal, 2,198.102 ms elapsed. Writer acquisition took 0.19 ms. The writer spent 1,847 ms in the update, including 595 ms in lexical resolution (344 ms CPU), then 290 ms rechecking and answering. All answers and rebuilds matched. One of five edits with double overlap missed. Wall minus CPU includes waiting and scheduling; it does not identify a scheduler defect. This was diagnosis, not a qualifying run.

[ADR 080](../docs/adr/080.md) limits lexical recomputation to affected importers. Ten alternating pairs changed the same high-fan-in Microsoft file (213 importers) against 6dbb2c4. Every pair required equal stored graphs and the new marker.

- [First attempt](sync-v59-scan.csv): 909 → 883 ms median. The paired interval included no effect. Three dirty files still produced a symbol-first scan. A query-plan regression test reproduced it.
- [Reference-first lookup](sync-v59-lexical.csv): 952 → 790 ms elapsed, 941 → 781 ms CPU, both about 17% lower. Paired elapsed ratio interval 0.819–0.833. Sampled resident memory rose 2.0% at 100 ms polling (interval 0.990–1.055); no memory win. Both databases measured 67,022,848 bytes. This is explicit sync versus Bloodgraph, not live latency or a CodeGraph comparison.

Reproduce with `python3 -B benchmarks/sync_cost.py --previous PREVIOUS/dist --candidate CANDIDATE/dist --project typescript --raw NEW.jsonl`. Blood SHA-256 as in v58. Worker hashes: previous `0a80fcd1755ed35e993ea6ccc2f68293f40774a188c63e58af3c3786cfe0136b`, first attempt `e01d8e789b42d718dc3fa22fbbfb24a4c8eb503c43aba29ffe0cdfa6997f8b70`, reference-first `e1eb3e8a2472340c9e19fe27764f002a9f1f62687c4ef93cb837e06d7b284b5f`.

## Maximum load on format 59

[Maximum-load run](stress-v59-maximum.csv), reference-first worker above. On the prepared host add `--maximum-load` to the [stress runner](stress.py) command. Start two clean offline Cargo builds (six jobs each) and two isolated CodeGraph indexing jobs before edits, not on the staggered 20/55-second schedule. Replace finished children only between edits. Require two of each kind with unchanged process identities across **every** edit. This is a separate, stricter workload, not a paired comparison with v58. The old staggered reproduction remains required.

**Failed both deadline and coverage checks.** All 30 edits were correct. All eight readers continued and all three rebuilds matched. Only 18/30 were timely: six additions, six renames and six removals. Median 1,874 ms, p95 2,592 ms, maximum 2,740 ms. One build ended during cycle 7 addition. Of the 29 properly covered edits, 17 met the deadline. The incomplete overlap cannot count as a pass. These measurements do not establish that the lexical change caused a loaded regression: there was no matched maximum-load run on the prior build.

## Sparse facts and receiver filtering

Two further ten-pair tests against the same Microsoft edit. Do not multiply the ratios: these were separate runs. Use the same explicit sync command as above. All 20 pairs required graph equality.

1. [Index only sparse reference kinds](sync-v59-sparse.csv) after 252d26a. Median wall 774 → 685 ms, CPU 769 → 680 ms. Sampled resident memory was inconclusive. The partial index avoids repeated full reference scans for fields, lexical arrows and export evidence. On [fresh database inspection](storage_cost.py) this cost 126,976 extra bytes for CodeGraph, 135,168 for Microsoft and 36,864 for Excalidraw, entirely in the new index. After dense sync, Microsoft allocated 147,456 more bytes (+0.22%). Keep this storage regression visible.
2. [Filter owner lookups](sync-v59-owner.csv) before joining method declarations on staged JS/TS refresh. Only 3,649 of 76,377 call references on the diagnostic copy had a `this.` or `super.` prefix. Other languages still use the full implicit-receiver rules. Median wall 689 → 671 ms, CPU 683 → 662 ms; unchanged storage, inconclusive sampled memory.

Worker hashes: sparse `c2b5e6cacb8c5aa5cc783467f39243c03f73b2c0b92b7e684819d2f4ad40ca61`, filtered `fb4dc7602bf89f00e94e274ab628fb76efd95495f4bc0e976396a90ac5400314`. Both matched 6dbb2c4 across all eight stored graph tables on 1,444 files, including 16 unchanged diagnostics. Workspace add, rebuild and removal checks passed. A separate clean checkout passed make test, SDK lifecycle, ranking, ownership, 492 open cycles, 984 committed/uncommitted reader observations and four local distribution checks. That checkout's worker bytes differed from the timed worker. These are development tests, not independent distribution qualification.

[Original staggered reproduction](stress-v59-staggered.csv) with the filtered worker: **28/30 timely**, 30/30 correct, 3/3 rebuilds, zero disconnected readers. Median 1,433.282 ms, p95 2,024.084 ms and maximum 2,302.404 ms. Cycle 7 removal and cycle 8 rename missed, both among the six edits spanning two builds and two indexing jobs. The other 24 edits were timely. Lower isolated CPU did not eliminate this failure. This does not supersede the separate maximum-load failure.

## Standard replay on format 60

[All nine cells](edits-v60.csv) passed on macOS ARM64. Each workload had 30/30 correct edits below two seconds and continued operation of all its clients. The three dense cells matched clean rebuilds after each first-cycle action (9/9). The standard maximum was **898.761 ms**, Microsoft TypeScript dense with eight readers. Blood binary SHA-256 `36f81a7644a59d842046812538c30d5bd0f995fcc3e8ca06ae6382d20f2d1001`, worker `c1a694a5448bf8218c76fd46d384e3117182caf999a07cf82c33b14d55c37b4b`. This was a serial development run without concurrent builds or indexers. Neither the staggered nor the maximum-load gate is cleared by these 270 edits.

## Timing isolation incident

During a format-60 follow-up to #41, a local shell wrapper reported an empty-array error but continued to the next command. A retry briefly overlapped the first Excalidraw timing attempt. Both partial series were interrupted and kept only as failed evidence. Neither is eligible for a score. The earlier standard matrix and loaded runs were separate.

The command-line entry points for `fresh_cost.py`, `sync_cost.py`, `stress.py` and `edit_matrix.py` now require a [nonblocking OS lock](timing_guard.py) in the checkout's ignored build directory. A second process must fail before starting its workload. The [process test](test_timing_guard.py) also requires a successful acquisition after the holder raises an exception. Closing the descriptor releases the reservation. Do not remove the file while in use. This only coordinates those four commands in one checkout. Other programs, other clones, child processes after an abnormal parent exit and direct Python API calls still require explicit scheduling and inspection.

## Linked eight-reader follow-up on 4bbd5b5

[Two clean starting orders](linked-v60-v55.csv) against the original v55 pair, not CodeGraph. Use the linked recheck procedure above with the format-60 pair identified in the standard replay and `--clients 8`. All 120 edits per build passed, 30/30 separately per repository and starting order. Retain the tails: ten samples per action give a coarse p95.

- Microsoft additions: elapsed medians fell 8.5% and 8.9%, CPU 10.3% and 9.7%. All four paired intervals excluded equality. Both p95 metrics also fell.
- Excalidraw removals: median elapsed fell 0.8% and 4.6%, CPU 4.9% and 8.5%. Only the candidate-first intervals excluded equality. In the previous-first series p95 elapsed and CPU rose 5.8% and 6.9%; in the reverse series they fell 7.2% and 15.0%.
- Excalidraw candidate-first renames regressed 2.2% in elapsed median and 2.5% in CPU, both inconclusive and opposite to the other order. Candidate-first additions had worse p95 (+1.7% elapsed, +6.9% CPU). Do not close #41 or attribute a stable improvement across all edits.

## Maximum load on format 60

[19b6470](stress-v60-maximum.csv), macOS ARM64, same maximum-load protocol as format 59. Each edit spanned two builds and two indexing jobs. All eight readers survived, all 30 answers were correct and 3/3 rebuilds matched. **29/30 timely**: median 1,238.801 ms, p95 1,929.091 ms, maximum 2,122.991 ms. The cycle 8 removal failed. Its write took 0.366 ms, live stage 2,107.951 ms and dependency check 14.674 ms. Reader durations ranged from 1,907.390 to 2,107.094 ms. This locates the delay in the live stage but does not separate shared writer cost from scheduling or post-commit verification. Do not infer a 29/30 success probability or a paired speedup from one series.

Blood SHA-256 `f117c62eec7e83bcab0f7509036fa55f4a7b8a60a564ee8c0820ee60eab2f3e9`, worker `2a9c248aada57fec3f9a38013062d939d6bad6e7c638fc6d02a2332083219441`. The standard matrix above used different binaries.

## Keep clean lexical calls in place

[Ten alternating pairs](sync-v60-retained.csv) on the Microsoft TypeScript edit with 213 importers compared 19b6470 with the [retained lexical writer](../docs/adr/084.md). Same Blood binary as the maximum-load format-60 test. Candidate worker SHA-256 `416e9080197461096c74ac8295b3675b169ef2b49df7667f3133202afe1796c4`. Reproduce with `python3 -B benchmarks/sync_cost.py --previous PREVIOUS/dist --candidate CANDIDATE/dist --project typescript --raw NEW.jsonl`. Each edit must expose the new marker and match the previous writer's graph.

Median elapsed fell 656.156 → 575.701 ms (−12.3%, paired ratio interval 0.858–0.887). CPU fell 650.612 → 567.037 ms (−12.8%, 0.855–0.882). Both indexes measured 67,190,784 bytes. Median sampled RSS fell by 3.6% but 100 ms polling can miss peaks. This measures explicit sync against Bloodgraph, not reader latency or superiority to CodeGraph.

[Maximum load with the retained writer](stress-v60-retained.csv) failed both gates. All answers were correct, eight readers continued and 3/3 rebuilds matched. **25/30 timely**; median 1,374.548 ms, p95 2,293.778 ms, maximum 2,354.076 ms. A build ended during the cycle 9 addition, leaving 24 timely edits among 29 with complete coverage. Preserve that missing overlap as a failure.

Compared with the preceding 29/30, this is a worse observation, not evidence that the change caused a four-edit regression. On the first addition and cycle 5 addition and rename, even the fastest reader exceeded two seconds. On the cycle 8 and 9 removals only one reader each exceeded two seconds. An optimization focused only on the last reader would miss the first three failures. Profile writer and reader CPU and scheduling together before repeating qualification. Keep the explicit-sync improvement separate; do not treat it as a loaded fix.

[Standard matrix with the same retained writer](edits-v60-retained.csv): 270/270 timely and correct, 30/30 separately, all readers connected, 9/9 rebuilds, maximum 1,048.921 ms. Reproduce with `python3 -B benchmarks/edit_matrix.py --bin-dir CANDIDATE/dist`.

Do not hide adverse movements behind the pass. Relative to the earlier format-60 matrix, dense median changed −7.2% on CodeGraph, −10.7% on Microsoft and +1.6% on Excalidraw. Microsoft maximum rose 16.7%; Excalidraw dense p95 rose 20.5%. All six linked medians rose 2.6–10.0%; the largest linked p95 rise was 22.1% (Excalidraw, eight clients). These are separate runs with different binaries, not a controlled attribution. Recheck #41 with alternating builds and separate actions before crediting or blaming the staged writer. A linked edit can bypass staging.

## Format 61 maximum-load profile

[Instrumented timing rows](stress-v61-instrumented.csv) and [phase measurements](phase-v61.csv) on macOS ARM64, **not an acceptance build**. The private timing build emitted per-process monotonic wall and thread CPU deltas in milliseconds after each request. This uses the maximum-load protocol, not the staggered protocol. The older Blood front end used for this diagnostic passed through the fresh-session protocol. Blood SHA-256 `36f81a7644a59d842046812538c30d5bd0f995fcc3e8ca06ae6382d20f2d1001`, instrumented worker `df5897196786f1fd4ff140fd6c1763831bfdcd85735eb345451e0f87ee762705`.

**22/30 timely**, 30/30 correct, eight readers survived, 3/3 rebuilds. Neither build spanned the entire cycle 9 rename, leaving 21/29 timely under complete overlap. Median 1,797.982 ms, p95 2,479.775 ms, maximum 2,762.396 ms. In six of the eight misses all eight readers exceeded two seconds. In the other two, seven and one reader exceeded it. Do not compare this instrumented run directly to uninstrumented v60 as an effect estimate.

On missed edits the median shared writer interval from lock acquisition through publication and handoff was 1,850 ms elapsed versus 914 ms of writer CPU. Median acquisition was below 1 ms. The gap includes preemption and other waits, not just SQLite. On three misses the shared writer interval alone exceeded two seconds.

| Writer phase on eight misses | Median wall ms | Median CPU ms |
|---|---:|---:|
| Receiver resolution | 390 | 196 |
| Module bindings | 274 | 151 |
| Parsing and extraction | 247 | 115 |
| Storing extracted facts | 162 | 88 |
| Factory results | 141 | 65 |
| Lexical resolution | 16 | 10 |
| Commit through handoff | 18 | 14 |
| Post-commit pre-query check | 206 | 76 |
| Post-commit post-query check | 146 | 64 |

Medians do not add. The last two checks are outside the writer interval. Peer verification records the maximum across the other seven workers for each metric independently. Never skip either check. Receiver work and module binding now take priority over another lexical or busy-timeout change.

### Rejected import filter

The isolated Microsoft snapshot contained 16,097 value bindings and 20 direct constructions, none an exported constant. A local SQLite 3.54.0 probe filtered `(target,name)` against exported constructions before shadow and uniqueness lookups. Over ten alternating pairs, this one query's median CPU fell from 26.095 to 2.064 ms. Both outputs were empty, so this is not a positive matching test.

[End-to-end explicit sync](sync-v61-import-trial.csv) compared the format-61 owner-check worker with experimental worker `d833f50a58b30486baecce11ae51a8f26936660b62903cf552abc25aa69eadcf`. All ten pairs matched graphs. The imported-constant fixture also passed. Elapsed median fell 3.8%, CPU 3.0%, but both intervals crossed equality (0.838–1.019 and 0.833–1.014). The host was variable and this says nothing about projects with many exported instances. **Not shipped.** Preserve the simpler lookup. Next isolate the per-reference receiver loop, then test both sparse and export-heavy repositories.

## Format 61 pause checkpoint

[Standard edit replay](edits-v61-replay.csv), clean macOS ARM64 development build. All nine cells passed 30/30 separately, 270/270 timely and correct, 9/9 rebuilds, all clients operational, maximum 848.016 ms. Blood SHA-256 `f117c62eec7e83bcab0f7509036fa55f4a7b8a60a564ee8c0820ee60eab2f3e9`, worker `7b46dc77f93248af646b322012d11cbd3bda4019026d6e7ea9d4652bf8fddf31`. Reproduce with `python3 -B benchmarks/edit_matrix.py --bin-dir CANDIDATE/dist`.

Compared with the unpaired retained-writer replay, the worst dense Microsoft edit fell from 1,048.921 ms to 848.016 ms. All three dense medians rose. Linked eight-client p95 rose on all three projects, including Microsoft 247.803 → 277.826 ms. No attribution or comparative speed claim. This does not clear the separate maximum-load failure.

## Empty exported instance set

Format 61, macOS ARM64. Three instrumented, unloaded Microsoft TypeScript edits separated receiver setup from the reference loop. Median wall time: 33.126 ms for imported instances, 34.909 ms enumerating 24,125 dotted calls and 31.102 ms dispatching 5,226 candidates. The 16,097 bindings could not lead to an exported constructed constant. [ADR 086](../docs/adr/086.md) skips this join, not local lookup. On a second trace the empty branch took under 0.001 ms at the median. Excalidraw still ran the full join. These traces characterize work, not speedup.

[Ten alternating pairs](sync-v61-export-guard.csv) on the 213-importer file, without instrumentation: median explicit sync fell from 616.992 to 585.752 ms (−5.1%, paired 95% bootstrap ratio 0.934–0.959); CPU from 609.714 to 575.545 ms (−5.6%, 0.931–0.958). Storage was unchanged; sampled RSS was inconclusive. Every pair matched the graph and expected marker. The four graph controls matched and four workspace inventories were byte-identical to the prior replay, including 1,540/1,540 positive sites with metadata. No maximum-load or CodeGraph speed claim.

Reproduce with `python3 -B benchmarks/sync_cost.py --previous BASE/dist --candidate GUARDED/dist --project typescript --raw PRIVATE.jsonl`. Same Blood launcher as the pause checkpoint; local workers SHA-256 `08874b0367b41d218a43a2d6fb711d66ef9a9a2af331cbac80d8c785cd6411d2` (ed33c1b rebuild) and `4105b953ed159e48b1ac3e10f095ebb7a51d3160af6b220b9e7a249dfbdb559d`. The rebuilt baseline is not the pause binary.

## Declaration-only refresh

[ADR 087](../docs/adr/087.md) retains nonlexical calls only after proving the extraction delta and its possible uses are isolated. It does not skip module binding, parsing, the source scans or lexical invalidation. In the 40-importer fixture the previous worker hit the trigger protecting unchanged receivers. The new path preserved them, including two identical direct calls per importer, and matched clean rebuilds through add, rename, delete, re-add and export loss. An injected publication failure left all prior graph rows intact; retry matched a rebuild. A separate set covered namespace calls, star conflicts, aliasing and competing factory calls.

Uninstrumented macOS ARM64 development pair, same Blood launcher as above, worker SHA-256 `45e2599c12466be0279b9cc87bc136a9e6d45efb484f40683f5d349c3d839aeb`. [Full-overlap replay](stress-v61-leaf.csv): all 30 edits correct, below two seconds and covered throughout by two builds and two indexing jobs. All eight readers survived and 3/3 rebuilds matched. Median 730.343 ms, p95 1,118.091 ms, maximum 1,162.498 ms. The raw audit and a second check of the job IDs and binary hashes agreed. The outer zsh wrapper tried to assign its read-only `status` after the harness finished; use a different variable when collecting exit codes. Do not compare this timing directly with the old instrumented profile.

[Standard matrix](edits-v61-leaf.csv): 270/270 correct and timely, 30/30 separately in all nine cells, 9/9 rebuilds, maximum 614.873 ms. The raw logs were independently rescored with `edit_score.py --percentiles` after the same exit-code collection mistake. Unpaired against the [pause replay](edits-v61-replay.csv), dense Microsoft median fell from 793.644 to 576.358 ms. Linked one-reader Excalidraw median rose 132.809 → 136.178 ms, its p95 rose 145.224 → 148.150 ms and Microsoft maximum rose 165.841 → 167.124 ms. These are signals for matched probes, not causal estimates. Do not pool linked and dense results.

[Original staggered stress](stress-v61-leaf-staggered.csv), same uninstrumented build: 30/30 correct, timely and covered under the original one-of-each policy, 3/3 rebuilds, all clients operational, median 787.460 ms, p95 860.673 ms, maximum 911.869 ms. This separate control cannot qualify the two-of-each workload.

[Ten alternating explicit-sync pairs](sync-v61-leaf.csv) against 8bc5392, same 213-importer Microsoft workload and `sync_cost.py` command as above. All markers and graphs matched. Median elapsed 531.495 → 385.624 ms (−27.4%, paired 95% ratio 0.707–0.731); CPU 525.588 → 374.547 ms (−28.7%, 0.699–0.718). **Regressions:** sampled RSS rose 41,566,208 → 42,901,504 bytes (+3.2%, ratio 1.024–1.044); median database-directory bytes rose 16,384 (+0.024%). The proof copies the edited file's facts and republishes dirty lexical rows. No new persistent table exists. Investigate the cost separately; sampling every 100 ms does not establish peak RSS. Keep the latency gain for #27, not as evidence for #35.

[Full-overlap repeat](stress-v61-leaf-repeat.csv), same pair: 30/30 correct, timely and fully covered, all readers operational, 3/3 rebuilds, median 1,008.578 ms, p95 1,585.276 ms, maximum 1,683.772 ms. Despite both passes, the second run's slowest edit left only 316 ms of margin. Reproduce in a disposable, offline environment with both oracle pins as above: run `python3 -B benchmarks/stress.py --oracle DEV --node NODE24 --bin-dir CANDIDATE/dist --maximum-load` twice, separately, and once without the last flag for the staggered control. Use the pinned release CLI copy on PATH, not a live service. The harness must retain its per-reader timings and job IDs. Longer sessions and broader edit shapes remain open.

## Linked edit check on 15466d2

[Both starting orders](linked-v61-leaf.csv), uninstrumented ed33c1b rebuild vs 15466d2, eight readers. All four 30-edit streams per build passed. For Excalidraw removals the candidate/previous median elapsed ratios were 0.987 and 1.034, CPU 1.012 and 1.084. Microsoft additions: elapsed 1.013 and 1.004, CPU 1.020 and 1.005. Every paired interval for these two actions included equality. Neither a win nor a resolved #41.

A Microsoft deletion slowdown appeared only with the earlier build first: 221.527 → 227.601 ms (ratio interval 1.015–1.055). Candidate-first: 220.859 → 221.123 ms (0.985–1.027). Both deletion p95s rose. Excalidraw rename benefited in only one order. Investigate verification and scheduling separately; these linked changes are not the single-file dense declaration case.

Run `python3 -B benchmarks/fresh_cost.py --linked --clients 8 --project typescript --previous BASE --candidate NEXT`, reverse the binaries, then repeat for `excalidraw`. Use `benchmarks/linked_recheck.py --previous BASE --candidate NEXT --pair FORWARD REVERSE` with a separate pair of evidence directories for each project.

## Format 63 edit replay

The TypeScript extractor changed after the declaration-delta tests. Rechecked a7e030c on macOS ARM64, uninstrumented launcher SHA-256 `f117c62eec7e83bcab0f7509036fa55f4a7b8a60a564ee8c0820ee60eab2f3e9`, worker `8aab0756bf13c39f7d25c50801107c3b9e9aad20aef1c085ec12c02d19a9121f`. Run the [same isolated stress command](#declaration-only-refresh) with `--maximum-load`, then separately `python3 -B benchmarks/edit_matrix.py --bin-dir CANDIDATE/dist`.

[Full overlap](stress-v63-parameters.csv): 30/30 Microsoft edits correct and below two seconds, 3/3 rebuilds. Median 729.115 ms, p95 1,081.842 ms, maximum 1,088.148 ms (rename). Rechecked both binary identities, every reader record and the intersection of live build and index job IDs across each edit's samples. All eight readers stayed connected. Every edit retained two builds and two indexing jobs. This one run does not establish a speedup over the two earlier passes or replace the separate staggered control.

[Standard matrix](edits-v63-replay.csv): 30/30 in each cell, 270/270 overall, 9/9 dense rebuilds. Maximum 597.214 ms on dense Microsoft edits. Against [15466d2](edits-v61-leaf.csv), eight of nine medians fell. Microsoft linked eight-reader median rose 223.462 → 225.529 ms. All three eight-reader linked p95s rose (CodeGraph +1.227, Microsoft +7.553, Excalidraw +1.098 ms); the slowest actions were rename, deletion and addition respectively. Dense Excalidraw p95 rose 1.115 ms while its median and maximum fell. These unpaired observations do not isolate extractor cost. Keep #41 open, particularly the recurring Microsoft deletion tail.

[Separate staggered run](stress-v63-staggered.csv), same pair without `--maximum-load`: all eight readers operational, 30/30 correct, timely and covered by at least one continuously running job of each kind, 3/3 rebuilds. Median 769.954 ms, p95 854.232 ms, maximum 915.851 ms (+3.982 ms versus the unpaired 15466d2 maximum). These are development controls, not evidence of sustained reliability.

## Linked reader path probe on format 64

On macOS ARM64, de87965, a four-second `sample` trace at a 1 ms interval on one of the eight disposable Microsoft readers showed 1,156/3,007 main-thread samples inside source reads, 640 in canonicalization, and 389 in working-directory lookup. These stacks overlap; they are neither independent costs nor percentages of CPU time. All 30 edits were correct and all clients stayed connected. Do not score the profiled latency.

**Rejected.** Using the known absolute path for canonicalization avoided repeated relative resolution but added descriptor and canonical-target metadata comparisons. That experiment retained relative opens, full hashes and both scan passes. In a separate [alternating diagnostic](linked-v64-path-probe.csv), both workers passed all 30 edits. Candidate/previous median elapsed ratios for addition, rename and deletion were 0.993, 1.006 and 0.979; CPU ratios 0.997, 1.006 and 1.010. All six intervals included equality. Rename p95 rose 235.012 → 238.164 ms. Do not infer a regression or gain from a single starting order. No second batch warranted. The alternate path is not in the product. Keep #41 open. Do not remove identity checks to rescue a timing result.

Reproduce with `python3 -B benchmarks/fresh_cost.py --linked --clients 8 --project typescript --previous BASE/dist --candidate PROBE/dist`. Launcher SHA-256 as in the [format-63 replay](#format-63-edit-replay), [baseline worker](DEPTH.md#dart-construction-sites-on-format-64), experimental worker `cc7e6093ddb5b4e119a616a4d31c2a3a356c56a58f470c7998ac9b1624460b39`. The unshipped source, profile, binaries and paired logs are local, indexed by `.build/linked64/manifest.json`.

## Format 66 maximum load

[Load rows](stress-v66-locals.csv). Both TS/JS scope changes affect extraction, so we replayed the 213-importer Microsoft workload without instrumentation on macOS ARM64. Same launcher and [maximum-load command](#format-63-edit-replay), worker SHA-256 `2c150353cecd8b7766bb2f4065de6de81bb9765e57ce79b387a0ab5d6c20a15b`. All 30 edits were correct and timely. The audit verified job identity overlap for two builds and two indexing jobs across every edit, per-reader responses, binary hashes and 3/3 rebuilds. All eight readers remained connected.

Median 768.918 ms, p95 1,044.177 ms and maximum 1,059.441 ms. Against the separate format-63 pass the median rose 39.803 ms while both tails fell. No paired speed claim. This check is neither sustained development nor the full standard or staggered matrix for the new build.

## Format 68 edit replay

The [receiver changes](RECEIVERS.md#asserted-selections-and-factory-results-on-format-68) affect extraction and resolution, so we replayed all nine cells on the uninstrumented macOS ARM64 pair. Use the [format-63 procedure](#format-63-edit-replay) with the matching binaries. The [standard matrix](edits-v68-replay.csv) passed 30/30 separately and 270/270 overall, plus 9/9 dense rebuilds. The slowest edit was a CodeGraph dense rename, 985.721 ms. Rescoring all nine raw streams reproduced the CSV byte for byte. All medians, p95s and maxima were higher than the unpaired format-63 matrix. The eight-reader linked medians rose by 66–100 ms, versus 3–6 ms with one reader.

### Linked checks in both orders

[Alternating comparisons](linked-v68-replay.csv) used the same format-63 and format-68 binary identities as those two matrices, eight readers, ten paired edits per action per order. All 120 edits per binary across Microsoft TS and Excalidraw were timely, correct and connected. The standard matrix's large eight-reader shifts did not reproduce as paired median differences. That does not clear #41:

- Microsoft additions: candidate/previous median elapsed ratios 0.985 and 1.004; CPU 0.960 and 1.010. Both p95s rose for both metrics. Elapsed p95 went from 286.937 to 301.608 ms with 63 first and 293.113 to 321.149 ms with 68 first. Deletions improved on both elapsed medians, with only the first order excluding equality.
- Excalidraw deletions: 1.031 elapsed and 1.100 CPU with 63 first, both paired intervals above equality. Reversing the start gave 0.997 and 1.017, both inconclusive. Both deletion tails rose. Excalidraw addition CPU increased 7.1% with 68 first, not confirmed in the other order. Its elapsed p95 rose in both orders, reaching 450.163 ms with 68 first.
- Rename median intervals included equality. Elapsed p95 rose only when 63 ran first. Excalidraw rename CPU p95 rose in both orders. With ten observations, nearest-rank p95 is the maximum. These short comparisons flag risks, not stable production tails.

Repeat [both starting orders](#linked-edit-check-on-15466d2) with the two versions above. The edited linked probe is a small synthetic dependency, not an asserted selection. Measure reader verification separately from changed-file extraction before attributing these differences to resolver work. The CPU metric covers the client group, not just the writer. These are internal comparisons, not evidence against either CodeGraph pin.

### Maximum load failed on format 68

[Failure retained](stress-v68-assertions.csv). On the same uninstrumented binary, with the offline copy of the pinned release CLI, 30/30 edits had two builds and two indexing jobs throughout. All eight readers stayed operational, all answers were correct and 3/3 rebuilds matched. Only **20/30** met the strict deadline. Median 1,613.218 ms, p95 2,822.049 ms, maximum 2,842.961 ms. The harness rejected this run. Rechecking binary hashes, job intersections, per-reader durations and the raw audit reproduced the failure.

Three additions, four renames and three removals missed. On nine of the ten misses even the fastest reader crossed two seconds. On the other, seven of eight crossed it. The separate dependency check cost at most 68.923 ms across the run. Neither that check nor one slow reader explains the failures. Isolate shared writer time from contention during the eight content scans. The earlier format-66 pass was not a matched comparison. Do not attribute this to assertions, scheduling or SQLite without phase evidence. The staggered run was not repeated for this failing candidate.

## Value-only leaf binding

[ADR 099](../docs/adr/099.md) · [Paired sync](sync-v70-values.csv)

On format 70, macOS ARM64, an offline instrumented run of the 213-importer
Microsoft TypeScript case materialized 16,128 annotation targets on addition,
16,127 on rename and 16,127 on removal. Binding the import stream cost
31.152, 31.324 and 32.181 ms, respectively. These are unloaded phase
measurements, not writer wait or full freshness times. The probe counts
the rows in the temporary type table at the end of the binding pass.
The retained reader and factory relationships do not use that table.

The candidate skips those lookups only when the declaration-only proof
succeeds. It still rebuilds value bindings and handles type-only exclusions.
The two uninstrumented workers matched on ten alternating explicit-sync
pairs. Median time fell 390.72 → 365.21 ms (−6.5%, paired 95% bootstrap
ratio 0.913–0.943); CPU fell 378.83 → 354.44 ms (−6.4%, 0.919–0.946).
Sampled RSS fell 42,770,432 → 42,205,184 bytes at a 100 ms sample interval.
Index bytes stayed at 67,235,840. A sampled RSS change is not a bound
on peak memory. This is a comparison to 939ba6f, not a peer speed claim.

Reproduce with `python3 -B benchmarks/sync_cost.py --previous BASE/dist --candidate CANDIDATE/dist --project typescript --raw PRIVATE.jsonl`.
Same launcher SHA-256 `363974a10ded6c6c3439eb31b295d82071070c3cca7d495893a978cd949cc9fb`.
Baseline worker `7d8c8bf864ec434562353d7385b9f10c6ec3bd6bc70c180b2f4bc33c97c51828`,
candidate `8b8fd3e4e7fd3f04ae1fe7790e4f35b22a22593566a18b03bcef3503728f09fa`.
No change to the format, client protocol or either source-consistency pass.

### Uninstrumented freshness replay

The same macOS ARM64 pair ran these workloads serially. Each row has
30/30 timely and correct answers, all eight readers still connected,
3/3 dense rebuild comparisons and 30/30 edits with the specified load
throughout. Times include the dependency check. The p99 is the maximum
at this sample size.

| Microsoft TS dense edits | Jobs required (builds × indexes) | Median ms | p95 ms | Max ms |
|---|---:|---:|---:|---:|
| [Maximum](stress-v70-values.csv) | 2 × 2 | 754.663 | 1,169.858 | 1,170.278 |
| [Maximum repeat](stress-v70-values-repeat.csv) | 2 × 2 | 926.226 | 1,369.259 | 1,395.550 |
| [Staggered](stress-v70-values-staggered.csv) | ≥1 × ≥1 | 831.798 | 908.609 | 976.869 |

Between the two maximum runs, the [standard matrix](edits-v70-replay.csv)
passed 30/30 in every cell, 270/270 overall and 9/9 rebuilds. The slowest
edit took 556.044 ms. Every median and p95 was below the separate
[format-68 sample](edits-v68-replay.csv), including linked edits that
cannot benefit from this change. Do not attribute those differences to
the optimization. The earlier [loaded failure](#maximum-load-failed-on-format-68)
remains relevant: even these two successes differ by 172 ms at the median.
Keep #41 paired tail checks and #27 sustained development open.

Use the [standard runner](edit_matrix.py) and [stress runner](stress.py)
with the candidate's `--bin-dir`, pinned development checkout via
`--oracle` for stress, and `--maximum-load` only for the two maximum runs.
Rescoring all nine standard streams reproduced the same cells. The stress
audit checked each client's timings, binary identities and continuous job
IDs separately. Local raw records: `.build/values70/`. These are development
checks, not a Linux comparison or a qualified distribution.

[Cold row comparison](equivalence-v70-values.csv) against 939ba6f matched
all eight table multisets across 1,233 application files and the 211-file
matrix. The 19 matrix diagnostics were unchanged. Fresh application
database object sizes, payloads and unused bytes matched. This does not
settle upgraded index growth or LEAF-COST. In the [workspace
replay](WORKSPACES.md#format-58-replay) both workers found 1,540/1,540
positive sites, added 4,627 calls and lost none after mapping. The call
inventories matched byte for byte before, after, on clean rebuild and
after removing the mapping. The 109 multi-target lines still require
separate precision evidence.

## Format 146 recovery and load replay

On macOS ARM64, [077120c](https://github.com/RobLe3/bloodgraph/commit/077120c50b2b013aebe2f7c12eec07a5c764e99e)
passed the local #27 checks with uninstrumented executables. The earlier
format 68 result (20/30 on time, 2,842.961 ms maximum) remains a failure.
These samples do not isolate the effect of any single change.

| Sequence | Correct and below 2 s | Rebuilds | Median ms | p95 ms | Maximum ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Maximum, first](stress-v146-first.csv) | 30/30 | 3/3 | 736.126 | 1,001.220 | 1,187.165 |
| [Standard, nine cells](edits-v146-replay.csv) | 270/270 | 9/9 | per cell | per cell | 1,043.410 |
| [Maximum, repeat](stress-v146-repeat.csv) | 30/30 | 3/3 | 1,006.960 | 1,672.541 | 1,910.579 |
| [Staggered](stress-v146-staggered.csv) | 30/30 | 3/3 | 958.329 | 1,283.624 | 1,349.375 |

Every standard cell passed 30/30. Each maximum-load edit overlapped two
compiler builds and two indexing jobs from start to finish. The separate
staggered gate requires one of each. Eight connected readers queried
Microsoft TypeScript after each mutation. No wrong answer, stale reply or
lost reader was observed. The slowest repeat rename left just 89.421 ms
before the deadline. The fastest reader also took over 1.79 s.

**Keep #41 open.** Compared with the unpaired format 141 run, eight of
nine standard medians and every p95 and maximum rose. The slowest standard
edit was a dense CodeGraph rename. [By action](drift-v141-v146.csv), the
eight-reader median rose 23.7% for linked TypeScript additions and 6.9%
for Excalidraw deletions (10 observations per action). Test both starting
orders before attributing these changes to code.

**Interrupted writers.** A separate [local recovery test](recovery-v146-writers.csv)
stopped a disposable sync, index or fresh-session writer after at least
1 MiB of uncommitted WAL. SQLite integrity, rollback, stale rejection and
an unrelated sentinel were checked. The same eight preconnected fresh MCP
clients recovered without manual sync in each case (24/24 answers, at
most 48.717 ms per group). Each group then saw 300 same-size, same-mtime
edits: 7,200/7,200 replies, 96.638 ms worst edit and three matching final
rebuilds. Removing automatic refresh in a disposable copy failed all three
recovery cases as expected. This one-file test ran separately, not under
compiler load or during an all-day pilot.

Reproduce in a disposable checkout with the pinned sources, the release
CodeGraph launcher on PATH, isolated home and prepared input manifests.
Run sequentially. Put the tested pair in dist for the recovery tests.
Use a fresh output directory and retain the path printed by each stress run.

```sh
python3 -B benchmarks/edit_matrix.py --bin-dir dist --evidence "$OUT/raw" > "$OUT/standard.csv"
python3 -B benchmarks/edit_score.py --percentiles --bin-dir dist "$OUT"/raw/*.jsonl
python3 -B benchmarks/stress.py --oracle "$BUILDS/development" --node "$NODE24" --bin-dir dist --maximum-load > "$OUT/first.csv"
python3 -B benchmarks/stress_review.py "$RAW" --mode maximum --bin-dir dist --launcher "$(command -v codegraph)"
python3 -B tests/crash_recovery.py --sustained
```

Repeat maximum load with a different output path. For staggered, omit
`--maximum-load` and review with `--mode staggered`. The reviewer checks
the binary pair, release launcher, timing records, job IDs at both edit
boundaries and final score, not just CSV pass flags. Local raw records:
`.build/load146/`. SHA-256 launcher
`70782be55fb33baba4dcc00dac2277e701d253b6f2843dede783cc73bc28e182`,
worker `5d84f032a55759d6902dc8510242171eedc0b6dbd02cb42fcd1642bb394a1a4f`.
These are development checks, not independent distribution qualification.
