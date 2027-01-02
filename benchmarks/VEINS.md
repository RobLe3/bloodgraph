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

## Local scheduling experiment

On macOS ARM64, isolated instrumented copies of 077120c indexed the
362- and 550-file local public fixtures. These are **not** Linux reruns.
[First pass](lanes-v146.csv): changing only the cap from three to seven
cut median elapsed time by 15.5% and 21.6%. The writer spent most of the
saved time waiting for the next ordered result in the baseline.

[Second pass](queue-v146.csv): four observations per setting per input,
balanced positions with both starting orders. A queue of one allows one
additional completed file per parser. Each cell below shows median worker
elapsed / CPU in ms, followed by peak process RSS in MiB.

| Parsers / queue slots per parser | CodeGraph | Excalidraw |
| --- | ---: | ---: |
| 3 / 0 (baseline) | 2,054 / 2,697 · 135.1 | 899 / 1,329 · 59.5 |
| 3 / 1 | 1,866 / 2,686 · 133.3 | 788 / 1,327 · 59.2 |
| 7 / 0 | 1,674 / 2,683 · 134.9 | 701 / 1,364 · 60.1 |
| 7 / 1 | 1,502 / 2,723 · 136.7 | 617 / 1,372 · 60.5 |

The fastest variant cut median elapsed time by 26.9% and 31.4% but
increased CPU and peak RSS. The three-parser queue is the smaller
candidate to qualify first. **Neither change ships here.** Test large
files, rollback, maximum-load contention and the uninstrumented binary
before choosing a default. In the baseline SQLite samples, references
and their path index alone used 14.25 MiB and 9.12 MiB respectively.
Measure repeated paths and IDs before changing how references are stored.

Method: use the same release worker build for all cells of each experiment.
In a disposable copy vary the cap in `load` and the capacity passed to
`sync_channel`; preserve path order. Time the worker's `index` command,
not the launcher. Sum time inside ordered receives. Measure loader,
secondary indexes and resolution separately. Other time includes startup
and commit. Retain the first slow launch. Read peak RSS via macOS
`/usr/bin/time -l` in the second pass. Compare sorted row multisets of
all ordinary tables except FTS internals and SQLite metadata after each
fresh build. An initial run changed workspace paths and correctly detected
different owners. Reuse the same disposable root, clearing only its test
index. All 48 measured builds matched their within-series controls, with
zero incomplete files. Local traces, instrumentation and hashes are under
`.build/veins146/`. No phase timing or RSS figure is a release gate pass.
