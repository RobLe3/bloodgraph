# Format 114 review and portable Quickcheck

The [external benchmark ZIP](Bloodgraph-Benchmark.zip) includes the reviewed
Quickcheck archive unchanged. Follow the [quick run](portable/README.md#check-correctness-first)
to reproduce both layouts and compare a candidate with an earlier report.

The owner supplied the Linux review, its evidence ZIP and the portable
Quickcheck ZIP. All 228 manifest entries matched. Both standalone files
were byte-identical to their archived counterparts. These checks test
consistency, not authorship. Local audit: `.build/review114/`.

## Matched macOS ARM64 replay

The same unmodified ZIP ran serially against isolated development pairs
with one job, no network and disposable Git projects. Each column below
is the result **in each layout**. The second layout removes the decoy
name collision. It is not a second set of independent projects.

| Format | Complete projects | Exact calls | Full symbol sets | Python assignments | Guard |
|---|---:|---:|---:|---:|---|
| 114 | 16/40 | 61/120 | 29/40 | 7/12 | pass |
| 118 | 20/40 | 71/120 | 31/40 | 7/12 | pass |
| 119 | 21/40 | 74/120 | 32/40 | 7/12 | pass |
| 120 | 21/40 | 74/120 | 32/40 | 12/12 | pass |
| 121 | 23/40 | 78/120 | 32/40 | 12/12 | pass |
| 122 | 25/40 | 82/120 | 32/40 | 12/12 | pass |
| 123 | 25/40 | 82/120 | 32/40 | 12/12 | pass |
| 124 | 26/40 | 85/120 | 33/40 | 12/12 | pass |
| 125 | 27/40 | 88/120 | 34/40 | 12/12 | pass |
| 126 | 28/40 | 91/120 | 35/40 | 12/12 | pass |
| 127 | 28/40 | 91/120 | 35/40 | 12/12 | pass |
| 128 | 29/40 | 94/120 | 36/40 | 12/12 | pass |
| 129 | 30/40 | 97/120 | 37/40 | 12/12 | pass |
| 130 | 31/40 | 100/120 | 38/40 | 12/12 | pass |
| 131 | 32/40 | 103/120 | 39/40 | 12/12 | pass |
| 132 | 33/40 | 106/120 | 40/40 | 12/12 | pass |
| 133 | 34/40 | 108/120 | 40/40 | 12/12 | pass |
| 134 | 35/40 | 110/120 | 40/40 | 12/12 | pass |
| 135 | 37/40 | 114/120 | 40/40 | 12/12 | pass |
| 136 | 38/40 | 116/120 | 40/40 | 12/12 | pass |
| 137 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 138 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 139 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 140 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 141 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 142 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 143 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 144 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 145 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 146 | 39/40 | 118/120 | 40/40 | 12/12 | pass |
| 147 | 39/40 | 118/120 | 40/40 | 12/12 | pass |

Format 147 retained both layouts with zero wrong targets and 22/22
syncs. See `.build/ctor147/guard/compared.json`. The [C++ constructor
checks](DEPTH.md#cpp-constructor-bodies) do not count toward this score.

Format 146 preserved both 145 layouts and all 22 sync checks. The
[static field check](DEPTH.md#java-static-field-receivers) is separate.
Local report: `.build/java146/guard/146.json`.

Format 145 matched all 80 per-layout rows from 144 and 22/22 syncs.
The [12 new Java calls](DEPTH.md#java-local-and-nested-types) are not
part of Quickcheck. Local report: `.build/local145/guard/145.json`.

Format 144 matches all 80 [per-layout rows](breadth-v137.csv) and
passed 22/22 sync checks. The [README matrix](../docs/assets/support.svg)
uses those rows and the [support table](../docs/SUPPORT.md).
Run `python3 scripts/readme_matrix.py --check` from the repository root.
Local report: `.build/generic144/guard/144.json`.

Format 143 preserved both layouts and 22/22 sync checks. The
[Java sibling calls](DEPTH.md#java-record-calls) are a separate
control. Report: `.build/records143/guard/143.json`.

Format 142 retains the same answers as 141 in both layouts and all 22
sync checks. The [seven C++ and Objective-C++ sites](DEPTH.md#cpp-qualified-calls)
are separate controls. Report: `.build/qualified142/guard/142.json`.

Format 141 matches both [layouts](breadth-v137.csv). Its separate
[depth audit](DEPTH.md#why-agreement-fell) changed in three languages.
Report: `.build/variables141/guard/141.json`.

Format 140 matches 139 on both [layouts](breadth-v137.csv). The
[C++ alias gains](DEPTH.md#cpp-linkage-aliases) are separate.
Report: `.build/aliases140/guard/140.json`.

Format 139 preserves both [source-only layouts](breadth-v137.csv).
[Tuple positions](DEPTH.md#swift-tuple-invocations) are a separate
extraction check. Report: `.build/tuple139/guard/139.json`.

Format 138 preserves every [source-only row](breadth-v137.csv).
Both external Swift calls remain missing. The [package variant](DEPTH.md#swift-static-receivers)
gives the indexers additional module evidence and does not change this
score. Report: `.build/swift138/guard/138.json`.

Format 137 recovers [both R calls](DEPTH.md#r-source-environments)
without losing a prior positive or adding a wrong target. Only
[Swift](breadth-v137.csv) lacks both external calls. Neither layout
is complete. Report: `.build/r137/guard3/137.json`.

Format 136 recovers [two Solidity calls](DEPTH.md#solidity-named-imports)
without a loss or wrong target in either layout. [Swift and R](breadth-v136.csv)
each lack both external calls. Two earlier workers passed this guard
but failed additional malformed-source or shadowing controls.
Report: `.build/solidity136/guard3/136.json`.

Format 135 restores [four .NET calls](DEPTH.md#c-and-vb-module-calls)
per layout without a loss or wrong target. [Swift, Solidity and R](breadth-v135.csv)
still lack two calls each. A rejected worker also passed this guard
despite four wrong targets outside the panel and a Razor regression.
The guard does not replace negative controls or depth comparisons.
Report: `.build/dotnet135/guard2/135.json`.

Format 134 restores [two Pascal calls](DEPTH.md#pascal-empty-argument-lists)
in both layouts. No prior positive was lost and no wrong target appeared.
[Five projects](breadth-v134.csv) still lack two calls each. The guard
passes, not strict completion. Report: `.build/pascal134/quick/134.json`.

Format 133 adds [two Erlang calls](DEPTH.md#erlang-module-calls)
in both layouts with no losses or wrong targets. [Six projects](breadth-v133.csv)
still lack both external calls. The guard passes; strict completion does not.
Report: `.build/erlang133/quick/133.json`.

Format 132 added [F#](DEPTH.md#fsharp-module-calls). All 320 expected
definitions are present in each layout, without a prior answer lost.
[Seven projects](breadth-v132.csv) still lack two external calls each.
The panel has no wrong targets, but a successful index is not evidence
that the missing calls do not exist. Report: `.build/fsharp132/quick/132.json`.

Format 131 added [Haskell](DEPTH.md#haskell-module-calls). Both layouts
met the two breadth floors without losing previous correct answers.
The [remaining 17 calls](breadth-v131.csv) comprise all three F# sites
and two external calls in each of seven other languages. No wrong targets
were observed. This is a development panel, not general language parity
or an independently rerun comparison with CBM.
Report: `.build/haskell131/quick/131.json`.

Format 130 added [Julia](DEPTH.md#julia-module-calls) in both layouts:
eight symbols, three calls and the noncall. No prior answer regressed.
The project count exceeds the floor by two. Symbol coverage remains
one project short. Report: `.build/julia130/quick/130.json`.

Format 129 added [Elixir](DEPTH.md#elixir-module-calls): eight more
symbols and three more calls in each layout, without a wrong target or
lost answer. All 22 sync comparisons still matched clean builds.
Report: `.build/elixir129/quick/129.json`.

Format 128 added [Fortran](DEPTH.md#fortran-module-calls) in both layouts.
Eight more symbols and three more calls moved each layout to the
29-project floor. No previously correct case regressed. Neither layout
has reached 39 full symbol sets. Report: `.build/fortran128/quick/128.json`.

Format 127 preserved all measured 126 results. The
[CFScript correction](FRAMEWORKS.md#cfscript-query-boundaries) is a
separate test, not a breadth gain. Report: `.build/cf127/quick/127.json`.

Format 126 added [Zig](DEPTH.md#zig-module-calls). Each layout gained
eight symbols and three calls without losing any prior answer. Both
scope orders, four assignment states and 22 edit comparisons passed.
Local report: `.build/zig126/quick/126.json`.

Format 125 added [Clojure](DEPTH.md#clojure-namespace-calls). Each
layout gained eight symbols and three calls without losing any prior
answer. Both scope orders, four assignment states and 22 edit comparisons
passed. Local report: `.build/clj125/quick/125.json`.

Format 124 added [Perl](DEPTH.md#perl-package-calls) without losing
previous positives. Each layout gained eight symbols and three calls
with no wrong target. Both scope orders, four assignment states and
22 edit comparisons passed. Local report: `.build/perl124/quick/124.json`.

Format 123 preserved every measured 122 identity. The change to
[declared JVM receivers](DEPTH.md#declared-jvm-receivers) improves
separate compiler controls, not this panel. Evidence:
`.build/instances123/quick/123.json`.

Format 122 gained two [Kotlin and Scala](DEPTH.md#kotlin-and-scala-objects)
projects and four calls per layout. No prior answers were lost. Both
scope orders, all four assignment states and 22 edit comparisons passed.
This does not cover all instance calls. Local report:
`.build/jvm122/quick/122.json`.

Format 121 added [Lua and Luau](DEPTH.md#lua-and-luau-tables).
Each layout gained four calls without losing a previous answer.
The two scope orders, four assignment states and 22 edit comparisons
still passed. Strict coverage remains open. See
`.build/lua121/quick-final/121.json`.

Format 120 recovered the two rebindings, two saved values and global
alias in each of four states, with no extras or lost answers. All four
noncalls, both 12-case scope orders and 22 edit comparisons passed.
[Separate pin comparison](PYTHON.md#python-rebindings). Strict breadth
still fails. Local report: `.build/pyrebind120/quick-final/120.json`.

Formats 114, 118 and 119 passed the original 12 Python scope checks in each file
creation order, 4/4 inert expressions, and 22/22 cross-language edit
comparisons. No unexpected assignment targets. The full assignment
states matched the reviewer’s 114 observations, including provider swap,
clean build and restore. The same five misses remained. All 80 matrix
rows matched the separate breadth replay on both 118 and 119. The guard
is not strict success. The kit filters names and collapses duplicate
destinations. Keep full call-multiset controls and graph comparisons.

The supplied 113/114 pair tables agree on all 42,654 rows, including
1,023/1,024 imported and 2,504/2,506 local CPython hits. This is an
archive check, not a local rerun of the full corpus. Do not combine it
with the 683-file local subset. The review used a different development
reference for its depth comparison. Our two reference pins did not change.

## Repeat before keeping a candidate

Use the reviewed ZIP only (SHA-256
`d86b3b6bb388955ebd22ba91348cbd2f89317a3cc9c9796b81c936238fa41f79`).
It runs Python code, including generated fixture modules, and makes
temporary Git commits. Never substitute arbitrary project inputs.
Use a scratch directory, an isolated home, no network, Git and a
matching launcher/worker pair. Choose a new JSON filename. Use the
duplicate layout for triage and both layouts before retaining a build.

```sh
python3 -I -B "$QUICKCHECK" --bg "$V132/bloodgraph" --format 132 \
  --jobs 1 --guard --both --out "$OUT/132.json"
python3 -B benchmarks/quickcheck.py "$OUT/131.json" "$OUT/132.json"
```

Generate the earlier file with its own pair and format number. The
additional comparison checks case identity, project Git trees, lost
definitions, previous positives and negative controls. Use the immediately
preceding verified report as well as 114. Add `--strict` to the ZIP
command to require full coverage. Do not treat kit wall time as engine
performance.

On this Mac, Python 3.12.8 with SQLite 3.54.0 failed at read-only
`PRAGMA user_version` on a fresh index without sidecars. A one-file
control reproduced `SQLITE_CANTOPEN` outside the kit. The already
installed Python 3.12.16 with SQLite 3.55.0 read it correctly and ran
all three reports. These builds differ in more than SQLite version.
Do not switch the reader to writable or count a failed run as a score.
Local evidence: `.build/bash119/{reader,quick,quick-brew}/`.
