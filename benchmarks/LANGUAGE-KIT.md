# Language kit: short diagnostic runs

**31 December 2026 · M5 development evidence, not release qualification.** Use this kit to find which task is slow or wrong and select a regression test. Do not schedule the exhaustive sweep. The [paired protocol](README.md), [language audit](DEPTH.md), [live edits](EDITS.md) and [release gates](../GOAL.md) still apply. Keep CodeGraph installed.

## What was held constant

| Build | Revision | Format |
|---|---|---:|
| Bloodgraph | `2180164d9352635bc2a97395af531c4921c0a762` | 57 |
| CodeGraph release | `1dd70eb2f9987e2110f8962557f467f6107a94ae` | 17 |
| CodeGraph development | `84428f9836c126e8fff812c0e4bb592d0bc3f13f` | 17 |

Both peers report 1.6.7. Separate clean builds, not the installed launcher, supplied the CLI, SDK and native kernels. The upstream head observed during preparation (`af3fd8ef`) is not a substitute. The host was an Apple M3 Max, 128 GiB, macOS 27.3, APFS, Node 24.20.0, Python 3.12.8 and psutil 7.2.2. No live project was indexed.

The local archive is the sibling directory `bloodgraph-language-baseline-2180164/`. Kit 1.0 ZIP SHA-256: `e10eeb3be5428fcf5e75c97d6c7df45d5b9314ae1a4659ace036ac168f12becc`. Start with its README and the original AGENT-PROMPT. The kit is not a production dependency.

Three static reviews covered fixtures, measurement and reader isolation. All 37 listed checksums and 48 stock tests passed. The 114 input inventory rows reproduced byte for byte, including 366 edit states. All 20 SQL decisions matched; SQLite was 3.54.0 locally versus 3.55.0 in the supplied results. This does not validate every large fixture.

The stock trace failed opening a closed WAL database. The local measurement copy uses immutable reads **only on closed test indexes without pending WAL or journal data**. It preserves rebuild audits independently of digest equality, warm responses, per-channel graph checks and daemon evidence. The first logging revision failed three tests and was rejected before timing. Revision `1.0-local2` passed the 48 unchanged tests plus a WAL visibility/read-only test. No production edits or scoring changes.

## What one unrelated file changes

Each project contains 999 connected TypeScript files and one unconnected file. Only file zero changes. In a separate instrumented worker, every fresh index used ordinary resolution. For add, rename and delete:

- TS, TSX, JS or JSX at position 1,000: **12/12 staged**.
- Rust, Python, Go, PHP, Ruby or Blood: **18/18 ordinary**.

All **40/40** states were exact and matched the uninstrumented graph digest. The global check in [resolve.rs](../native/src/resolve.rs) examines *all* file languages and the origin of existing call edges. Staging still derives edges but skips rewriting unchanged callers. A route change alone does not establish a slowdown. Do not remove the guard without verifying which edges a resolver reads.

## Pilot boundaries

The 40-file pilot passed **29/29 eligible engine cells**. Standalone Liquid added **3/3** file-reference checks, not symbol searches. Four peer slots involving Blood were ineligible. Battery and AC timings remain separate. A control that changed power mid-run was excluded and rerun. These are setup checks, not speed ratios.

All three engines found **20/20** TS→JS calls with zero invented links and zero misses. None invented a cross-language call in the independent TS+JS control. This checks only one direction; the edits do not change the JS target. The pilot also exercised Rust, Python, Blood and independent TS+Rust. The battery TS SDK median was 6.56 ms versus 0.35 and 0.29 ms (four searches per engine). Follow up on AC before attributing the difference to language.

## AC scan: where to spend the next engineering session

The first scan lost development results during temporary Node cache cleanup. Peer attachment logging was off. We kept that run for diagnosis, not comparison. Revision `1.0-local3` enabled the peers' attachment log and waited for the observed daemon to exit before cleanup. All 49 tests passed again. We reran every engine on the control. Two probes per shared load recorded matching PID, process start time, socket and clients. All eight proxy logs per load reported the same attachment, with no fallback observed. All four shared loads passed these checks.

| Check | Result | Coverage |
|---|---:|---:|
| Pilot plus Liquid, eligible cells | 32/32 clean | 100% |
| Branch trace, graph agreement and exactness | 40/40 | 100% |
| Selected scans, completed | 7/7 | 100% |
| Selected scans, clean | 5/7 | 71.4% |
| Scan matrix sampled | 7/159 eligible | 4.4% |
| Full protocol | 0/477 eligible | 0% |

These are separate denominators. The remaining 152 scan cells and 477 full cells are unmeasured, not failures. Six scan and 18 full Blood peer slots are N/A. No extraction-only or 32-client test was run. No bootstrap intervals or release credit apply.

The clean comparison below is **999 TS files plus one unconnected Rust file**. Both peers and Bloodgraph indexed the intended routes and got all 1,999 calls with no extras. Each engine ran two fresh indexes in reversed order, six explicit edits and 16 searches per channel and load. Median times are milliseconds; CPU and sampled process-tree RSS cover fresh indexing. A sample can miss peaks. Disk figures include sidecars.

| Task | Bloodgraph | Release | Development |
|---|---:|---:|---:|
| Fresh index | 117.39 | 964.18 | 983.76 |
| CPU | 210.36 | 2,206.06 | 2,259.97 |
| Sampled RSS, decimal MB | 21.55 | 508.23 | 514.11 |
| Index, decimal MB | 3.55 | 6.44 | 6.44 |
| Explicit sync | 78.15 | 348.19 | 356.02 |
| CLI search, 1 / 8 | 7.82 / 10.97 | 104.89 / 119.33 | 114.13 / 128.63 |
| Compatibility MCP, 1 / 8 | 0.129 / 0.236 | 0.687 / 2.376 | 0.626 / 2.354 |
| SDK search, 1 / 8 | **6.267 / 8.838** | **0.188 / 0.456** | **0.193 / 0.424** |

The selected scan passed 63/63 graph audits and 21/21 rebuild digest comparisons. The TS-only and TS+Blood controls both lost one Bloodgraph SDK client during setup: 14/16 scheduled searches each, not 16/16. Their explicit sync medians were 79.45 and 82.07 ms. Rust measured 78.15 ms. **Different route, no established latency penalty here.** These small separate samples do not warrant a global refresh rewrite. Explicit sync excludes the next answer and does not settle [the live stress failure](EDITS.md#controlled-load-on-v57).

## Local blockers and regression tests

1. **SDK opens fail under contention.** In an independent synchronized reproduction on the TS ring, 12/12 single opens and 82/96 concurrent opens succeeded. All 14 failed opens reported SQLite 261, “database is locked”, at the initial format read in [the adapter](../sdk/node/index.js). All 82 available searches were correct. A one-file reduction reproduced 12 failures in 96 concurrent opens across five rounds, versus none in 12 single opens. The scan bridge hides the underlying exception, so a connection to those two setup failures is plausible, not proven. Investigate bounded handling of transient open contention. Do not mask an invalid format or permit stale, replaced or writable indexes.
2. **SDK ranking pays for a new CLI process per search.** The source confirms this boundary. Measure process startup, rank computation and row hydration separately. Compare a reusable native ranking path against the same ordered IDs, generation checks, error behavior and payload. Preserve the synchronous SDK contract. This is a strong lead, not a measured breakdown.
3. **Live writer stalls remain a higher priority than speculative ring optimization.** Reproduce [#27](https://github.com/RobLe3/bloodgraph/issues/27) with eight readers and overlapping builds and indexes. Use the [existing phase trace](EDITS.md#shared-writer-trace-on-6b0e9c1) to split resolution, publication and verification. Require 30/30 under two seconds in each workload, no stale answers and rebuild equality. Investigate [#41](https://github.com/RobLe3/bloodgraph/issues/41) separately. Only expand to a larger mixed-language control if profiling implicates the guard.

### Reproduce without a campaign

Use the absolute Node 24 path in NODE24 and a fresh private output directory in OUT. From this repository pass a prepared, disposable Bloodgraph checkout as BG_ROOT. This diagnostic creates one temporary TypeScript file, never executes it, and deletes only its own temporary tree. Exit 2 means at least one operation failed or was skipped. Preserve the JSONL. Failure counts are scheduling-dependent.

```bash
"$NODE24" benchmarks/sdk-open.cjs "$BG_ROOT" > "$OUT/new-minimal.jsonl"
```

For the selected scans, from the private archive root in Bash:

```bash
source ./env3.sh
bash "$K/run-short3.sh" ac-recheck scan 1000 'ts~ts,ts~rs,ts~blood'
python3 -B "$K/dashboard3.py" ac-recheck ac-recheck-report
```

Use a new label for each repeat. See the archive README for preflight, smoke and trace commands. In `evidence/`, use `battery-report/` and `ac-report/` for smoke only, `ac-report2/` for scans, `trace-b-1000.jsonl` for routes, and `sdk-open.jsonl` and `minimal.jsonl` for contention. The reports include per-cell denominators, p50/p95/p99, label mappings, raw checks and hashes. Response lengths are not equivalent-content savings. Do not extrapolate generated inputs to application or vendor projects.

### Targeted SDK follow-up

The [15466d2 read-only diagnostic](SDK.md#warm-sdk-diagnostic-on-15466d2) reuses the TS ring and TS/Rust substitution without rerunning the whole kit. It measures 512 warm calls per engine and cell. Keep it separate from the stock scan, the live freshness matrix and the cold-index campaign.
