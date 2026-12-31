# Cold indexing with explicit vendor scope

[Protocol](README.md#cold-costs-with-matched-vendor-discovery) · [Measured revision ecaf037](https://github.com/RobLe3/bloodgraph/tree/ecaf037) · [Pinned inputs](LOOKUPS.md)

Fresh projects, not empty OS caches. macOS arm64, 16 logical CPUs, 128 GiB RAM. Both CodeGraph builds and Bloodgraph indexed the same paths with the same opt-in, including the six Commander files in the CodeGraph snapshot. Ten runs of each engine per row. All 40 question declarations were present each time. Ratios divide Bloodgraph's median by the better peer median **for that metric**. Brackets give paired bootstrap 95% intervals. See [both peers](cold-ecaf037.csv) for unrounded results.

| Snapshot | Metric | Bloodgraph | Better CodeGraph | Ratio [95%] | Target |
|---|---|---:|---:|---:|---:|
| CodeGraph, 362 files | elapsed | 3.031 s | 5.135 s | .590 [.586, .598] | .50 |
| | CPU | 3.008 s | 18.531 s | .162 [.160, .163] | .50 |
| | sampled RSS | 97.2 MB | 1,752.6 MB | .055 [.053, .057] | .70 |
| | index | 37.1 MB | 72.3 MB | .513 [.513, .513] | .70 |
| Excalidraw, 550 files | elapsed | 1.458 s | 3.229 s | .451 [.444, .476] | .50 |
| | CPU | 1.448 s | 9.401 s | .154 [.152, .162] | .50 |
| | sampled RSS | 32.3 MB | 871.7 MB | .037 [.036, .038] | .70 |
| | index | 23.6 MB | 43.4 MB | .544 [.544, .544] | .70 |

**Not a replacement pass.** CodeGraph elapsed time misses the target. For CodeGraph, Bloodgraph stored 23,836 call rows versus 25,681 per peer. For Excalidraw, 8,128 versus 14,240. The candidate includes marked callbacks. These are row counts, not counts of correct, missing or unique endpoints. Inspect endpoint differences against source before crediting savings. The Microsoft TypeScript snapshot and other workloads remain outstanding for this protocol.

## Call coverage after indexing

Run `python3 benchmarks/call_scope.py --node "$NODE24"` on the same inputs. This is a separate, untimed diagnostic. The [v25](calls-v25.csv) and [v27](calls-v27.csv) comparisons use closed disposable indexes. The peer columns below apply to each reference individually. Their counts agree, which does not establish agreement on individual calls.

| Snapshot | v27 distinct pairs | Peer pairs | Shared | v25 import hits | v27 import hits | Peer import hits |
|---|---:|---:|---:|---:|---:|---:|
| CodeGraph | 18,257 | 19,624 | 18,029 | 4,589/4,589 | 4,589/4,589 | 4,589/4,589 |
| TypeScript | 42,393 | 50,380 | 42,011 | 14,730/16,177 | 16,153/16,177 | 16,172/16,177 |
| Excalidraw | 5,894 | 10,233 | 5,587 | 126/126 | 126/126 | 126/126 |

**Two different questions.** The first columns count directed pairs of declaration IDs, regardless of repeated calls or line. For shared IDs the scorer checks file, name, kind and start position, not the qualified name. A different caller owner changes the pair. Neither graph defines truth.

The [positive control](import_sites.cjs) uses TypeScript 5.9.3 without ambient packages. Count a resolved call through a relative named import when its aliased value declaration is the concrete function body. Match caller file and line plus destination file, name and declaration line. Collapse repeats at the same key. This checks presence, not caller ownership, precision or dispatch through receivers. It excludes package imports, overload signatures, namespace imports and many JSX calls. In particular, 126 imports cannot stand in for all of Excalidraw.

A nested object property could previously compete with a real export behind a star barrel. The binder now checks module scope separately from the visibility flag. TypeScript still misses 24 positive sites, including collisions between declarations inside and outside namespaces. The two CodeGraph builds each miss five. No release credit for the unresolved differences.

## Replay after bounded parsing and module binding

[2bf32cf](https://github.com/RobLe3/bloodgraph/tree/2bf32cf) · [All measured cells](cold-2bf32cf.csv). Same protocol and hardware. Ten trials per build per project, all paths and 40 declarations present every time. Each interval compares with the lower peer median for that metric.

| Snapshot | Metric | Bloodgraph | Better CodeGraph | Ratio [95%] | Target |
|---|---|---:|---:|---:|---:|
| CodeGraph | elapsed | 1.754 s | 5.217 s | .336 [.332, .348] | .50 |
| | CPU | 2.402 s | 18.693 s | .129 [.126, .132] | .50 |
| | sampled RSS | 140.6 MB | 1,764.2 MB | .080 [.078, .081] | .70 |
| | index | 37.1 MB | 72.3 MB | .513 [.513, .513] | .70 |
| Excalidraw | elapsed | 0.733 s | 3.186 s | .230 [.228, .234] | .50 |
| | CPU | 1.164 s | 9.173 s | .127 [.126, .128] | .50 |
| | sampled RSS | 58.4 MB | 861.8 MB | .068 [.067, .069] | .70 |
| | index | 23.6 MB | 43.4 MB | .544 [.544, .544] | .70 |

Both snapshots now meet the numeric cost thresholds for these medians. **Trade-off:** Bloodgraph's own sampled RSS rose from 97.2 to 140.6 MB and from 32.3 to 58.4 MB between runs. Parsing can now overlap the writer and new indexes have a larger SQLite cache. This is not an isolated attribution of cost to either change. The call-pair gaps above remain, so neither result qualifies as a replacement win. No Microsoft TypeScript timing is claimed in this replay.

## Namespace and object scope in v28

[Import sites](calls-v28.csv) · [Namespace sites before](namespaces-v27.csv) · [After](namespaces-v28.csv)

TypeScript now distinguishes an exported function from a public member of a namespace in the same file. An object key does not shadow a real lexical binding inside an arrow or method. A receiver mentioned only in a parameter type or return annotation is not a shadowing parameter.

| Compiler-confirmed positive sites | v27 | v28 | Each CodeGraph pin |
|---|---:|---:|---:|
| Named imports, TypeScript | 16,153/16,177 | 16,177/16,177 | 16,172/16,177 |
| Named imports, CodeGraph | 4,589/4,589 | 4,589/4,589 | 4,589/4,589 |
| Named imports, Excalidraw | 126/126 | 126/126 | 126/126 |
| Declared namespaces, TypeScript | 0/1,617 | 1,617/1,617 | 0/1,617 |

Run the import command above and repeat with `--project typescript --control namespaces`. The latter requires an identifier receiver resolving to a TypeScript namespace and a concrete function declared directly inside that namespace. It excludes import-star objects alone, missing implementations and most overloads. The original named-import keys reproduced byte for byte.

These are development checks. Callers need not have the same owner for a positive hit. The namespace sample is concentrated: 695 sites call one assertion function. Both peers retain those 695 unresolved calls with failed status; a zero counts missing links to the expected targets, not missing syntax or inability to handle TypeScript. Do not extrapolate to general accuracy. Negative fixtures cover hidden names, parameter shadowing, unrelated scopes, a local object and a conflicting export. Merged namespaces, indirect receivers and complete precision remain unqualified. The TypeScript snapshot still has 8,122 distinct call pairs only in each reference and 1,762 only in Bloodgraph.

## Owned TypeScript call sites, index v30

Run `python3 benchmarks/call_scope.py --node "$NODE24" --control owned`. This [compiler check](owned_sites.cjs) tests **both ends** of a call. It does not use either graph to select questions. See [counts by engine](owned-v30.csv) for 0645cc2, npm 1.6.7 and 84428f98. The audit used separately built candidate indexes and the two retained, closed reference indexes on the same manifest and explicit vendor policy. No timings here.

| Caller snapshot (.ts only) | Sites | Bloodgraph exact | Each peer exact | Extra pairs: Bloodgraph / each peer |
|---|---:|---:|---:|---:|
| CodeGraph | 6,581 | 6,581 | 6,581 | 0 / 0 |
| Microsoft TypeScript | 26,402 | 26,173 | 25,410 | 0 / 73 |
| Excalidraw | 376 | 376 | 376 | 0 / 0 |

Use TypeScript 5.9.3 without ambient packages. Require a single call starting on a source line, a named function declaration as the closest enclosing function, and an identifier or property whose value declaration agrees with the resolved signature and has a named function body. Exclude recursion, competing syntactic calls, nonunique declaration anchors and multiline callee expressions. Score the caller file and line plus both declaration names, files and start lines. Deduplicate identical tuples. A wrong endpoint costs a miss and an extra. No edge is a miss. An extra beside a correct answer fails exactness.

On Microsoft TypeScript, Bloodgraph returned no edge on 229 lines. Each peer returned no edge on 919 lines and a different pair on 73. The first large cluster of candidate misses involves a variable typed as a possibly undefined namespace. These results do not score unselected lines, most receiver calls, nested callbacks or all framework code. They overlap the earlier positives. Zero extras on selected lines is not graph-wide precision.

## Microsoft TypeScript cold replay at c21ef63

[Measured revision](https://github.com/RobLe3/bloodgraph/tree/c21ef6305e520aad3ceb0603a661297f20db49a2) · [Both reference comparisons](cold-c21ef63-typescript.csv). Ten fresh indexes per build, 321 files per index, 30/30 file manifests matched, all 40 target declarations present each time. Bloodgraph reported zero incomplete files. There is no comparable peer diagnostic in this run.

| Metric | Bloodgraph | Better CodeGraph | Ratio [paired 95%] | Target |
|---|---:|---:|---:|---:|
| elapsed | 2.295 s | 88.796 s | .0258 [.0247, .0263] | .50 |
| CPU | 2.959 s | 231.746 s | .0128 [.0125, .0132] | .50 |
| sampled process-tree RSS | 152.0 MB | 1,875.5 MB | .0811 [.0800, .0822] | .70 |
| index | 65.7 MB | 99.8 MB | .6582 [.6580, .6583] | .70 |

The benchmark ran in a separate checkout on the same macOS host. Other development, builds and tests continued on that host. Intervals describe variation across these trials, not the effect of contention or a machine change. Fresh indexes do not mean empty filesystem caches.

**Cost thresholds met, graph equivalence not established.** Bloodgraph stored 55,730 call rows versus 63,782 per reference. See the [v28 endpoint audit](calls-v28.csv): 8,122 distinct pairs appeared only in each reference and 1,762 only in Bloodgraph. Row counts do not tell us which calls are correct. Do not combine this timing with the later v30 quality results to qualify a single binary. The release candidate needs its own matched replay.

## Optional namespace handles in v31

[Results](owned-v31.csv) · [Regression tests](../tests/test_contracts.py)

A binding such as `let actions: typeof Enabled | undefined` can expose the public operations of a namespace. A type alone is insufficient. The adapter now checks for an assignment of the named namespace, rejects recognized competing writes and shadows and follows runtime imports across barrels. It does not execute the program or infer that a particular call runs. Scope checks are conservative and do not model arbitrary mutation or control flow.

On Microsoft TypeScript, 60 selected sites became exact and none regressed: 26,233/26,402, with 169 missing and no extra pairs on the selected lines. The graph gained 101 distinct call records by file, line and both declaration anchors. The other 41 were outside this control. Neither other snapshot changed. The 60 gains cluster on one optional tracing handle and should not be treated as 60 independent language patterns.

## Namespace chains and lexical ownership in v32

[Owned sites](owned-v32.csv) · [Named imports and endpoint counts](calls-v32.csv) · [Declared namespaces](namespaces-v32.csv)

An import of a module object can be published again under a new name. The binder now follows explicit runtime exports through multiple namespace layers, including TypeScript's `export import` aliases. Intermediate namespaces have to be exported. A bare call prefers the nearest eligible enclosing declaration over an outer definition or import. Equally near competitors stay unresolved. A simple destructuring parameter no longer hides a namespace used only in another parameter's type.

The first change recovered 148 of v31's 169 remaining selected lines on Microsoft TypeScript. The alias, shadow and lexical rules recovered the other 21. On the [owned-site definition](#owned-typescript-call-sites-index-v30), v32 reached 26,402/26,402 exact, versus 25,410 for each peer. All three builds matched 6,581/6,581 on CodeGraph and 376/376 on Excalidraw. This is a development set used for diagnosis, not a held-out result.

No selected pair regressed. The Microsoft graph also gained 290 call records outside this check, and CodeGraph gained seven. They are not verified by the owned-site score. Microsoft TypeScript still has 7,916 distinct directed declaration pairs unique to each peer comparison and 2,030 unique to Bloodgraph. Neither aggregate implies which calls are real. No replacement claim.

## Cost of namespace resolution

Two **Bloodgraph-only** comparisons, each with ten fresh index pairs on the same 321-file Microsoft TypeScript snapshot. Alternate which version runs first. The intervals use 2,000 paired bootstrap resamples of the ratio of medians. These are separate runs on a shared machine, not a single three-way trial.

| Change | Elapsed ms | Elapsed ratio (95% interval) | CPU ms | CPU ratio (95% interval) |
|---|---:|---:|---:|---:|
| [e672d55 → 8b537d3](cost-v31-v32.csv) | 2,648 → 2,723 | 1.028 (1.015–1.050) | 3,434 → 3,502 | 1.020 (1.006–1.045) |
| [8b537d3 → batched v32](cost-v32-batch.csv) | 2,729 → 2,278 | 0.835 (0.826–0.853) | 3,524 → 2,992 | 0.849 (0.840–0.869) |

The first change added 461 call rows and cost 2.8% in elapsed time. The second scans references once per importing file and skips the extra syntax tree when no local namespace can match. It cut elapsed time by 16.5% and CPU by 15.1% with 56,292 call rows on both sides. Sampled RSS and file size changed by less than 1% in that comparison; both intervals include equality.

A separate check compared sorted rows, including duplicates, in files, symbols, edges, refs, bindings, static_members and next_roots before and after batching. All seven tables matched on all three snapshots (1,233 files, 62,656 symbols, 156,503 edges). That does not resolve the differences with CodeGraph.

To repeat, build the previous pair separately, prepare the [pinned sources](LOOKUPS.md) and run:

```sh
python3 benchmarks/candidate_cost.py --previous /path/to/previous/dist --project typescript
```

The runner rejects changing binaries, inconsistent call counts within a build, incomplete observations and missing manifest or declaration controls. Do not combine these numbers with a different revision's CodeGraph timings.

## Calls involving methods and function-valued bindings

[Fresh v32 results](members-v32.csv) · [Compiler control](owned_sites.cjs)

The earlier named-function score does not describe methods. This second sample uses the same line and endpoint rules, but at least one endpoint must be a class method with a body, a directly variable-bound arrow or a directly variable-bound function expression. The other can also be a named function declaration. Bind the initializer by the variable's name and line. Require the resolved signature and the referenced value declaration to agree. Do not count interface-only signatures, recursion or multiple calls on one line. The key is a static declaration, not a prediction of runtime dispatch.

```sh
"$NODE24" tests/compiler_sites.cjs "$PWD/.build/oracle/node_modules/typescript/lib/typescript.js"
python3 benchmarks/call_scope.py --node "$NODE24" --control members
```

On the frozen 1,233 files, fresh indexes for 5ca70c9 and both CodeGraph pins reproduced the scores from the retained graphs in every cell. Rerunning the older function-only selector produced identical keys on each snapshot. The two samples are disjoint. The new one is a development diagnostic, not a holdout or proof of coverage beyond its selection.

| Caller snapshot | Sites | Bloodgraph v32 exact | CodeGraph, each | Half-error target |
|---|---:|---:|---:|---:|
| CodeGraph vendor JS | 188 | 127 | 185 | 187 |
| CodeGraph TS | 5,040 | 4,618 | 4,963 | 5,002 |
| Microsoft TypeScript | 3,066 | 2,298 | 2,784 | 2,925 |
| Excalidraw TS | 3,116 | 2,980 | 3,093 | 3,105 |
| Excalidraw TSX | 1,121 | 1,058 | 1,061 | 1,091 |

Bloodgraph trails on every row. The largest absolute deficit is Microsoft TypeScript. Both peers return 39 extra pairs there; Bloodgraph has none but returns no answer on 768 lines. The Excalidraw TSX scores include 60 extra pairs per engine. Start-line differences can cost a match even when the name is right. Inspect the records before concluding that a call was invented.

## Qualified receivers and default exports in v33

[Per-engine results](members-v33.csv) · [Regression tests](../tests/test_contracts.py)

A parameter or field can refer to an exported class through a qualified type such as `jobs.Worker`. The resolver now follows explicit module exports for those types. It keeps type-only imports out of runtime lookup. A separate `export default Machine` can expose an already exported class without losing the named export. Leading comments, rest parameters and simple unrelated defaults no longer block a known receiver.

| Caller snapshot | v32 exact | v33 exact | CodeGraph, each | Additional exact answers needed for the target |
|---|---:|---:|---:|---:|
| CodeGraph vendor JS | 127 | 127 | 185 | 60 |
| CodeGraph TS | 4,618 | 4,697 | 4,963 | 305 |
| Microsoft TypeScript | 2,298 | 2,560 | 2,784 | 365 |
| Excalidraw TS | 2,980 | 3,014 | 3,093 | 91 |
| Excalidraw TSX | 1,058 | 1,060 | 1,061 | 31 |

The candidate recovered 377 selected lines without losing a selected endpoint or adding a selected extra. Another 461 new call records are outside this sample. The earlier function-only scores were unchanged. Results compare rebuilt candidate graphs with the retained peer indexes verified in the v32 replay. This control measures exact answers on the five fixed sets, not whole-project precision. All five remain short of the target.

A separate bounded caller query exposed a ranking problem. Extra callback edges could push direct calls past a page limit. Both caller and callee lists now rank direct neighbors first, preserve file order within each group and count a mixed neighbor once. Callbacks remain visible when the page permits or through the next page. This is not a change to the answer key.

## Index v42: CodeGraph and Excalidraw

[Revision a4413e4](https://github.com/RobLe3/bloodgraph/tree/a4413e4) · [Both reference comparisons](cold-a4413e4.csv) · [All 60 measured trials](cold-a4413e4-trials.csv) · [Ranges and percentiles](cold-a4413e4-tail.csv)

Ten fresh indexes per engine and project, rotating and reversing the three builds on the same macOS ARM64 host. Each engine covered all paths and all 40 selected declarations on every trial. This is a whole-repository workload, including opted-in vendor paths, not an isolated vendor timing. Neither warm lookups nor edit latency are included. Both references are unchanged. Release 1.6.7 had the lower median of the two CodeGraph builds for each metric.

| Input | Measure | Bloodgraph median | Better peer | Ratio [paired 95%] |
|---|---|---:|---:|---:|
| CodeGraph | Wall | 1,814 ms | 4,857 ms | 0.374 [0.371, 0.375] |
| | CPU | 2,427 ms | 17,654 ms | 0.137 [0.137, 0.138] |
| | Sampled RSS | 138.3 MB | 1,749.9 MB | 0.079 [0.076, 0.080] |
| | Index | 37.4 MB | 72.3 MB | 0.517 [0.517, 0.517] |
| Excalidraw | Wall | 767 ms | 2,998 ms | 0.256 [0.254, 0.258] |
| | CPU | 1,173 ms | 8,770 ms | 0.134 [0.133, 0.134] |
| | Sampled RSS | 58.8 MB | 861.9 MB | 0.068 [0.068, 0.069] |
| | Index | 23.7 MB | 43.4 MB | 0.547 [0.547, 0.547] |

Median elapsed time was 2.68× and 3.91× faster respectively. The observed p95 and p99 were both the maximum at this sample size: 1,823 vs 4,945 ms on CodeGraph and 773 vs 3,022 ms on Excalidraw. These are not production tail estimates. Sampled process-tree RSS can miss peaks.

**Not a replacement pass.** CodeGraph had 24,489 call rows vs 25,681 per reference. Excalidraw had 8,261 vs 14,240. Some rows may be inferred or duplicate relationships, but those differences remain unqualified. The [method controls](RECEIVERS.md#object-parameters-and-typed-defaults-v42) also show accuracy gaps. Do not credit smaller indexes as equivalent storage until these differences are explained. Do not reuse the earlier Microsoft TypeScript timing as a v42 result.

Run `python3 benchmarks/cold_tail.py LOG...` with completed cold-scope logs for the ranges and `--trials` for the individual observations. The reporter first applies the original coverage and order checks, then refuses mixed hosts, revisions or binary sets and duplicate projects.

## Fresh database lookup indexes

[Graph comparison](equivalence-v46-bulk.csv) · [Storage by database object](storage-v46-bulk.csv) · [Bulk tests](../tests/test_bulk.py)

The first experiment postponed all secondary indexes until after extraction. The basic bulk tests and 60 contracts passed, but indexing the language matrix failed. Two standalone dispatch tests reproduced the error: Java overload and Go selector extraction use the qualified-name index during the syntax walk. That design is rejected.

Keep primary keys, qualified names and reference paths available during extraction. Build the remaining lookup indexes before global resolution, only when initializing an empty database. Rebuilds and updates retain the complete set of indexes. The [row comparator](graph_equivalence.py) checked all seven tables with multiplicity on 1,444 input paths against f63981d. All matched, including the 17 diagnostics in the language matrix. The [storage check](storage_cost.py) measured these changes in separate fresh runs:

| Project | Previous bytes | Trial bytes | Reduction |
|---|---:|---:|---:|
| CodeGraph | 37,486,592 | 37,216,256 | 264 KiB (0.72%) |
| Microsoft TypeScript | 66,572,288 | 66,007,040 | 552 KiB (0.85%) |
| Excalidraw | 23,719,936 | 23,453,696 | 260 KiB (1.12%) |

All three fresh files were smaller than v45 as well. This does not reclaim space in existing indexes. No database compaction or user installation change.

[Ten alternating pairs per project](cost-v46-bulk.csv) against f63981d. Negative percentages mean lower cost. Each interval below is for the ratio of medians. These are two Bloodgraph builds, **not** a new comparison with CodeGraph.

| Project | Elapsed | CPU | Sampled RSS |
|---|---:|---:|---:|
| CodeGraph | −2.30% [0.966, 0.987] | −4.39% [0.941, 0.971] | −1.34% [0.980, 0.999] |
| Microsoft TypeScript | −1.29% [0.977, 1.001] | −2.16% [0.965, 0.989] | −1.06% [0.982, 1.011] |
| Excalidraw | −2.95% [0.959, 0.988] | −5.68% [0.934, 0.963] | +0.43% [0.995, 1.012] |

[Reversed starting build, another ten pairs on CodeGraph](cost-v46-bulk-reverse.csv): now f63981d is the numerator. The CPU difference still favors batch construction. Neither elapsed nor RSS excludes equality in the repeat. The Excalidraw RSS increase, the small increase in minimum elapsed (772.3 to 773.1 ms) and Microsoft elapsed remain inconclusive. The paired CPU result and smaller files do not establish warm-query, update or replacement performance. See [ADR 057](../docs/adr/057.md).

## Scoped receiver replay at 96ce6f2

[Both comparisons](cold-96ce6f2.csv) · [Trial order and raw costs](cold-96ce6f2-trials.csv) · [Ranges and percentiles](cold-96ce6f2-tail.csv)

Ten fresh indexes per build per project, with reversed and rotated order on macOS ARM64. All paths and 40 selected declarations were present on every run. Results include vendor paths where present. These are whole-project observations, not standalone vendor costs. The better peer is selected separately for each metric.

| Project | Wall median, Bloodgraph vs faster pin | CPU ratio | Sampled RSS ratio | Index ratio | Calls, Bloodgraph vs each pin |
|---|---:|---:|---:|---:|---:|
| CodeGraph | 1,758 vs 5,000 ms | 0.129 | 0.079 | 0.515 | 24,837 vs 25,681 |
| Excalidraw | 759 vs 3,055 ms | 0.128 | 0.071 | 0.542 | 8,380 vs 14,240 |
| Microsoft TS | 2,266 vs 90,757 ms | 0.0125 | 0.082 | 0.662 | 58,117 vs 63,782 |

The Microsoft run overlapped other builds, tests and indexing on the same host. It used the frozen 96ce6f2 binary pair, not the next worker being built. Elapsed times ranged from 2.178 to 3.362 s for Bloodgraph and 86.9 to 123.3 s across the two references. Compared with the separate c21ef63 series, Bloodgraph's sampled median RSS rose from 152.0 to 154.2 MB and its index from 65.7 to 66.1 MB. It stored 2,387 more calls. Repeat under controlled load before attributing the differences.

The CodeGraph and Excalidraw elapsed medians improved relative to the separate v42 runs. CodeGraph sampled RSS rose from 138.3 to 139.2 MB and Excalidraw from 58.8 to 61.5 MB. Excalidraw's maximum elapsed time rose from 773 to 791 ms. These are not alternating v42/v47 trials and cannot isolate a cause. On ten trials p95 and p99 both equal the maximum.

**No performance gate credit.** Index sizes and elapsed times are not equivalent-output wins while the call sets differ. This checkpoint does not establish warm latency, response size or daily reliability. Do not transfer these timings to later builds.

## Two-repository cold replay at 1938c37

[Comparisons](cold-1938c37.csv) · [Trial order and costs](cold-1938c37-trials.csv) · [Ranges and percentiles](cold-1938c37-tail.csv)

On macOS ARM64, ten new indexes per build per repository, with the same manifests and inclusion policy as 96ce6f2. The harness rotated and reversed execution order. No simultaneous build, test suite or other indexing job was scheduled by this run. This was not an isolated host. No Microsoft TS rerun in this series. Whole-repository results include vendor paths, not a separately timed vendor workload.

| Project | Wall median, Bloodgraph vs faster pin | CPU ratio | Sampled RSS ratio | Index ratio | Calls, Bloodgraph vs each pin |
|---|---:|---:|---:|---:|---:|
| Excalidraw | 778 vs 3,028 ms | 0.130 | 0.068 | 0.546 | 8,457 vs 14,240 |
| CodeGraph | 1,794 vs 4,975 ms | 0.133 | 0.077 | 0.522 | 24,909 vs 25,681 |

Each ratio uses the stronger pin for that metric. Every run matched the file inventory and the selected definitions. Calls remained different, by 5,783 on Excalidraw and 772 on CodeGraph. These differences are counts, not a classification of missing calls. Do not count these timings as a performance gate pass. With ten trials p95 and p99 are both the observed maximum.

### Did cold cost change since 96ce6f2?

Yes. [Ten alternating pairs per project](cold-1938c37-recheck.csv) matched both CLI and worker hashes against the original cold logs before and after the replay. Each build had to reproduce its own call counts. Both series ran separately from the three-engine comparison. The following ratios compare the newer median to the older one. The intervals use the [paired bootstrap](score.py); ten pairs are only a diagnostic.

| Project | Wall change (95% interval) | CPU change (95% interval) | Sampled RSS change | Index change | Additional calls |
|---|---:|---:|---:|---:|---:|
| Excalidraw | +2.64% (+1.11 to +3.67%) | +2.04% (+0.98 to +2.43%) | +0.63% | +0.85% | 77 |
| CodeGraph | +4.12% (+2.97 to +5.60%) | +3.70% (+2.64 to +4.71%) | +0.82% | +1.19% | 72 |

The RSS intervals include no change. Both time increases and both larger indexes need attention. Additional stored relationships are not enough to assign a cause to the time increases. Profile extraction, resolution and publication separately. Do not remove proven edges to recover time.

To reproduce the paired comparison, retain each complete [cold log](README.md) and its original binaries. Pass two logs for the **same project**. A new compilation is not necessarily the recorded binary.

```sh
python3 benchmarks/cold_recheck.py --before "$OLD_PAIR" "$OLD_LOG" --after "$NEW_PAIR" "$NEW_LOG"
```
