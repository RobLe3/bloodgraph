# Why Veins finished first on cold indexing

The January 2 Linux review compared Bloodgraph **146 r2** (e52c61a)
with Veins **0.14.0** (e19733d). It was not a release test. The answer
on those three inputs is mostly **more CPU work in parallel**, not a
threefold reduction in total work.

## Rechecking the external measurements

[Derived observations](veins-v146-r2.csv) use the 48 sequential builds
in the supplied archive. Each of four rounds used fresh indexes for
the same 362 CodeGraph, 550 Excalidraw and 1,000 generated Python files.
Each tool occupied each position once per project. File caches could
remain warm. The timer excluded graph export and queries. The Veins
adapter used a separate cache, disabled the watcher and ran `status`.

| Median of four round totals unless noted | Bloodgraph | Veins |
| --- | ---: | ---: |
| Elapsed | 18.278 s | 5.332 s |
| Child CPU time | 28.174 s | 27.799 s |
| Median CPU seconds per elapsed second | 1.53 | 4.78 |
| Range of those ratios | 1.49–1.58 | 4.06–5.63 |
| Maximum sampled RSS | 142.59 MiB | 170.72 MiB |
| Logical index directory | 61.50 MiB | 24.59 MiB |
| Selected caller–target pairs | 14,598/14,635 | 14,600/14,635 |
| Selected strict JS/TS sites | 16,383/16,422 | 16,384/16,422 |

CPU divided by elapsed time estimates average concurrent CPU use, not
thread count. Compute it inside each round before taking the median.
Veins used about 1.3% less aggregate median CPU time but finished 3.43×
as fast. On Excalidraw it used **more** CPU (10.01 vs 8.47 s) despite
finishing sooner. On generated Python both found 1,500/1,500 with no
extra pairs, but Veins also spent less CPU (0.615 vs 1.630 s). That
difference deserves a separate investigation.

The selected relationships do not prove equal graphs, precision or
diagnostics. Veins reported three diagnostics on CodeGraph source, BG
zero. Across the separate 40-language collision panel BG completed 39
projects versus 15. Across the larger JS/TS set BG matched 45,743 sites
versus 45,563. Veins found the one selected CPython import BG missed.
Do not use the wider panel to explain speeds on the narrower timed set.
Do not compare one-shot CLI latency with warm MCP.

To recalculate, run from the repository root with the reviewer's ZIP.
The script reads only two SHA-256-pinned CSVs, not archived executables,
source trees or retired evaluation decisions.

```sh
python3 -B benchmarks/review_146.py "$ARCHIVE" | diff -u benchmarks/veins-v146-r2.csv -
```

## Source evidence

* Veins [extracts four-file batches with dynamic scheduling and parser reuse](https://github.com/SteveBenner/veins/blob/e19733daddbf03ddc4adb27139a5d89390bf4775/state/refresh.blood#L66-L103).
  It checks for cached facts, but a fresh cache cannot be assumed to have
  hits. Its [text index](https://github.com/SteveBenner/veins/blob/e19733daddbf03ddc4adb27139a5d89390bf4775/state/grams.blood#L360-L375)
  also partitions work. That does not make every linking step parallel.
* Its [graph file](https://github.com/SteveBenner/veins/blob/e19733daddbf03ddc4adb27139a5d89390bf4775/state/graph_file.blood#L1-L152)
  uses indexed sections, integer offsets and shared text. Bloodgraph
  persists [SQLite facts](../native/src/schema.sql), secondary indexes
  and searchable terms. These designs plausibly explain some storage
  difference, but the review did not isolate the cost of each structure.
* [Bloodgraph's loader](../native/src/main.rs#L215-L257) assigns every
  third file to the same worker at its three-parser cap. Each must hand
  its result to a single ordered writer before taking another file. A
  slow file can therefore block preparation of unrelated later files.

## Verified-worker comparison on macOS ARM64

**Correction to revision 7:** the first local parser probes used an
outdated generated kernel. They do not measure format 146. The Linux
review above used its own builds and is unaffected.

A separate [32-build comparison](queue-v146-paired.csv) paired the
uninstrumented 077120c worker with an experimental worker built from
the same sources after regenerating the kernel. The only scheduling
change was `sync_channel(0)` to `sync_channel(1)` in `load`. Three
parsers still delivered files to one writer in path order. Each parser
could queue one completed result while preparing the next file.

| Input | Median baseline → queued ms | Faster pairs | Median CPU change | Peak RSS change |
| --- | ---: | ---: | ---: | ---: |
| CodeGraph | 2,092 → 1,943 | 4/4 | +0.58% | −1.11% |
| Excalidraw | 871 → 787 | 4/4 | +0.58% | +1.32% |
| Microsoft TypeScript | 2,631 → 2,334 | 4/4 | −0.19% | +1.06% |
| 36 declaration-heavy files | 216 → 223 | 0/4 | +3.56% | +1.49% |

**Rejected as a default.** Better overlap helped three repositories,
but all four dense pairs were slower. Do not equate this local worker
test with the Linux comparison. It does not isolate the contribution
of Veins' scheduling, parser reuse or storage. Next, measure per-file
waits and retained bytes on a current kernel before changing allocation
or scheduling. Keep the negative case.

To reproduce, build the baseline and the one-line variant in separate
clean exports with the pinned kernel. Run `make worker` then
`python3 -B scripts/kernel.py --check` in each updated checkout.
The input stamp is not a binary or graph check. Record binary hashes.
Use the frozen 362-, 550- and 321-file source manifests. The dense
control uses 36 files named `m0.ts` through `m35.ts`, each containing
800 lines of the form `export function f{file}_{i}() {return {i};}`
with zero-based decimal indices. No source code runs.

Use one disposable path per input. Reset only the new test index before
each run. Run the workers directly under macOS `/usr/bin/time -l` in
ABBA BAAB order. Include process startup and keep the first observation.
Measure wall time with a monotonic timer and child CPU via getrusage.
Check integrity and compare reports and sorted row multisets across
both workers on every build, excluding SQLite metadata and internal
FTS tables. All matched within each input. No incomplete files.
Four pairs are diagnostic, not release evidence.

Local evidence: `.build/lanes146/check/`. Worker SHA-256:

- baseline `5d84f032a55759d6902dc8510242171eedc0b6dbd02cb42fcd1642bb394a1a4f`
- experiment `df962ee44bc3091f7d6d879405a477921517ed383cae3fe908e6790c2c52c24f`

## Rejected runs and build guard

The original [three vs seven parsers](lanes-v146.csv) and
[queue experiment](queue-v146.csv) matched *within* each series but
not against the verified executable. A cross-build comparison stopped
at different `refs` and `edges`. The old kernel produced 24,909 vs 24,922
CodeGraph calls and 8,521 vs 8,519 Excalidraw calls. Its generated source
differed in 20 files, including both JS/TS extraction modules. Discard
the apparent 26.9% and 31.4% improvements and the old storage profile.
Raw observations remain under `.build/veins146/`. The initial probe
also correctly rejected comparisons between different workspace owners.

Direct Cargo builds bypass the Makefile's regeneration step. The new
read-only preflight rejects missing or mismatched generator inputs and
missing core files before any reference checkout or download. A disposable
offline control rejected the old stamp, accepted regeneration and rejected
an edited receiver adapter without rewriting the stamp. Compare output
against an independently identified worker even when preflight passes.

## Bounded parser window

Format 148, macOS ARM64. The profile timed each parse, writer wait and
store separately. On Microsoft TypeScript the writer waited 1,461 ms
for results, including one wait of 566 ms. The median result held 28 KiB
of buffers and the largest held 6,810 KiB. On the dense input each held
about 262 KiB. This suggested queuing small results but requiring a
handoff before a lane with a large result can continue.

[48 uninstrumented builds](window-v148.csv), comparing the same format
148 implementation with and without [bounded lookahead](../docs/adr/185.md).
These are worker timings, **not comparisons with CodeGraph or Veins**.
All matched SQLite graph rows, occurrence counts and worker reports
within each series. No input reported incomplete files.

| Input | Median elapsed ms, old → new | Faster pairs | Median CPU change | Median peak RSS change |
| --- | ---: | ---: | ---: | ---: |
| CodeGraph | 2,054 → 1,707 | 7/8 | −1.25% | −0.22% |
| Excalidraw | 901 → 711 | 8/8 | −1.79% | +1.26% |
| Microsoft TypeScript | 2,629 → 2,390 | 4/4 | −0.42% | −0.07% |
| Dense declarations | 221 → 217 | 3/4 | −1.02% | −0.54% |

The first CodeGraph pair took 15.9% longer and used 27.5% more CPU
with buffering. It stays in the results. Reversing the starting order
gave four elapsed wins and no CPU losses. Excalidraw peak RSS rose in
seven of eight pairs. The repeat reduced the median increase from 1.58%
to 0.36%, not to zero. Do not infer a general CPU or memory gain.

Use the [same inputs and timing boundary](#verified-worker-comparison-on-macos-arm64).
Build the baseline by restoring only the `load` function from 83f8c4c
and removing the unused `Parsed::retained` helper. Keep both workers at
format 148. Run ABBA BAAB, then BAAB ABBA for CodeGraph and Excalidraw.
A = unbuffered, B = eight slots with the 128 KiB handoff. Workers:

- A: `0cd623c317c7b5d7c12f794e738c6b631c96a127d6e9bc524f9282c8afe1b0cb`
- B: `79f67f0e0c161461711cad3a18a77c83316a710e7752e272b652583542b91108`

Raw observations and hashes: `.build/jvm148/{probe,pair,repeat}/`.
This is a development comparison, not release reproducibility evidence.
