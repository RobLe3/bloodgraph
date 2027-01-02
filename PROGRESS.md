# Progress

**Release:** [v1.0.0](GOAL.md) has verified M1–M4. M5 is in progress. [Issue #26](https://github.com/RobLe3/bloodgraph/issues/26) tracks all six milestones and publication verification. Run `python3 scripts/progress.py --watch` to refresh every 15 minutes. The terminal monitor separates verified milestones from issue counts, recorded development scores and live-edit workload results. The percentages do not estimate remaining effort.

## Source preview 0.1.0-alpha.2 — format 148, revision 2

The CLI, MCP handshake, Blood package, worker manifest and lock, and
Node SDK now agree. No resolver, storage or parser change since
`f69899b`. The timing and memory results below still describe that
experiment, not a second run. The new [preview check](docs/SUPPORT.md#format-148)
rejects version drift. The stable 1.0.0 check still fails as expected.

On macOS ARM64 with cached build inputs, `make preview` passed 5/5
checks. The SDK lookup, traversal, context, cycle and reopen checks passed,
as did all six live CLI/MCP/SDK cases with a provider removed and restored.
The CLI dependency checks passed, including all five version spellings.
These are disposable source-build tests, not distribution qualification.
Approval of the exact reconciliation and a fresh default-branch clone
are separate steps. No client migration is part of the preview.

## Faster cold indexing and a short preview build — format 148

[48 matched builds](benchmarks/VEINS.md#bounded-parser-window) retained
the same rows and reports. Median elapsed time fell 16.9% on CodeGraph,
21.1% on Excalidraw and 9.1% on Microsoft TypeScript. Excalidraw median
peak RSS rose 1.26%. Small CPU changes are not a general efficiency win.
[Mixed JVM](benchmarks/DEPTH.md#jvm-interop-control) improved from 0/4
to 4/4 in both layouts with zero extras. All 223 contract, six bulk,
four freshness, nine contention and two interrupted-write checks passed.
Offline `make preview` passed four disposable CLI checks with cached
compiler and grammar inputs. The worker hash differed from the timed
build in a different path; this is not a reproducibility result. Both
LF and CRLF 147 → 148 upgrades matched clean rebuilds, refused downgrade
and retained the graph after rejected operations. All 21 native tests
passed. The initial focused JVM test copy omitted the existing fixtures;
the complete copy passed all seven tests.

The [next milestone](GOAL.md#next-milestone-a-fast-cloneable-preview)
is an interim version that people can clone and build from `main`.
`make preview` provides a short build and smoke path. Do not repeat deep
language campaigns. The format 147 inventory and earlier stress matrix
remain historical evidence; neither was rerun for this change.
No public release, default-branch code promotion or migration.

## Mixed-language review — format 147, revision 2

No binary change. The [review](benchmarks/DEPTH.md#mixed-language-site-review)
accounts for 36 more relationships per pin, leaving 659/649 unresolved
and six unsupported per pin. Both references added four incorrect
unbound calls in a new JS/TS control. Bloodgraph found 4/4 valid calls
and none of the four unbound names. All three syncs matched rebuilds.

The separate JVM positive control failed: 0/4 versus 4/4 on both pins.
Keep the strict failure visible and address [JVM-INTEROP](docs/BLOCKERS.md#jvm-interop)
next. The portable ZIP now emits mixed sites and JS/TS controls.
It does not include JVM dependencies.

## C++ constructor bodies and version checks — format 147

The [Clang comparison](benchmarks/DEPTH.md#cpp-constructor-bodies)
improved from 0/19 to 19/19 on review cases and 0/11 to 11/11 on separate
fixtures. Both initial name-collision errors are covered by regression
tests. Two upgrades and six edits matched rebuilds. Strict depth review
still has 695/685 unresolved relationships (release/development).

Quickcheck retained 39/40 complete projects per layout, 40/40 symbol
coverage and 22/22 syncs. Direct and dispatch controls retained 35/35
and 18/18. Eight graph tables matched format 146 across 1,233 frozen
files, including duplicate rows. This checks preservation, not a new
compiler score. SDK opens passed 492/492 and live responses 984/984.
No maximum-load or speed claim for 147. Local evidence: `.build/ctor147/`.

The [stable version check](GOAL.md#promote-the-verified-stable-version-to-main)
correctly rejects the current mixed development versions. No product
version, tag or release change.

## Corrected indexing comparison — format 146, revision 8

[Correction](benchmarks/VEINS.md#rejected-runs-and-build-guard): discard
the revision 7 local scheduling gains. The copied kernel was stale.
The reviewer’s Linux measurements and #27 worker are separate.
After regeneration, a one-slot queue saved 7–11% median elapsed time on
three repositories but lost all four dense comparisons. All 32 builds
matched their reference graphs. No scheduling change shipped.
[Build preflight](scripts/kernel.py) now checks the input stamp offline.
[Stable promotion](GOAL.md#promote-the-verified-stable-version-to-main)
is an explicit release step. Development checkpoints are not stable builds.

## Load, recovery and indexing evidence — format 146, revision 7

Tested 077120c without changing the shipped engine, SDK or index format.
[Recorded edit matrix](benchmarks/edits-v146-replay.csv): 270/270 timely and correct, 9/9 rebuilds, 1,043.410 ms maximum.
[Maximum load](benchmarks/stress-v146-first.csv) and
[Maximum load](benchmarks/stress-v146-repeat.csv): each 30/30 under full
overlap. [Controlled load](benchmarks/stress-v146-staggered.csv): 30/30.
All three had 3/3 rebuilds. The [recovery check](benchmarks/EDITS.md#format-146-recovery-and-load-replay)
kept eight readers through each writer interruption and 900 subsequent
edits across three cases. #27 meets its local test criteria. Posting to #26
and #27 needs permission. Keep #41 open: the unpaired tails rose.

[Diagnostic recovery](benchmarks/DEPTH.md#format-146-diagnostic-recovery)
now covers all 26 warning paths. Three Bloodgraph warnings remain after
targeted edits. The Pascal probe exposed a missing procedure. #32 stays open.
The [Linux review and local parser experiments](benchmarks/VEINS.md)
separate elapsed time, CPU and graph coverage. No runtime tuning shipped.

## Task context and issue review — format 146, revision 6

[Separate renderers](benchmarks/CONTEXT.md) reduced isolated JSON CPU.
No general CLI speedup. Native Blood tests 6/6, CLI context, viewer export,
SDK smoke, self-index and README checks passed. Both Quickcheck layouts
retained 40/40 symbol sets, 39/40 complete and 118/120 exact, no wrong
calls. All 22 syncs matched rebuilds. [Open issue review](docs/BLOCKERS.md#closure-review)
found no complete closure among 15 open issues. Rechecked #39 and
reproduced #40. No remote issue changes. Next: isolate context startup
cost and complete #27 sustained-reader and recovery evidence.

## SDK traversal — format 146, revision 5

After host load subsided, [dense traversal](benchmarks/SDK.md#format-146-dense-neighbors)
improved by at least 3× at the median in both orders, with exact
step equality. No speed credit against different peer contracts.
Direct and chain latency remain open. The compiler-backed call tests,
reader lifecycle, ownership, path, neighbor, ranking, Python, PHP and
SDK controls passed in both modes. Each passed 492 opens and 984 live
responses. No change to native extraction, ranking or index format.
Next isolate task-context formatting costs and direct SDK latency.

## macOS SDK identity — format 146, revision 4

[An optional workspace check](benchmarks/SDK.md#format-146-macos-identity)
reduced ID p50 in both orders. Still 12/12 ID comparisons red against
the pins. Search met 20/20 diagnostic targets on the final helper and
19/20 on an earlier build. Host load spiked. These are not controlled
release measurements. Stop timed runs until the host is quiet.

The external kit verified 492 opens and 984 live reads separately in
each mode. Two local builds of the helper matched after fixing the
signing identifier. No new installation or core dependency.
Raw evidence: `.build/identity146/`. Keep the portable reader as the
default. Next examine the independent costs of visibility checks and
dense traversal without bypassing workspace or snapshot validation.

## SDK rotating searches — format 146, revision 3

[Two alternating 20-result pages](benchmarks/SDK.md#format-146-shared-page-budget)
took 17–18 µs per request vs 44 µs in paired batches. Two pages of 64
still do not fit. Retained JS heap fell by about 158 KB across 32
readers vs revision 2. All 492 opens and 984 live reads passed.

Direct diagnostics against both pins: 15/20 green and five yellow
search metrics, but all 12 ID metrics red. Profiled identity checks
separately. Next reduce direct read overhead without relaxing ownership
or stale-read guards. No index change. Evidence: `.build/rotation146/`.

## SDK ranked pages — format 146, revision 2

The breadth threshold is met: 40/40 complete symbol sets and 39/40
complete projects in each layout. Two Swift calls still lack module
evidence. Depth review and independent qualification remain open.

[Repeated 64-result queries](benchmarks/SDK.md#format-146-ranked-pages)
fell from 100–101 to 19–20 µs p50 versus b143027. Rotating rankings
did not improve consistently. The warm page added about 24 KiB of JS
heap per reader. No new claim against CodeGraph. Ranking, lifecycle,
ownership, paths, 492 opens and 984 live reads passed. Same worker
and index format. Next separate small-query verification costs from
hydration and compare equivalent operations with both pins.

## Java static field receivers — format 146

[Constants.java](benchmarks/DEPTH.md#java-static-field-receivers)
improved from 0/3 to 3/3 with no extra calls. All 27 earlier Java
invocations retained their destinations and multiplicity. Both reference
builds added a spurious call from an abstract method. Four 145 → 146
upgrades matched clean rebuilds. The depth comparison recovered
Point.ORIGIN.norm and identified two reference defects per pin.
Strict review remains open: 696/686 unresolved and six unsupported per
pin. Next investigate Java lambdas and anonymous classes.

Worker `5d84f032a557` passed 21 Rust, 35 typed, 51 routing and 222
contract tests, both 1,500-call Python controls, 492 SDK opens and
984 reads. Both Quickcheck layouts retained 118/120 exact calls and
22/22 syncs passed. Offline `make test` passed (230 benchmark tests,
suite worker `f6097a1525ca`). Raw hashes: `.build/java146/evidence.json`.
No speed, memory or freshness claim changed.

## Homepage asset pinning — format 145, revision 2

No product change. A [stale chart](docs/BLOCKERS.md#readme-stale-chart--public-page-loaded-the-previous-svg)
persisted on a branch-based image URL in WebKit. The homepage renderer
now pins motion and still images to the checkout SHA. The offline explorer
and benchmark kit are unchanged.

## Local and nested Java types — format 145

[Three bytecode fixtures](benchmarks/DEPTH.md#java-local-and-nested-types)
improved from 0/12 to 12/12. Each pin selected six correct and six
incorrect destinations. Two rejected candidates misbound a qualified
construction and a switch-local record. The final candidate retained
15/15 earlier Java calls. Four upgrades matched rebuilds. Strict review
is open at 699/689 unresolved relationships and six unsupported per pin.

Worker `a67516ad9236` passed 34 typed, 51 routing and 222 contract
tests, 35 basic and 18 dispatch cases, both 1,500-call Python controls,
492 SDK opens and 984 live reads. Quickcheck stayed at 118/120 per
layout with 22/22 syncs. No new performance or freshness qualification.

The [README](README.md#benchmarks) now has looping SVGs, reduced-motion
alternatives, expandable comparisons and an offline explorer in the
[benchmark kit](benchmarks/Bloodgraph-Benchmark.zip). WebKit 26.4 and
Firefox 150.0.2 passed desktop and mobile controls. This does not certify
a specific Safari installation. The visible system WebKit view also
showed motion in both regions after six seconds. Launch data is unchanged.
Offline `make test` passed (229 benchmark tests, suite worker
`d26e30f8b94f`). After the SVG stroke fix the asset tests and browser
checks ran again. Evidence: `.build/local145/evidence.json`.

## Parameterized Java receivers — format 144

[Three bytecode sites](benchmarks/DEPTH.md#java-parameterized-receivers)
improved from 0/3 to 3/3, matching both pins. All 12 sibling targets
were retained with no extras. Four upgrades matched clean rebuilds.
Strict depth review remains blocked: 702/692 unreviewed and six
unsupported relationships per pin. Next: distinguish Java local and
nested owners from same-named package types.

Worker `a515443cc691` passed 30 typed, 51 routing and 222 contract tests,
35 basic and 18 dispatch controls, both 1,500-call Python controls,
492 SDK opens and 984 live reads. Both Quickcheck layouts retained
39/40 complete projects, 40/40 symbol sets and 118/120 exact calls.
The [support matrix](README.md#support-matrix) separates these checks
from release qualification. Offline `make test` passed, including three
README examples and 226 benchmark tests. Its worker `0edcd46a3633` is
distinct from the measured pair. Local evidence:
`.build/generic144/evidence.json`. No new timing or maximum-load claims.

## Java sibling types and record accessors — format 143

[Four bytecode controls](benchmarks/DEPTH.md#java-record-calls) improved
from 2/12 to 12/12 with no extra calls. Both CodeGraph pins found 10/12
and repeated a wrong overload. The first candidate missed the varargs and
overloaded accessors. Six upgrades matched clean rebuilds. Both Quickcheck
layouts stayed at 39/40 complete and 118/120 exact, with 22/22 syncs.
Strict depth review remains blocked by 703/693 unreviewed relationships
and six unsupported per pin. Next: isolate the remaining Java record
receivers without inferring generated or dynamic calls from names.

A [follow-up generic record control](docs/BLOCKERS.md#java-parameterized-receiver--29--generic-parameter-calls)
missed 3/3 invocations. This is separate from the twelve calls above.
Offline `make test` passed, including three README examples and 224
benchmark tests. Suite worker `954198da7db4` and the measured worker
differ. Both used launcher `363974a10ded`. Local evidence:
`.build/records143/evidence.json`.

Measured worker `abe59b16eb57` passed 21 Rust, 29 typed, 51 routing and
222 contract tests, 1,500/1,500 on each Python control, 492 SDK opens
and 984 live reads. [README](README.md) separates historical launch
measurements from current development controls. No new speed, stress,
publication or migration qualification.

## Qualified C++ calls and Objective-C++ ivars — format 142

[Clang-backed sites](benchmarks/DEPTH.md#cpp-qualified-calls) improved
from 0/7 to 7/7 without extra calls. Each reference resolved 6/7.
The large mixed fixture now links both direct calls and the pointer
call at 143 to the correct owners. Four format upgrades matched clean
rebuilds. The first worker lost 43 C++ declarations in a .h file.
The corrected worker restored them. Diagnostic paths, 35 basic cases,
18 dispatch cases and both Quickcheck layouts were unchanged from 141.

[Depth review](benchmarks/depth-reviews.csv) retired two Bloodgraph
defects per pin. Strict review remains blocked by 704/694 unreviewed
relationships and six unsupported per pin. This is not language parity.
Next: [Java calls to a second type in the same file](docs/BLOCKERS.md#java-local-owner--29--package-dispatch-skips-the-callers-file).
Both a regular class and a record miss two bytecode-confirmed calls.

The measured worker `d3f660821213` passed 222 contract, 51 routing and
27 typed dispatch tests, both 1,500-call Python controls, 492 SDK opens
and 984 live reads. Offline `make test` passed, including 221 benchmark
tests. The suite worker `f2d30182e9e7` differs; both runs used launcher
`363974a10ded`. Local evidence: `.build/qualified142/evidence.json`.
Freshness was not requalified on 142. No release or cutover.

## External benchmark kit — format 141, revision 2

The [downloadable ZIP](benchmarks/Bloodgraph-Benchmark.zip), [checksum](benchmarks/Bloodgraph-Benchmark.zip.sha256)
and [run guide](benchmarks/portable/README.md) package the development protocol.
No product or index change. On macOS ARM64, using the format 141 pair from
`2f8c699`, both Quickcheck layouts retained 39/40 complete projects,
118/120 exact calls and 40/40 full symbol sets. The four depth CSVs matched
the repository runs byte for byte. SDK checks retained 492 opens and 984
live responses. The standard matrix passed 30/30 in each of nine cells
(270/270, 618.368 ms worst, 9/9 matching rebuilds). This was not a
maximum-load rerun.

The paired smoke test rebuilt the frozen 1,233-file manifest and recorded
360 replies across nine indexes. First-result definition matches:

| Engine | Application | Vendor | Total |
|---|---:|---:|---:|
| Bloodgraph | 99/100 | 19/20 | 118/120 |
| CodeGraph release | 96/100 | 0/20 | 96/120 |
| CodeGraph development | 96/100 | 0/20 | 96/120 |

Neither reference indexed the six vendor files. This is a coverage difference,
not evidence of ranking quality on those files. One trial with one client
does not establish performance superiority. The long paired campaign was
not repeated. Local evidence: `.build/external141/`.

## File-scope C++ variables and Objective-C++ ownership — format 141

[Clang controls](benchmarks/DEPTH.md#cpp-file-variables) improved from
0/8 to 8/8 variables. Both pins found none. The alias fixture retains
all seven aliases and adds the pointer. Four upgrades from 140 matched
rebuilds without losing rows. A separate Objective-C++ regression moves
the constructor call from a vector to its actual method.

[Exact graph agreement](benchmarks/DEPTH.md#why-agreement-fell) fell
from 4/35 to 3/35 because the candidate found a CUDA array both pins
omit. We reviewed all 26 additions per pin, three retired discrepancies
and two existing misses. Strict review remains blocked by 704/694
unresolved differences, two confirmed Bloodgraph defects and six
unsupported per pin. [Quickcheck](benchmarks/QUICKCHECK.md) remains
39/40 projects and 118/120 calls per layout. The two Swift calls still
lack module evidence.

Next, fix [qualified and pointer calls](docs/BLOCKERS.md#objcpp-calls--29--missing-qualified-and-pointer-calls).
The reduced C++ and Objective-C++ controls have all seven call references
but zero matching edges. Both pins resolve six. Preserve corrected
ownership, exclude conflicting declarations and compare edits to rebuilds.

The measured pair passed 222 contracts, 51 routing and 23 typed dispatch
tests plus the added ownership test, 492 SDK opens, 984 live reads and
both 1,500-call Python controls. Offline `make test` passed including
24 typed dispatch and 217 benchmark tests. Launcher `363974a10ded`
matched but measured worker `6aaa0fe3a429` and suite worker
`af5af8154118` differ. Browser and Codex CLI were not exercised.
Local development evidence: `.build/variables141/evidence.json`.
This is not distribution qualification.

## Unbraced C++ linkage aliases — format 140

[Clang controls](benchmarks/DEPTH.md#cpp-linkage-aliases) improved from
1/3 to 3/3 original aliases and 3/7 to 7/7 in the extended fixture.
Both CodeGraph pins found three of seven. The two false variable
classifications disappeared. All four upgrades preserved the call
and matched fresh builds. The first comparison wrongly expected
containment edges not to change when adding and correcting symbols.
The rerun checked each file edge against the exact declaration set.

The [new declaration control](docs/BLOCKERS.md#cpp-declarations--31--declarations-absent-from-symbol-search)
found none of eight file-scope variables in 139 or 140. Follow the
declarator rather than the initializer. Protect prototype and call
identities separately. [Quickcheck](benchmarks/QUICKCHECK.md) still
has 39/40 complete projects and 118/120 calls per layout. Depth
tables match 139. Strict review remains blocked at 709/699 unresolved
differences plus six unsupported per pin.

The measured pair passed 222 contracts, 51 routing and 22 typed dispatch
tests, 492 SDK opens, 984 live reads and both 1,500-call Python controls.
Offline `make test` passed including 214 benchmark tests. Launcher
`363974a10ded` matched but measured worker `586ad6e1bd0d` and suite
worker `18ce8b54480c` differ. Browser and Codex CLI were not exercised.
Local development evidence: `.build/aliases140/evidence.json`. This is
not distribution qualification.

## Swift tuple invocations — format 139

[Swift tuple calls](benchmarks/DEPTH.md#swift-tuple-invocations) no
longer introduce named functions such as `.0`. Both pins and format
138 had two such references. Format 139 has none, retains two slot
facts and preserves all four direct calls. This does not identify a
runtime target. The extended control replaced four bad names without
losing edges. All ten upgrade cases agreed with rebuilds.

The six static receiver comparisons and both [Quickcheck layouts](benchmarks/QUICKCHECK.md)
matched 138. Swift still lacks module evidence on two source-only
calls. All six depth tables matched, leaving 709/699 unresolved
differences and six unsupported per pin. Next, fix [C++ linkage
aliases](docs/BLOCKERS.md#cpp-linkage-alias--31--lost-or-misclassified-c-aliases).
Clang recognized seven aliases in an extended single-file control;
format 139 found three and treated two others as variables.

The measured pair passed 222 contracts, 51 routing and 21 typed dispatch
tests, 492 SDK opens, 984 live reads and both 1,500-call Python controls.
Offline `make test` passed including 211 benchmark tests. Launcher
`363974a10ded` matched but measured worker `e5b58ce74103` and suite
worker `4b85d4287a74` differ. Browser and Codex CLI were not exercised.
Local development evidence: `.build/tuple139/evidence.json`. This is
not distribution qualification.

## Swift static and instance calls — format 138

[SwiftPM dispatch](benchmarks/DEPTH.md#swift-static-receivers) improved
from 4/13 to 13/13 on receiver roles and 0/4 to 4/4 on same-name
methods, with no extras. The first candidate lost an arithmetic operand.
The second merged the two roles. The third passed 21 incremental states,
eight upgrades and both earlier 7/7 target controls. The latter ran
with SwiftPM's own sandbox after a nested sandbox blocked validation.

[Both unchanged review layouts](benchmarks/QUICKCHECK.md) still score
39/40 projects, 40/40 full symbol sets and 118/120 calls with no wrong
targets. Both reach 3/3 Swift calls only in separate package variants.
Do not infer a shared module from directory proximity. Next, check
[tuple projections](docs/BLOCKERS.md#swift-tuple--29--numeric-tuple-positions-look-like-named-callers)
without losing calls inside the receiver or arguments.

The measured pair passed 222 contracts, 51 routing and 20 typed dispatch
tests, 492 SDK opens, 984 live reads and both 1,500-call Python controls.
All six depth tables matched 137. Strict review remains blocked on
709/699 unresolved differences and six unsupported per pin. Offline
`make test` passed including 209 benchmark tests. Launcher `363974a10ded`
matched. The measured worker `61ae7e7fce07` and suite worker
`652f8592ea4a` differ. Browser and Codex CLI were not exercised.
Rejected binaries were removed after digest checks. Local development
evidence: `.build/swift138/evidence.json`. Not release qualification.

## R source environments — format 137

Both [review layouts](benchmarks/QUICKCHECK.md) have 39/40 complete
projects, 118/120 exact calls, 40/40 full symbol sets and zero wrong
targets. Only Swift still misses two external calls. A separate
[SwiftPM probe](docs/BLOCKERS.md#swift-static--29--static-call-missing-even-with-a-known-target)
found one of two calls even with a known target. Address static calls
without losing parameter shadowing or converting reads into calls.

[Explicit R environments](benchmarks/DEPTH.md#r-source-environments)
matched 3/3 in both layouts versus 1/3 on 136 and each CodeGraph pin.
The first worker missed a local alias and bound an earlier call to
a later function. The second missed a damaged provider warning. The
third passed 24 rebuild comparisons and four upgrades. One more
malformed file warns. The depth gate remains open with 709/699
unresolved differences and six unsupported per pin.

The measured pair passed 222 contracts, 51 routing tests, 492 SDK
opens, 984 live reads and both 1,500-call Python controls. Offline
`make test` passed including 205 benchmark tests. The launcher
matched, but the measured worker `cda80bb000ef` and suite worker
`0be8af733b59` differ. Browser and Codex CLI were not exercised.
This is development evidence, not release qualification. The two
rejected binary pairs were removed after digest checks. Local
manifest: `.build/r137/evidence.json`.

## Solidity import aliases and typed receivers — format 136

[Both layouts](benchmarks/QUICKCHECK.md) have 38/40 complete projects,
116/120 exact calls and 40/40 complete symbol sets. No previous target
was lost and no wrong target appeared. R and Swift each miss two calls.
Check explicit R environments next. Keep Swift compilation boundaries
separate from filename proximity.

[Solidity](benchmarks/DEPTH.md#solidity-named-imports) improved from
1/3 to 3/3 in each layout, matching both CodeGraph pins. Two workers
passed the panel but failed additional checks. The third warns on
partial trees and resolves named results to interface declarations
rather than the shadowed library. All seven compiler sites, 17 edit
states and four upgrades passed. Two more damaged files now warn.
The depth inventory still has 709/699 unresolved and six unsupported
per pin. Strict review fails.

The measured worker grew by 33,504 bytes. It passed 219 contracts,
51 routing checks, 492 SDK opens, 984 live reads and two 1,500-call
Python controls. The rejected binary pairs were removed after digest
checks. Source snapshots, logs and the measured pair remain in
`.build/solidity136/`.

Offline `make test` passed (219 contracts and 201 benchmark tests).
The launcher matched but the measured worker `e71f73c4e76e` and suite
worker `045f93622b56` differ. Browser and Codex CLI integration were
not exercised. This is development evidence, not release qualification.
Local manifest: `.build/solidity136/evidence.json` (232 entries).

## C# and VB.NET calls — format 135

[Both layouts](benchmarks/QUICKCHECK.md) now have 37/40 complete
projects, 114/120 exact calls and 40/40 complete symbol sets. Swift,
Solidity and R still miss two calls each. Both .NET panels matched
both CodeGraph pins at 3/3. No prior panel answer was lost.

[Compiler evidence](benchmarks/DEPTH.md#c-and-vb-module-calls) confirms
8/8 static calls, but eight instance targets are missing. The first
worker also misbound four escaped receivers and lost six Razor edges.
The corrected worker restored the previous depth exports, with 709/699
unresolved and six unsupported per pin. Seven edit states and four
upgrades matched clean rebuilds. The worker grew by 91,488 bytes.
It passed 216 contracts, 51 routing tests, 492 SDK opens, 984 live
reads and both 1,500-call Python controls.

Offline `make test` passed (216 contracts and 197 benchmark tests).
The launchers matched, but the measured worker `bfa3fe9a144a` and
suite worker `427e853ef142` differed. Browser and Codex CLI integration
were not exercised. This is not distribution qualification.
Local evidence: `.build/dotnet135/evidence.json`. A separate [upstream
check](docs/PARITY.md) reproduced Swift tuple and C++ linkage problems
on both formats. Neither is a new regression in 135.

## Pascal empty calls — format 134

[Both layouts](benchmarks/QUICKCHECK.md) now have 35/40 complete
projects, 110/120 exact calls and 40/40 complete symbol sets. No
prior target was lost. Five projects still lack two calls each:
C#, Swift, Visual Basic .NET, Solidity and R.

[Pascal](benchmarks/DEPTH.md#pascal-empty-argument-lists) moved from
1/3 to 3/3 per layout. Both CodeGraph pins found 1/3. Accepting the
initial mode directive alone recovered only one of four compiler
branches. Handling empty parentheses recovered 4/4 unit calls and
6/6 inherited calls. Seven unit states and four upgrades matched
rebuilds. The worker grew by 9,744 bytes. It passed 212 contracts,
51 routing tests, 492 SDK opens, 984 live reads and both 1,500-call
Python controls. Strict depth still blocks release with 709/699
unresolved and six unsupported per pin.

Offline `make test` passed (212 contracts and 194 benchmark tests).
The launchers matched, but the measured worker `773402452158` and
suite worker `aee0602a358e` differed. Browser and Codex CLI integration
were not exercised. This is not distribution qualification.
Local evidence: `.build/pascal134/evidence.json`.

## Erlang cross-file calls — format 133

[Both layouts](benchmarks/QUICKCHECK.md) now have 34/40 complete
projects, 108/120 exact calls and 40/40 complete symbol sets. No
prior target was lost. Six languages still miss two calls each:
C#, Swift, Pascal, Visual Basic .NET, Solidity and R.

[Erlang](benchmarks/DEPTH.md#erlang-module-calls) moved from 1/3 to
3/3 per layout, matching both CodeGraph pins. The separate BEAM
control moved from 1/5 to 5/5. Seven edit states and four upgrades
matched rebuilds. The worker grew by 18,128 bytes. It passed 211
contracts, 51 routing tests, 492 SDK opens, 984 live reads and both
1,500-call Python controls. Strict depth still blocks release with
709/699 unresolved and six unsupported per pin.

Offline `make test` passed (211 contracts and 191 benchmark tests).
The launchers matched, but the measured worker `42d7aaf31fbf` and
suite worker `5c55b0c3a6d6` differed. Browser and Codex CLI integration
were not exercised. This is not distribution qualification.
Local evidence: `.build/erlang133/evidence.json`.

## Experimental F# — format 132

[Both layouts](benchmarks/QUICKCHECK.md) now have 40/40 full symbol
sets, 33/40 complete projects and 106/120 exact calls. No previous
positive was lost. Seven languages each miss two external calls:
C#, Swift, Pascal, Erlang, Visual Basic .NET, Solidity and R.
Prioritize these cross-file failures over further discovery work.
Both breadth floors pass, but strict depth review still blocks release
with 709/699 unresolved and six unsupported per pin.

[F#](benchmarks/DEPTH.md#fsharp-module-calls) matched eight direct
sites after correcting short aliases. Ten edit states and four upgrades
matched rebuilds. The worker grew by 12,157,040 bytes. It passed 209
contracts, 51 routing tests, 492 SDK opens, 984 live reads and both
1,500-call Python controls.

Offline `make test` passed (209 contracts and 188 benchmark tests).
The launchers matched, but the measured worker `1d9c7ee4fead` and
suite worker `22ae3d83f70e` differed. Browser and Codex CLI integration
were not exercised. This is not distribution qualification.
Local evidence: `.build/fsharp132/evidence.json`.

A separate inspection of the seven incomplete projects found
qualified references for all 14 missing calls. Next: verify Erlang
module and arity binding, then C# and VB module visibility. See
[the local findings](docs/BLOCKERS.md#breadth-link--29--qualified-references-without-edges).

## Experimental Haskell — format 131

[Both layouts](benchmarks/QUICKCHECK.md) met the two breadth floors:
39/40 full symbol sets and 32/40 complete projects. Exact calls rose
from 100 to 103/120 with no wrong targets or regressions. F# remains
undiscovered. Seven more languages miss both external calls. These
development results do not prove parity. Strict review remains
blocked at 709/699 unresolved and six unsupported per pin.

[Haskell](benchmarks/DEPTH.md#haskell-module-calls) matched eight
direct sites and excluded a partial application and four shadows.
Nine edit states and four upgrades matched rebuilds. The worker grew
by 3,957,392 bytes. It passed 207 contracts, 51 routing tests, 492 SDK
opens, 984 live reads and both 1,500-call Python controls.

Offline `make test` passed (207 contracts and 185 benchmark tests).
The launchers matched, but the measured worker `507cad9a38fd` and
suite worker `5ca5fbf0916a` differed. Browser and Codex CLI integration
were not exercised. This is not distribution qualification.
Local evidence: `.build/haskell131/evidence.json`.

## Experimental Julia — format 130

[Both layouts](benchmarks/QUICKCHECK.md) now cover 38/40 full symbol
sets, 31/40 complete projects and 100/120 exact calls. No previous
positive was lost. Haskell and F# remain absent. One more complete
symbol set is needed. Seven other languages still miss both external
calls. The 35-family ledger is unchanged, with 709/699 unresolved
relationships and six unsupported per pin.

[Julia](benchmarks/DEPTH.md#julia-module-calls) matched nine direct
sites and rejected a false target after the compiler exposed a name
conflict. Fourteen edit states and four upgrades matched rebuilds.
The measured worker grew by 6,389,120 bytes. It passed 205 contracts,
51 routing tests, 492 SDK opens, 984 live reads and both 1,500-call
Python controls.

Offline `make test` passed (205 contracts and 182 benchmark tests).
The launchers matched, but the measured worker `abf87ba2c06b` and
suite worker `a2af3cecfed8` differed. Browser and Codex CLI integration
were not exercised. This is not distribution qualification.
Local evidence: `.build/julia130/evidence.json`.

## Experimental Elixir — format 129

[Both layouts](benchmarks/QUICKCHECK.md) now cover 37/40 full symbol
sets, 30/40 complete projects and 97/120 exact calls. No previous
positive was lost. Haskell, Julia and F# remain absent. Two more full
symbol sets are required, and seven other languages still miss both
external calls. These counts do not measure real-project completeness.

[Elixir](benchmarks/DEPTH.md#elixir-module-calls) matched nine direct
compiler sites, excluding a function capture. All ten edit states
and four upgrades matched rebuilds. The worker grew by 1,477,472
bytes. All six depth exports stayed identical to 128. Strict review
remains blocked. The measured pair passed 202 contracts, 51 routing
tests, 492 SDK opens, 984 live reads and both 1,500-call Python controls.

Offline `make test` passed (202 contracts and 179 benchmark tests).
The launchers matched. The suite worker `bcb5c2f0e88b` and measured
worker `fd17e3a887e9` differed. Browser and Codex CLI were not exercised.
This is development evidence, not release qualification. Next: verify
two more symbol sets and check the new [Swift raw string change](https://github.com/colbymchenry/codegraph/commit/3999e757dc96adce5601a8bacae41aa384d2ee18)
separately without changing pins.
Local evidence: `.build/elixir129/evidence.json`.

## Experimental Fortran — format 128

[Both layouts](benchmarks/QUICKCHECK.md) reached the 29/40 complete
project floor, up from 28/40. Full symbol sets rose to 36/40 and
exact calls to 94/120 with no wrong targets or lost answers. Three
more full symbol sets are needed. Haskell, Julia, F# and Elixir
still have no coverage here.

[Fortran](benchmarks/DEPTH.md#fortran-module-calls) matched eight
compiler sites after correcting a nested shadowing error. Four upgrades
matched rebuilds. The measured pair passed 200 contracts, 51 routing
tests, 492 SDK opens and 984 live reads. The worker grew by 6,740,848
bytes. No speed or memory claim follows. Strict depth review remains
blocked at 709/699 unresolved and six unsupported cases per pin.

Offline `make test` passed (200 contracts and 176 benchmark tests).
Both Python controls retained 1,500/1,500 calls on the measured pair.
The launchers matched, but the suite worker `3452164998ca` and
measured worker `7e2245547d78` differed. Browser and Codex CLI were
not exercised. This is not distribution qualification.
Local evidence: `.build/fortran128/evidence.json`.

## CFScript query boundaries — format 127

[Reference checks](benchmarks/FRAMEWORKS.md#cfscript-query-boundaries)
improved from 47/57 to 57/57 exact files. Ten extra call references
were removed. Four upgrades matched rebuilds with no edge changes.
The measured worker passed 198 contracts, 51 routing tests, 492 SDK
opens and 984 live reads. Both [Quickcheck layouts](benchmarks/QUICKCHECK.md)
preserved all 126 results. All six depth exports stayed identical.
Strict review still blocks release. Next: close the remaining breadth
gap and check the upstream Ruby heredoc and Swift comment cases.

A separate offline `make test` passed (198 contracts, 173 benchmark
tests). The launchers matched, but the suite worker `e52e9149fb05`
and measured worker `823690a940b6` differed. Browser and Codex CLI
integration were not exercised. This is not a reproducible release build.
Local evidence: `.build/cf127/evidence.json`.

## Experimental Zig — format 126

[Zig module resolution](benchmarks/DEPTH.md#zig-module-calls) matched
9/9 compiler sites without extras. Both [Quickcheck layouts](benchmarks/QUICKCHECK.md)
reached 28/40 complete projects, 35/40 full symbol sets and 91/120
exact calls. No previously measured answer was lost. All four upgrades
matched rebuilds. The measured worker passed 196 contracts, 51 routing
tests, 492 SDK opens and 984 live reads. The breadth floors still need
four more full symbol sets and one more complete project. Strict depth
review still blocks release (709/699 unresolved, six unsupported per pin).

A separate offline `make test` passed (196 contracts, 172 benchmark
tests). The launchers matched, but the suite worker `b478877ea45f`
and measured worker `d59f09f39537` differed. Browser and Codex CLI
integration were not exercised. This is not a reproducible release build.
A separate upstream check reproduced [CFML-SPACE](docs/BLOCKERS.md#cfml-space--29--extra-query-reference)
on both 125 and 126. Local evidence: `.build/zig126/evidence.json`.

## Experimental Clojure — format 125

[Clojure namespace calls](benchmarks/DEPTH.md#clojure-namespace-calls)
brought each [Quickcheck layout](benchmarks/QUICKCHECK.md) to 27/40
complete projects, 34/40 full symbol sets and 88/120 exact calls.
No earlier measured answer was lost. All four upgrades matched rebuilds.
The measured worker passed 194 contracts, 51 routing tests, 492 SDK
opens and 984 live reads. Five more full symbol sets and two more
complete projects are needed for the breadth floors. Depth review
still has 709/699 unresolved and six unsupported per pin.

A separate offline `make test` passed (194 contracts, 169 benchmark
tests). The launchers matched, but the suite worker `688bb3269164`
and measured worker `7d9f9a0e3907` differed. Browser and Codex CLI
integration were not exercised. This is not a reproducible release build.
Local evidence: `.build/clj125/evidence.json`.

## Experimental Perl — format 124

[Perl package resolution](benchmarks/DEPTH.md#perl-package-calls) brought
both [Quickcheck layouts](benchmarks/QUICKCHECK.md) to 26/40 complete,
33/40 with full symbols and 85/120 calls. No measured answers were lost.
The four upgrade runs matched rebuilds. The measured worker passed 192
contracts, 51 routing tests, 492 SDK opens and 984 live reads. The
depth ledger remains blocked. To reach the breadth floors we still
need six more full symbol sets and three more complete projects.

A separate offline `make test` passed (192 contracts, 166 benchmark
tests). The launchers matched. The test worker `37d339e2542e` and
the measured worker `1878bf611ced` differed. Browser and Codex CLI
integration were not exercised. This is not a reproducible release build.
Local evidence: `.build/perl124/evidence.json`.

## Kotlin and Scala instance calls — format 123

The [compiler-backed scope checks](benchmarks/DEPTH.md#declared-jvm-receivers)
improved from 3/6 to 6/6 per language with no extra calls. All
previous targets survived. Combined inputs test collisions, not
interop. Six upgrades matched rebuilds. The measured worker passed
six JVM contracts, 51 routing tests, 492 SDK opens and 984 live reads.
The [breadth panel](benchmarks/QUICKCHECK.md) remains at 25/40
complete projects, 32/40 full symbol sets and 82/120 exact calls per
layout. Strict depth review still has 709/699 unresolved relationships
and six unsupported per pin. Local evidence: `.build/instances123/evidence.json`.

A separate offline `make test` passed, including 188 contracts and
164 benchmark tests. Both builds used launcher `363974a10ded`, but the
suite worker (`27bf78df7fdd`) differed from the measured worker
(`b87bd9a45761`). This does not verify reproducible distribution
builds. Browser and Codex CLI integration were not exercised.

## Kotlin and Scala package objects — format 122

[Quickcheck](benchmarks/QUICKCHECK.md) rose from 23 to 25 complete
projects and from 78 to 82 exact calls out of 120 per layout.
Full symbol coverage stayed at 32/40. Both review projects now
match both CodeGraph pins at 3/3 with no extras. The first worker
miscounted comments as arguments. The corrected build selected both
overloads and rejected shadowed objects. On the [harder controls](benchmarks/DEPTH.md#kotlin-and-scala-objects)
it matched 3/6 per language, with no extras. Three instance calls per
language remain missing. The worker grew by 35,856 bytes.

The measured pair passed 185 contracts, 51 routing tests, four
upgrade checks, 492 SDK opens and 984 live responses. Six depth
exports matched 121. Strict review remains blocked on 709/699
unresolved relationships and six unsupported per pin. Local evidence:
`.build/jvm122/evidence.json`. This is not a release build.

Offline `make test` passed, including 163 benchmark tests. The
full-suite worker (`b81e0839`) differs from the measured development
worker (`d3a5c4bd`). The launcher hashes match. Neither the browser
nor Codex CLI integration was exercised.

## Returned Lua and Luau tables — format 121

[Quickcheck](benchmarks/QUICKCHECK.md) rose from 21 to 23 complete
projects and from 74 to 78 exact calls out of 120 per layout.
Full symbol coverage stayed at 32/40. Both pinned CodeGraph builds
and 120 had 1/3 calls per language. [Format 121](benchmarks/DEPTH.md#lua-and-luau-tables)
had 3/3 with no extra calls. The first worker incorrectly linked
three Luau path cases. The corrected worker rejected all three and
retained the gains. The two Quickcheck comparison summaries differed
only by worker hash. Python stayed at 12/12 with four clear negatives
per state. The measured worker grew by 21,392 bytes, not a memory
measurement. Local evidence: `.build/lua121/evidence.json`.

Four upgrades, 182 contracts, 51 routing tests, 492 SDK opens
and 984 live responses passed on the measured worker (`3f56d053`).
Six depth exports matched 120. Strict review remains blocked on
709/699 unresolved relationships plus six unsupported per pin.
Offline `make test` passed on a separate development build
(worker `48c261f7`), including 159 benchmark tests. Browser and
Codex CLI integration were not exercised. This is not distribution
reproducibility or a cutover recommendation.

## Python reassignment and saved imports — format 120

[The 114 assignment cases](benchmarks/PYTHON.md#python-rebindings)
improved from 7/12 to 12/12 per state with four clear negatives.
Both pinned CodeGraph builds matched 2/12 in each fresh comparison.
The 683-file CPython replay added seven calls without losing any.
The first candidate guessed a destination after dynamic mutation;
the retained worker rejects that case. Two upgrade orders, six live
client variants, both 1,500-call controls, 178 contracts, 51 routing
tests, 492 SDK opens and 984 live responses passed. The first client
assertion treated all SDK neighbors as calls. The corrected test
checks both the saved call and the distinct value reference.

Offline `make test` passed, including 157 benchmark harness tests.
The launcher hashes matched. The development workers in the full
suite and the comparison differed (`7588a979` vs `97b9f769`).
The latter ran the controls above. Neither is a verified distribution.

[Quickcheck](benchmarks/QUICKCHECK.md) still measures 21/40 complete
projects and 32/40 full symbol sets per layout. Six depth exports
matched 119. Strict review remains blocked: 709/699 unresolved and
six unsupported per pin. Keep CodeGraph installed. Local evidence:
`.build/pyrebind120/evidence.json`. This is not release qualification.

## Bash function visibility and the 114 review — format 119

[Bash](benchmarks/DEPTH.md#bash-script-visibility) improved from zero
files to 8/8 definitions and 3/3 calls per layout without extras. Both
layouts have 21/40 complete projects and 32/40 full symbol sets, eight
and seven short of the respective CBM floors. Worker +1,395,984 bytes.
No new memory, speed or freshness qualification.

[Quickcheck](benchmarks/QUICKCHECK.md) reproduced the 114 assignment
result on 118 and 119. All three passed the guard, not strict coverage.
Next: [five missing Python calls](docs/BLOCKERS.md#py-rebinds--29--saved-imports-after-multiple-writes).
The 119 pair passed three Bash contracts, four isolated upgrades,
CLI/MCP/live SDK replay, 51 routes, both 1,500-call Python controls,
35/35 direct and 18/18 dispatch controls, 492 SDK opens and 984 live
responses. All six depth comparisons were unchanged from 118. Strict
review still blocks on 709/699 unresolved and six unsupported per pin.
Local evidence: `.build/bash119/evidence.json` and `.build/review114/`.

Offline `make test` passed (175 contracts, 20 worker tests, 156
benchmark tests). Quickcheck rejected 119 when 118 was requested
without issuing a score. The full-suite worker (`cccad84b…`) and
comparison worker (`a047f4cf…`) are separate development builds,
not distribution reproducibility evidence.

## Tcl script visibility — format 118

[Both Tcl layouts](benchmarks/DEPTH.md#tcl-script-visibility) moved from
no files to 8/8 definitions and 3/3 expected calls without extras.
Each 40-project layout now has 20 complete projects and 31 full symbol
sets, nine and eight short of the respective CBM floors. The macOS
development worker grew by 120,032 bytes. No new resource, SDK speed
or freshness qualification.

Two failed candidates exposed valid EOF and separator errors. Four Tcl
contracts, CLI/MCP/live SDK replay and four disposable upgrades passed
after correction. Both Python controls passed 1,500/1,500 each. Verified
51 route tests, 35/35 direct and 18/18 dispatch controls, 492/492 SDK
opens and 984/984 live answers. All six depth comparisons were unchanged
from 117. Strict review remains blocked on 709/699 unresolved and six
unsupported per pin. Evidence: `.build/tcl118/evidence.json`. Next:
[Bash literal sources](docs/BLOCKERS.md#bash-source--31--sourced-shell-functions-not-discovered).

Offline `make test` passed (172 contracts, 20 worker tests, 153
benchmark tests). Full-suite and comparison workers had different
development hashes (`d72b956c…` and `1b55b620…`). This does not qualify
reproducible distribution artifacts.

## OCaml compilation units — format 117

[Compiler replay](benchmarks/DEPTH.md#ocaml-compilation-units): 116 and
both pins skipped all three files. Format 117 found 8/8 definitions and
3/3 calls without extras in each layout. Complete projects improved to
19/40 and full symbol sets to 30/40, still 10 and 9 short respectively.
The worker grew by 8,996,800 bytes. No new memory or latency claim.

The scope regression exposed a false caller and four missed calls in
the first working build. The corrected pair passed all three OCaml
contracts, four isolated upgrades, CLI/MCP/live SDK removal and recovery,
51 route checks, 35/35 direct and 18/18 dispatch controls, 492/492 SDK
opens and 984/984 live answers. All six depth comparisons were unchanged
from 116. Strict review remains blocked (709/699 unresolved and six
unsupported per pin). Local evidence: `.build/ocaml117/evidence.json`.

Both Python controls passed 1,500/1,500 each, including 500 imports
and no extras. Offline `make test` passed (168 contracts, 20 worker
tests, 151 benchmark tests). The full-suite development worker hash
(`2aa6f83a…`) differs from the measured pair (`4364cc24…`); this was not
a reproducibility run. A separate [Tcl probe](docs/BLOCKERS.md#tcl-source--31--literal-source-and-namespace-calls-not-discovered)
found no files in either layout on 117 or either pin.

## Objective-C class messages — format 116

[Clang replay](benchmarks/DEPTH.md#objective-c-class-messages): 1/3 → 3/3
in each layout, matching both pins. All four isolated upgrades and 22
contract states matched clean builds. The first two candidates had
receiver and selector errors that the new contracts caught. Both
40-project layouts now have 18 complete projects and 29 full symbol sets,
still 11 and 10 short respectively. No new resource, freshness or
distribution qualification. The [four new differences per pin](benchmarks/DEPTH.md#selector-identity-in-depth-v116csv)
are the two sides of a corrected selector identity. Strict review still
blocks on 709/699 unresolved and six unsupported per pin. Direct 35/35,
dispatch 18/18, both Python controls 1,500/1,500 each, SDK opens 492/492
and live responses 984/984 passed. Next: [OCaml compilation units](docs/BLOCKERS.md#ocaml-units--31--compilation-units-not-discovered).
The compiler confirms three applications, but neither Bloodgraph nor
the pinned references discovered the files.

Offline `make test` passed (165 contracts, 51 routes and 149 benchmark
tests). The separate full-suite and comparison builds are development
checks, not a reproducible release pair. Local evidence:
`.build/objc116/evidence.json`.

## PHP function imports — format 115

[OPcache-checked PHP calls](benchmarks/DEPTH.md#php-function-imports):
1/3 → 3/3 in each layout. No extras. Both CodeGraph pins linked the
duplicate to the wrong file. Each 40-project layout now has 17 complete
projects and 29 full symbol sets, still 12 and 10 short respectively.
The language ledger is unchanged: 709/699 unresolved and six unsupported
per pin. Direct 35/35, dispatch 18/18, both Python controls 1,500/1,500
each, SDK opens 492/492 and live responses 984/984 passed. No new speed
or release qualification. Offline `make test` passed (161 contracts, 51 routes and 147 benchmark
tests). The full-suite and comparison workers have distinct development
hashes, not reproducibility evidence. Local evidence:
`.build/php115/evidence.json`.
Next: [Objective-C class messages](docs/BLOCKERS.md#objc-class-message--29--static-receiver-lost-across-files).
Both pins link two class calls that the 115 graph omits in each layout.

## Saved Python imports — format 114

[Python replay](benchmarks/PYTHON.md#saved-python-imports): 9/12 → 12/12,
no extras. Both CodeGraph pins missed three and added one wrong target.
Both file orders upgraded cleanly. The CLI, MCP and SDK agreed before
and after provider changes. All 13,797 matched CPython call rows survived.
The broader matrix is unchanged: 16/40 complete projects, 29/40 full
symbol sets in both layouts, 35/35 direct and 18/18 dispatch controls.
Strict depth remains blocked at 709/699 unresolved and six unsupported
per pin. SDK checks: 492 opens and 984 live responses passed. No new
speed, memory, freshness or platform qualification. Next: the
[PHP namespace gap](docs/BLOCKERS.md#php-use-function--29--imported-functions-missing)
and missing language coverage.

Offline `make test` passed, including 157 contracts and 145 benchmark
tests. Local evidence: `.build/alias114/evidence.json`. The comparison
worker and the separate scratch build have different hashes. These are
development builds, not a reproducibility check.

## C and C++ visibility — format 113

[Clang-backed review](benchmarks/DEPTH.md#header-visibility): 8/24 → 24/24
without extras, matching both pins. All 12 upgrade comparisons and 64
edit states matched clean builds. Both 40-project layouts rose from
14 to 16 complete projects, with 61/120 exact calls and no other score
changes. Still 13 complete projects and 10 full symbol sets short of
the CBM breadth thresholds. Strict depth remains blocked at 709/699
unresolved and six unsupported per pin. Verified 154 contracts, 51
routes, 19 worker tests, both Python controls, 492 SDK opens and 984
live responses. Evidence: `.build/header113/`. Next: Python assignment
and rebinding, then remaining cross-file and symbol gaps.

## Imported packages — format 112

[Mixed Java and Go](benchmarks/DEPTH.md#package-imports): 4/8 → 8/8 with
no extra targets. The first candidate failed two new ownership controls.
The next passed both. Preserved 12/12 CLI directions and five upgrade
comparisons. The 211-file comparison is unchanged. Verified 17 typed
dispatch tests, 51 routes, 153 contracts, 19 worker tests, both Python
sets, 492 opens and 984 responses. Evidence: `.build/mixed112/`.

The same 80 manifests reproduced the Linux 108 scores locally.
Only Rust improved across the two 40-project layouts: each rose from
13 to 14 complete projects. Symbol coverage remains 29/40. Next:
header visibility and namespace calls. No release or performance claim.

## Unrelated edits — format 111

[Replayed the review](benchmarks/DEPTH.md#unrelated-edits) on macOS ARM64:
6/6 calls survived instead of 0/6. Both CLI directions stayed exact
through addition and removal. Mixed packages improved from 0/8 to 4/8.
Both pins find 8/8. Next: resolve the four imported destinations.
All five upgrades matched rebuilds. The 211-file corpus was unchanged:
709/699 unresolved, six unsupported per pin. Verified 15 typed-dispatch
tests, 51 routes, 153 contracts, 19 worker tests, two Python sets,
492 opens and 984 responses. Evidence: `.build/guards111/`.

## Pascal signatures and independent review — format 110

[Compiler checks](benchmarks/DEPTH.md#pascal-explicit-calls) now match
8/8 and 7/7 without extras. Rejected two candidates that lost Normalize.
The final corpus gained two valid pairs and lost one invalid call per
comparison. Strict review remains open: 709/699 unresolved and six
unsupported per pin. Verified 51 route tests, 153 contracts, 19 worker
tests, both language controls, two 1,500-call Python sets, 492 SDK opens
and 984 responses. Evidence: `.build/arity110/`.

[Independent format 108 review](benchmarks/DEPTH.md#linux-review-of-format-108):
verified all 529 entries and reproduced six edit-sensitive losses in
108 and 109. Fix Java, Go and Rust first. Index success is not proof
of dependency coverage.

## Pascal statement calls — format 109

[Compiler check](benchmarks/DEPTH.md#pascal-implicit-statements): 0/5 → 5/5 on
each of two variants with no extra calls. The compiler exposed an incorrect
nested destination in the first attempt. The corrected build preserves
the callback as indirect. All 13 edit states matched clean indexes.
The 211-file comparison recovered five pairs per pin, no losses.
Strict review remains blocked: 711/701 unresolved, six unsupported per
pin. Next: reject the [wrong-arity call](docs/BLOCKERS.md#pascal-arity--29--incompatible-direct-call)
shared by both pins. Evidence: `.build/pascal109/`.

Offline `make test` passed, including 136 benchmark tests. Verified 50 route
tests, 153 contracts, 19 worker tests, 35/35 basic and 18/18 advanced controls,
two 1,500-call Python sets, 492 SDK opens and 984 live responses. This is
local development evidence, not release or performance qualification.

## Swift sibling targets — format 108

[Compiler-backed control](benchmarks/DEPTH.md#swift-sibling-targets):
local relationships 0/6 → 6/6 and parameter calls 4/7 → 7/7, no extras.
All 14 sibling edit states matched clean rebuilds. Isolated 107→108 sync
added a reference, lost no edge and refused downgrade. The 211-file
matrix and Swift site replay were unchanged. Strict review remains
blocked at 716/706 unresolved plus six unsupported per pin. Next: review
high-count Pascal, ArkTS and Kotlin call differences. Evidence:
`.build/target108/`.

Offline `make test` passed, including 135 benchmark tests. Verified 49 route
tests, 153 contracts, 19 worker tests, 35/35 basic and 18/18 advanced controls,
both 1,500-call Python sets, 492 SDK opens and 984 live responses. This is
a development build, not a performance or distribution qualification.

[Benchmark checkpoints](GOAL.md#make-each-verified-format-available-for-benchmarking)
now have a moving `checkpoints/latest` branch and a fixed branch per new
format. Record the SHA before testing. Older “local only” entries describe
their original validation, not current GitHub availability.

## Swift extensions and optional returns — format 107, checkpoints/format-107 at f234d8a

[One-file compiler control](benchmarks/DEPTH.md#swift-extension-ownership): 0/4 → 4/4, no references to the extension itself. Nine incremental states matched rebuilds. The 7/7 package control remained exact. Isolated 106→107 sync added two references with no lost edge and refused downgrade. The 211-file comparison and Swift site replay were unchanged. Reviewed two differences per pin: an unbound call falsely linked to a field, and a damaged selector reference that remains unsupported. Strict review still fails at 716/706 unresolved plus six unsupported per pin. Evidence: `.build/extension107/` and `.build/swift106-recheck/`.

Offline `make test` passed, including 134 benchmark tests. Verified 48 routes, 153 contracts, 19 native tests, 35/35 basic and 18/18 advanced controls, both 1,500-call Python sets, 492 SDK opens and 984 live responses. Full-suite and controlled workers differ in hash; not distribution qualification. Next: isolate competing Swift types by target, then tackle high-count Pascal, ArkTS and Kotlin call differences.

## Swift package receivers — format 106, local only

[Compiler-backed SwiftPM calls](benchmarks/DEPTH.md#swift-package-receivers): 0/7 → 7/7, no extras. Each pin found 4/7 and added three wrong calls. Swift's typed AST caught two incorrect destinations in an early experiment. The final implementation passed 36 rebuild-equivalent states, including manifest selection, shadows and restoration. Isolated 105→106 sync added exactly seven calls and refused a downgrade. Evidence: `.build/swift106/`.

The flat source-only audit was byte-identical to format 105 (8/10, both Swift misses remain). The 211-file comparison, diagnostics and differences were unchanged. Strict review is still blocked at 718/708 unexplained plus five unsupported per pin. Next: review the seven Swift differences per pin, including the apparent cross-file field call, separately from package inference.

Offline `make test` passed, including 133 benchmark tests. Also passed 19 native tests, 47 routes, 153 contracts, 35/35 basic and 18/18 advanced controls, both 1,500-call Python sets, 492 SDK opens and 984 live responses. Trial cleanup retained the controlled worker and discarded two superseded executables. The separate full-suite build has a different hash. No release or performance qualification.

## Rust child-module calls — format 105, local only

[Cross-file parameters](benchmarks/DEPTH.md#rust-child-receivers) improved from 6/10 to 8/10. The first worker linked the inherent method instead of a competing by-value trait method. Rustc MIR confirmed the wrong target. The corrected worker withholds that link and restores the inherent call when the trait is removed. Seventeen incremental states matched clean builds. Isolated 104→105 sync added one Rust call without losses and refused downgrade. Strict depth review remains blocked at 718/708 unexplained plus five unsupported per pin.

Offline `make test` passed, including 132 benchmark tests. Verified 47 routing tests, 153 contracts, 19 native tests, 35/35 basic and 18/18 advanced controls, 9/9 package calls, both Python controls at 1,500/1,500, 492 SDK opens and 984 live responses. Trial scratch was removed. The rejected worker's source delta, hash, logs and reproduction were retained instead of its executable. The full-suite build and controlled worker have different hashes.

Next: establish Swift module ownership without treating unrelated files as one target. Local logs and hashes: `.build/parameter105/`.

## Trial storage guard — development tools only

[Disposable trials](docs/STORAGE.md) check free space before starting. Nine storage tests passed, including refusal below the configured threshold. The offline format-104 test workspace and Cargo outputs were removed automatically. The complete development evidence retained in `.build/package104/` occupies about 93 MiB logically, including one worker. The separate full-suite build and controlled worker have different hashes. This is not a reproducible-build result.

## Go and Java parameter calls — format 104, local only

[Cross-file calls](benchmarks/DEPTH.md#package-parameter-calls) improved from 2/10 to 6/10. Java and Go gained two each, Dart stayed exact. Rust and Swift missed both each. Both pins scored 10/10. The expanded package control improved from 5/9 to 9/9, with no extras. Strict review remains blocked at 718/708 unexplained plus five unsupported per pin.

Offline `make test` passed, including 131 benchmark tests. Verified 23 incremental states against clean builds, isolated 103→104 upgrade and downgrade refusal, 47 routing tests, 153 contracts, 19 native tests, 35/35 basic and 18/18 advanced controls, both 1,500-call Python sets, 492 SDK opens and 984 live responses. Local evidence: `.build/package104/`. Next: Rust child-module parameter calls.

## Storage hygiene — development tools only

[Disposable trials and cache cleanup](docs/STORAGE.md) separate retained evidence from scratch. On macOS ARM64, two identical 1-hour previews selected 312 old Cargo output groups. Removing 25.98 GiB of logical outputs increased observed filesystem free space by 25.70 GiB. No benchmark or index was pruned. The active worker and retained format 101–103 binaries matched their checksums. The immediate repeat preview selected nothing. Seven tests passed, including failure cleanup, locks, symlinks, age and backup checks. A separate disposable Cargo test regenerated its retired test binary. Local logs: `.build/storage103/`. These savings are not a change in Bloodgraph index size or memory use.

## Cross-file typed receiver audit — format 103

[Five-language controls](benchmarks/DEPTH.md#cross-file-typed-receivers) found four new #29 blockers. Both pins passed 10/10; Bloodgraph passed 2/10 (Dart only). Java, Go, Rust and Swift each missed both calls. All ten compiler-positive controls passed and renaming the selected method invalidated every call. Do not treat 18/18 same-file controls as evidence of cross-file parity.

## Imported Dart parameter calls — format 103, local only

[Typed receiver control](benchmarks/DEPTH.md#dart-imported-receivers): 1/2 → 2/2 valid calls. Both incompatible calls remained absent. Both pins linked both valid and both invalid calls. Sixteen fixture states matched clean rebuilds. The 211-file matrix and Dart sites did not change. Strict review remains open: 718/708 unexplained, including 67 Dart pairs per pin, plus five unsupported each.

Offline `make test` passed, including 130 benchmark tests. Verified 47 routing tests, 153 contracts, 19 native tests, isolated 102→103 sync and downgrade refusal. Preserved the Dart member, read, typedef, import and value controls, both 1,500-call Python sets, 5/5 Terraform provider sites, 492 SDK opens, 984 live responses, 35/35 basic and 18/18 advanced controls. Evidence: `.build/receiver103/corrected/`. Next: audit other language groups for the same receiver and import mistakes. Keep speed and memory work behind language quality.

## Dart cross-file review — format 102, unchanged binaries

[Eleven decisions per pin](benchmarks/DEPTH.md#dart-unbound-receivers) cover eight unbound receivers leading to nine false calls and two incompatible signatures. Strict review remains open: 718/708 unexplained, including 67 Dart pairs per pin. Four cross-file calls involve syntax errors. The positive arity control also exposed DART-IMPORTED-RECEIVER: 2954aeb links only one of two valid calls. Investigate the explicit parameter type before accepting a new edge.

## Dart static reads — format 102, local only

[Static read control](benchmarks/DEPTH.md#dart-static-reads): 2/18 → 18/18, no extras. Both pins matched 12/18 with three extras each. Two extra fixtures caught an uppercase constant double count, two false links and two omitted calls beside a local function. The corrected worker passed 15 rebuild-equivalent states. Across 211 files, five more pairs match each pin. Three new differences per pin are analyzer-confirmed field references. Strict review remains open: 729/719 unexplained, including 78 Dart differences per pin, plus five unsupported relationships each.

Offline `make test` passed, including 128 benchmark tests. Verified 46 routing tests, 153 contracts, 19 native tests, an isolated 101→102 upgrade and downgrade refusal. Preserved 12/12 Dart member calls and 12/12 class references, 11/11 library calls, 10/10 typedef sites, 8/8 function values, 5/5 Terraform provider sites, both Python controls at 1,500/1,500, 492 SDK opens and 984 live responses. Basic and advanced controls stayed 35/35 and 18/18. Local evidence: `.build/reads102/corrected/`. Next: audit receiver ownership and remaining cross-file language differences before performance tuning.

## Dart class member calls — format 101, local only

[Analyzer comparison](benchmarks/DEPTH.md#dart-class-member-calls): 0/12 → 12/12 calls and 0/12 → 12/12 references without extras. Both pins found 11 and 10 respectively with four extra edges each. The 211-file comparison gained 15 calls and 15 class references with no earlier Dart occurrence lost. Strict review remains open: 734/724 unexplained, including 83 Dart differences per pin, plus five unsupported relationships each.

Offline `make test` passed, including 127 benchmark tests. Verified 43 routing tests, 153 contracts, 19 native tests, 17 rebuild-equivalent fixture states and an isolated 100→101 upgrade with downgrade refusal. Preserved 11/11 Dart library calls, 10/10 typedef sites, 8/8 function values, 5/5 Terraform provider sites, both Python controls at 1,500/1,500, 492 SDK opens and 984 live responses. The 35/35 basic and 18/18 dispatch controls were unchanged. Local evidence: `.build/construct101/verified/`. Next: distinguish static reads from instance dispatch. Language quality still precedes performance tuning.

## Dart typedef scope — format 100, local only

[Analyzer comparison](benchmarks/DEPTH.md#dart-typedef-scope): 0/10 → 10/10 without extras. Both pins found 6/10 and linked four uses to local namesakes. The first fix accepted a shadowed import prefix. The corrected worker rejects both tested forms. Thirteen states matched clean rebuilds. The full audit recovered six occurrences without losing a Dart site. Strict review remains open: 755/745 unexplained, including 104 Dart differences per pin, plus five unsupported relationships each.

Offline `make test` passed, including 126 benchmark tests. Verified 40 routing tests, 153 contracts, 19 native tests, a disposable 99→100 upgrade and downgrade refusal, 11/11 Dart import calls, 8/8 function values, 5/5 Terraform provider sites, both Python controls at 1,500/1,500, 492 SDK opens and 984 live responses. Basic and advanced controls stayed 35/35 and 18/18. Local evidence: `.build/typedef100/corrected/`. Next: Dart constructors, static selections and method dispatch. Language quality still precedes performance tuning and release qualification.

## Dart function values — format 99, local only

[Analyzer comparison](benchmarks/DEPTH.md#dart-function-values): 0/8 → 8/8 references with no extras, versus 5/8 with three extras on both pins. All three kept 5/5 calls. In the 211-file audit, 19 added occurrences have distinct analyzer positions. No previous Dart site disappeared. Strict review remains open: 761/751 unexplained, including 110 Dart differences per pin, plus five unsupported relationships each.

Offline `make test` passed, including 125 benchmark tests. Verified 38 routing tests, 153 contracts, 19 native tests, a disposable 98→99 upgrade and downgrade refusal, 11/11 Dart library calls, 5/5 Terraform provider sites, both Python controls at 1,500/1,500, 492 SDK opens and 984 live responses. Basic and advanced controls stayed 35/35 and 18/18. Local evidence: `.build/dart99/final/`. Next: distinguish Dart type references from constructors and calls. Speed, memory and release qualification remain open.

## Explicit Terraform provider selection — format 98, local only

[HCL control](benchmarks/DEPTH.md#terraform-provider-selections): 0/5 → 5/5, no extras, matching both pins. All 24 edit and validation states matched clean builds. The 211-file comparison did not change. Review of eight differences per pin found six conflicting or repeated declarations and two invalid defaults, not eight recovered links. Strict review remains open: 783/773 unexplained plus five unsupported per pin. Next: invalid alias display and Dart reference ownership.

Offline `make test` passed, including 124 benchmark tests. Verified 36 routing tests, 153 contracts, 19 native tests, a disposable 97→98 upgrade and downgrade refusal, both Python controls at 1,500/1,500, 492 SDK opens and 984 live responses. Basic and advanced controls stayed 35/35 and 18/18. Local evidence: `.build/provider98/`. No performance or release qualification.

## Terraform sibling recovery — format 97, local only

[HCL recovery](benchmarks/DEPTH.md#terraform-sibling-recovery) confirms that the output owns the traversal, not the damaged resource. Both pins show a self-reference. The revised worker restores the output and preserves the warning. A previously silent error brings the inventory to 22 warned files. Strict review remains open: 791/781 unexplained, including eight Terraform provider differences per pin, plus five unsupported relationships per pin.

Offline `make test` passed, including 123 benchmark tests. Verified the disposable 96→97 upgrade and downgrade refusal, 34 routing tests, 153 contracts, 19 native tests, the 12/12 HCL address control without extras, four SDK recovery states, 492 opens and 984 live responses. Both Python controls stayed 1,500/1,500. Basic and advanced controls stayed 35/35 and 18/18. Local evidence: `.build/terraform97/warnings/`. Next: distinguish provider aliases from invalid, conflicting and dynamic selections. No release or performance qualification.

## Terraform module addresses — format 96, local only

[HCL traversal comparison](benchmarks/DEPTH.md#terraform-module-addresses): 1/12 with one extra → 12/12 with none. Both pins had four extras. The full comparison recovered three pairs per pin. Two other reference-only links per pin incorrectly targeted a resource block in a variable assignment file. The declaration audit explained another 27 pairs per pin as conflicting targets, not recovered links. Strict review remains open: 792/782 unexplained overall, nine Terraform differences per pin and five unsupported relationships per pin across all languages.

Offline `make test` passed, including 32 route tests. The expanded benchmark suite passed 122 tests. Verified a disposable 95→96 upgrade and downgrade refusal, 153 contracts, 19 native tests, both Python controls, 492 SDK opens and 984 live responses. Basic and advanced controls stayed 35/35 and 18/18. The Pascal site inventory and diagnostics were unchanged. Local evidence: `.build/terraform96/`. Next: audit provider selection and the remaining Terraform self-reference. No speed or release qualification.

## Pascal inherited calls — format 95, local only

[Compiler comparison](benchmarks/DEPTH.md#pascal-inherited-calls): 0/6 → 6/6 direct ancestor calls without extras. Both pins also found all six. Fourteen edit states match rebuilds. The 211-file audit recovered four pairs and five occurrences per pin. No other pairs changed. Strict review remains open: 824/814 unresolved, including 48 Pascal differences each, plus five unsupported relationships each.

Offline `make test` passed, including 120 benchmark tests. Verified 29 routing tests, 153 contracts, 19 native tests, the 94→95 upgrade and downgrade refusal, both Python controls, 492 SDK opens and 984 live responses. Basic and advanced controls stayed 35/35 and 18/18. Local evidence: `.build/overload95/`. Next: check Terraform directory scope and preserve the Pascal overload controls. Performance and release gates remain open.

## Pascal forward classes and helpers — format 94, local only

[Compiler and source checks](benchmarks/DEPTH.md#pascal-forward-classes-and-helpers): 0/4 → 4/4 direct and 0/3 → 3/3 with a callback shadow, matching both pins without extra links. The 211-file comparison now agrees on three more relationships per pin, including the missing forward-class parent. Strict review remains open: 828/818 unresolved differences, including 52 Pascal relationships per pin, plus five unsupported per pin.

Offline `make test` passed, including 119 benchmark harness tests. The expanded routing suite passed 28 tests including 17 type and helper states and a live CLI/MCP check. Also verified 153 contracts, 19 native tests, 93→94 sync and downgrade refusal, both Python controls, 492 SDK opens and 984 live responses. All three Pascal unit layouts stayed 16/16. Basic and dispatch controls remain 35/35 and 18/18. Local evidence: `.build/forward94/helper/`. Next: the unresolved Pascal receiver and overload sites. No release or performance qualification.

## Pascal unit visibility — format 93, local only

[Free Pascal assembly check](benchmarks/DEPTH.md#pascal-unit-visibility): 0/16 → 16/16 in each of three layouts, no extras. Both CodeGraph pins found 11/16 in each. Three rejected calls stayed absent. The broader comparison recovered two calls and two imports per pin. A previously silent Pascal error raised the warning count to 21. Strict review remains open with 830/820 unexplained differences, including 54 Pascal relationships per pin, plus a confirmed forward-class defect and five unsupported relationships per pin.

Offline `make test` passed, including 118 benchmark harness tests. Verified 25 routing tests, including 19 Pascal scope states and four damage/repair states, 153 contracts, 19 native tests, 92→93 sync and downgrade refusal, both Python controls, 492 SDK opens and 984 live responses. Basic and dispatch controls remain 35/35 and 18/18. Local evidence: `.build/pascal93/candidate/`. Next: Pascal receivers, overloads and missing cross-file evidence. Performance and release gates are unchanged.

## Dart libraries and unnamed extensions — format 92, local only

[Analyzer comparison](benchmarks/DEPTH.md#dart-library-calls): 0/11 → 11/11 imported calls, no extras. Both CodeGraph pins found 4/11 with eight extras. An unrelated Map construction no longer points at an unnamed extension. The 211-file comparison now has 1,984 differences, including changed containment identities. Strict review remains open: 835/825 unexplained differences, including 132 Dart pairs per pin, plus five unsupported relationships per pin.

Offline `make test` passed, including 116 benchmark harness tests. Basic and dispatch controls passed 35/35 and 18/18. Verified 22 routing tests, including 27 Dart edit states, 153 contracts, 19 native tests, 91→92 sync and downgrade refusal, both Python controls, 492 SDK opens and 984 live responses. Each engine passed 27/27 module probes in each layout. Local evidence: `.build/dart92/extension/`. Next: the remaining Dart and Pascal differences. No new performance or release qualification.

## Swift values and stored receivers — format 91, local only

[Compiler comparisons](benchmarks/DEPTH.md#swift-values-and-stored-receivers): 7/22 → 22/22 with zero extras. Both pins matched 16/22 with four extras. The separate controls passed 6/6 implicit calls, 2/2 shadowed names and 1/1 SwiftUI callback. All 12 known omissions per pin now match by use site. Two additional field-read pairs are intentional. The diagnostic count rose to 20 files because a dropped property suffix now triggers a warning.

Offline `make test` passed, including 114 benchmark harness tests. Verified 19 routing tests, 153 contracts, 17 native tests, 90→91 sync and downgrade refusal, both Python controls, 492 SDK opens and 984 live responses. Strict review remains open: 889/879 unexplained differences and five unsupported relationships per pin. Local evidence: `.build/swift91/member/`. Next: Dart, Pascal and the remaining semantic gaps. Performance and release gates are unchanged.

## Swift instance lookup — format 90, local only

[Compiler check](benchmarks/DEPTH.md#swift-instance-calls): 1/6 with four wrong targets → 6/6 with none. Both pins found all six with one extra each. Seven more Swift call pairs match each pin in the 211-file audit. Reviewing 35 more differences per pin identified 12 Bloodgraph defects. Strict review remains open: 889/879 unexplained differences, plus those defects and five unsupported relationships per pin.

Verified 14 routing tests, including 15 Swift edit and rebuild states, 153 contracts, 17 native tests, 89→90 sync and downgrade refusal, both Python controls, 492 SDK opens and 984 live responses. Offline `make test` passed. The expanded harness passed 113 tests, including the Swift site audit. The Dart site report stayed byte-identical. Local evidence: `.build/swift90/scope/`. No change to release or performance qualification. Next: Swift function values and type references, then the remaining language gaps.

## Typed Rust field receivers — format 89, local only

[Three-case MIR comparison](benchmarks/DEPTH.md#rust-field-dispatch): 0/12 → 12/12 occurrences with no extras. Both CodeGraph pins matched 10/12 with two extras. The difference is shared trait dispatch before mutable inherent dispatch. The first builds emitted disabled calls or missed the default body. The revised selector passed 14 edit states with rebuild comparisons. The broader depth inventory is unchanged, so the language gate stays open.

Verified 153 contracts, 17 native tests, four Rust compiler tests, six typed-dispatch tests, 88→89 sync, both Python controls, 492 SDK opens and 984 live responses. Offline `make test` passed, including 112 benchmark harness tests. Local evidence: `.build/rust89/trait/`. No performance or release qualification. Next: Ruby method values, Rust import boundaries and the largest open language inventories.

## Scoped Ruby classes — format 88, local only

[Depth review](benchmarks/DEPTH.md#ruby-class-resolution): three Ruby relationships recovered per pin. Four remain per pin. No other language row changed. Strict review fails with 931 unresolved vs release and 921 vs development. Ripper 0/3 → 3/3. Eleven scoped edits and eight separate mutation states matched clean rebuilds. The first attempts missed a singleton next to a second singleton block and retained stale edges after reopening or replacement. The revised tests pass.

Verified 152 contracts, 17 native tests, six typed-dispatch tests, 18/18 Ruby append and 9/9 block controls. Both module layouts scored 27/27 against each pin. Both Python controls matched 1,500 calls with no extras. Verified 492 SDK opens, 984 live responses and 87→88 sync. Offline `make test` passed, including 112 harness tests. Evidence: `.build/ruby88/final/`. No timing, installation or public update. Next: Ruby method values and remaining typed Rust chains.

## Language quality first — format 87, local only

[Priority](GOAL.md#language-quality-for-v1): verify the 35 CodeGraph families and Blood before broad performance work. The [matched depth audit](benchmarks/DEPTH.md#rust-and-ruby-review) on formats 86 and 87 found 31 differing families. Reviewing eight endpoints left 932 unresolved against release and 922 against development. Two confirmed Ruby defects per pin remain. Strict review fails.

[Rust record variants](docs/adr/118.md): format 86 missed valid construction. The first attempt also linked a disabled function. The revised build matched the compiler-backed constructor control and passed scope, multiplicity, sync and rebuild checks. No change in the pinned depth inventory. Offline `make test` passed (150 contract and 112 harness tests). Four Rust compiler tests, 86→87 sync, both Python controls, 492 SDK opens and 984 live reads passed. Evidence: `.build/depth86/` and `.build/switch87/safe/`. Next: [scoped Ruby classes](docs/BLOCKERS.md#rb-scoped--29--missing-scoped-class-relationships) and typed Rust method chains.

## TypeScript result fields — format 86, local only

[Preservation](benchmarks/RECEIVERS.md#instance-fields-on-factory-results): 45,743/45,890 (+2 Microsoft TypeScript), no previously exact answer lost. The graph gained six compiler-supported direct calls without removing edges. [Improvement kit](benchmarks/AGENT-REVIEW.md#result-field-recovery-on-format-86): 37,495/37,624 JS/TS pairs, 107/107 exclusive retained, 19 three-peer misses remain. Python unchanged.

Verified 149 contracts, 30 compiler checks, 17 native tests, six typed-dispatch tests, both 1,500-call Python controls, 492 SDK opens, 984 live reads and 85→86 sync. Development replays held 284/300 and 294/300. Offline `make test` passed, including 111 benchmark harness tests. Evidence: `.build/field86/`. No timing requalification or public update. Keep #29 open.

## macOS reader checks — format 85, local only

[Paired SDK replay](benchmarks/SDK.md#format-85-macos-path-checks): ID p50 fell about 15% in both orders vs 7227707. All 20 p50 and p95 cells improved. Two candidate-first p99s rose. The smaller top-four loss repeated. Both pins still beat all 12 ID metrics. The change retains per-read validation and passed ancestor replacement and recovery, ownership, schema, lifecycle, ranking, traversal, 492 opens and 984 live reads. No new platform or release gate. Evidence: `.build/identity85/`.

## Typed module caches — format 85, local only

[Preservation](benchmarks/RECEIVERS.md#module-cache-annotations): 45,741/45,890 (+6 Microsoft TypeScript), no previously exact answer lost. The broader comparison added 22 compiler-confirmed calls without removals. [Improvement kit](benchmarks/AGENT-REVIEW.md#module-cache-recovery-on-format-85): 37,493/37,624 JS/TS pairs, 107/107 exclusive retained, 21 three-peer misses remain. Python unchanged.

Two rejected patches missed legitimate calls: one blocked unrelated `var` bindings, the other mistook namespace values for instances. The revision passes both regression cases. Staged checks passed: 148 contracts, 29 compiler checks, 17 native tests, six typed-dispatch tests, both 1,500-call Python controls, 492 SDK opens, 984 live reads and 84→85 sync. The two development replays kept 284/300 and 294/300 exact. Offline `make test` passed, including 111 harness tests. Evidence: `.build/lazy-typed85/rc/`. No public checkpoint or cutover.

## TypeScript namespace parameters — format 84, local only

[Preservation](benchmarks/RECEIVERS.md#namespace-parameter-types): 45,735/45,890 exact (+8 Microsoft TypeScript), no previously exact site lost. Of 15 additional edges, 14 were direct and one was a callback. [Improvement kit](benchmarks/AGENT-REVIEW.md#namespace-recovery-on-format-84): 37,489/37,624 JS/TS pairs, all 107 exclusive pairs retained, 25 three-peer misses left. Python unchanged.

Staged checks: 147 contracts, 28 compiler checks, 17 native tests, six typed-dispatch tests, both 1,500-call Python controls, 492 SDK opens, 984 live reads and 83→84 sync passed. Offline `make test` passed, including 111 harness tests. The two development replays kept 284/300 and 294/300 exact. See `.build/tsnamespace84/`. No timing requalification or public update. Next: [module-level cache bindings](docs/BLOCKERS.md#ts-module-let--p0--29) and function-valued fields.

## C and C++ external linkage — format 83, local only

[Module controls](benchmarks/AGENT-REVIEW.md#external-linkage): 14→18/18 external targets on each layout, 9/9 local, no extras. Both CodeGraph pins match. The first patch had two false C++ calls. The revision passed all six Clang sites and 55 edit/rebuild states. Real build targets and headers remain open.

Staged checks passed: 146 contracts, 17 native tests, six typed-dispatch tests, both 1,500-call Python controls, 492 SDK opens, 984 live reads and 82→83 sync. Strict replay found three new definition facts in depth fixtures, no lost rows or changed edges. JS/TS graphs matched format 82 exactly. No timing requalification. Offline `make test` passed, including 111 benchmark harness tests. Local evidence: `.build/linkage83/`. Next: verify type ownership inside TypeScript namespaces. No public checkpoint or cutover.

## Ruby relative loads — format 82, local only

[Module probes](benchmarks/AGENT-REVIEW.md#ruby-relative-loads) now pass 14/18 external targets on each layout vs 18/18 on both pins. All kept 9/9 local with no extra targets. The four C/C++ targets remain open. No broad language or timing qualification.

Staged checks: 145 contracts, 17 native tests, six typed-dispatch tests, 14 Ruby edit states, 18 append and nine block controls, both 1,500-call Python controls, 492 SDK opens, 984 live reads and 81→82 upgrade passed. Eight graph tables matched on 1,444 prior inputs. A separate offline `make test` passed, including 111 benchmark harness tests. Evidence: `.build/ruby82/` and `.build/verify82/`. Next: separate external linkage from file-local symbols and declarations. Keep CodeGraph primary. No new public checkpoint.

## TypeScript exception handlers — format 81, local only

[Catch bindings](benchmarks/RECEIVERS.md#catch-bindings) recovered six exact sites, including the first three-peer miss, without losing any of the prior 45,721. Four more JS/TS pairs, all 107 exclusive pairs preserved. Eleven new calls and no edge removals on the development inputs. Five multi-expression lines remain subject to the span limitation. The two development samples retained 284/300 and 294/300 exact answers. The Python report matched format 80.

Staged checks: 144 contracts, 27 compiler checks, 17 native tests, six typed-dispatch tests, both exact 1,500-call Python controls, 492 SDK opens, 984 live reads and 80→81 sync passed. No timing requalification. Evidence: `.build/catch81/`. Next: the remaining 34 three-peer misses and the six external Ruby/C/C++ probes. Public checkpoints remain 77 and 78.

## Python target expressions — format 80, local only

[Eight more imported pairs](benchmarks/AGENT-REVIEW.md#python-targets), 1,021/1,022 on 683 matched files. Twelve calls and one callback reference added, no lost edges. Fourteen additional unresolved import calls now visible. The final import is a conditional fallback. Two local misses and four unavailable pairs remain. The kit still fails; do not infer safe deletion.

Offline staged `make test` passed (143 contracts, 111 benchmark tests and integration suites). Other checks: 17 native tests, six typed-dispatch tests, both exact 1,500-call controls, 492 SDK opens, 984 live reads and 79→80 sync passed. Eight graph tables matched on 1,444 earlier inputs. No new performance qualification. Evidence: `.build/targets80/`. Next: audit indirect mutations, conditional alternatives and the 35 three-peer JS/TS misses. Keep GitHub formats 77 and 78 fixed.

## Lazy Python package attributes — format 79, local only

[Eight more imported pairs](benchmarks/AGENT-REVIEW.md#lazy-python-packages) on the 683-file subset, 1,013/1,022 total. Eleven added call occurrences checked against CPython ASTs, no lost graph rows. Nine imported and two local misses remain; four identities cannot be tested. The full gate is open. Next: distinguish writes to individual module attributes from rebinding a module. Check the four multiprocessing misses separately.

Staged checks: 19 edit states, 140 contracts, 17 native tests, six typed-dispatch tests, the kit's small CLI check, two 1,500-call generators, 492 SDK opens, 984 live reads and 78→79 mixed upgrade passed. Eight graph tables matched format 78 across the 1,444 earlier inputs. No freshness or timing requalification. Evidence: `.build/lazy79/`.

GitHub checkpoint branches verified on January 1: `checkpoints/format-77` at 97da47b and `checkpoints/format-78` at d99f6ad. Public main remains at 2180164. The Python change is not part of either benchmark build.

## Package calls and improvement kit — format 78

[Java and Go](benchmarks/AGENT-REVIEW.md#package-calls) raised both layouts from 8/18 to 12/18 external calls, without extra targets. The [kit replay](benchmarks/AGENT-REVIEW.md#improvement-kit) preserved 107 BG-only pairs and all 45,721 exact JS/TS sites. All 17 imported Python misses on the matched subset are module-qualified. Two local misses and four unavailable pairs remain separate. No performance requalification.

Staged checks: 17 native tests, 139 contracts, six typed-dispatch tests, both exact 1,500-call Python controls, 492 SDK opens, 984 live reads and 77→78 upgrade passed. Ten new package facts explain the failed strict equality check on language fixtures. No edges changed on the 1,444 earlier inputs. Evidence: `.build/packages78/`, `.build/lessons78/`. Next: Python lazy attribute masks and TS construction scope. Keep CodeGraph primary.

## Format 77 verification — dce240e

A separate staged offline `make test` passed (139 contracts, 111 benchmark tests, 17 native worker tests and the compiler and integration suites). The pinned [module replay](benchmarks/AGENT-REVIEW.md#rust-child-modules) still fails the release gate: BG 8/18 vs both references 18/18 external, 9/9 local each. All 162 outcomes matched the earlier format-76 capture. Evidence: `.build/verify77/evidence.json`. This is a local development checkpoint, not a distribution build or pilot.

## Rust block aliases — format 77

[Two more compiler-backed calls](benchmarks/AGENT-REVIEW.md#rust-local-aliases) recovered without changing siblings or the two-layout results. All ten edit states matched rebuilds. Staged checks: 139 contracts, 17 native tests, three Rust compiler controls, both 1,500-call Python controls, 492 SDK opens, 984 live reads, 76→77 upgrade and 1,444 earlier inputs passed.

Evidence: `.build/alias77/evidence.json`. The 683-file Python control preserved all calls; median CPU rose 1.1% against 551201e. No causal attribution. Next: cross-file Java and Go package resolution, preserving decoy rejection and caller scope.

## Rust file modules — format 76

[Cross-file handoff](benchmarks/AGENT-REVIEW.md#rust-child-modules): 8/18 external targets in both layouts, up from 6/18. Both pinned CodeGraph builds got 18/18. All three got 9/9 local with no extra targets. A compiler-backed test caught and excluded an intermediate false call on a disabled statement. A local alias remains unresolved.

Staged checks: 138 contracts, 17 native tests, three Rust compiler controls, both 1,500-call Python controls, 492 SDK opens, 984 live reads and 75→76 mixed sync passed. Eight graph tables matched on 1,444 earlier inputs and 683 CPython files. Evidence: `.build/rust76/evidence.json`. Next: Rust local aliases, then Java, Go, Ruby and C/C++ cross-file cases. No timing requalification or deployment.

## Empty caller diagnostics — format 75

[Import coverage](benchmarks/PYTHON.md#empty-caller-diagnostics) is now visible in CLI and MCP status and the Node SDK. The 683-file replay had 5,931 unresolved import-call occurrences with zero incomplete files. These are not all defects. An attempted per-reference implementation failed graph equivalence and was discarded. The final summary preserved the eight graph tables on both 683 and 1,444 input replays.

Staged checks: 137 contracts, 17 native tests, both exact 1,500-call generators, live clients, SDK types, 492 opens, 984 live reads, 74→75 upgrade, rollback and rebuild checks passed. Evidence: `.build/coverage75/evidence.json`. Check the 17 remaining imported positives and six missing external language families. Never delete on an empty result alone.

## Python scope collection — format 74 unchanged

[Six matched pairs](benchmarks/AGENT-REVIEW.md#avoid-unrelated-parent-lookups-format-74): skipping unused parent lookups cut median elapsed 39.1% and CPU 40.2% versus 4cdb9e8. No index-size change; RSS rose in two pairs. All 13,774 calls matched in every trial, all eight graph tables matched on the first pair and 1,444 earlier inputs. 135 contracts, 17 native tests, both import generators, SDK and Python clients passed. Evidence: `.build/pycost74/evidence.json`. Still slower than the incomplete format-68 baseline.

## Explicit children of star packages — format 74

[CPython subset](benchmarks/AGENT-REVIEW.md#star-packages): 1,005/1,022 imports, 2,502/2,504 local. +76 selected pairs over format 73, no lost call row. Three new contracts cover masks, writes, restoration and rebuilds. The two pager misses versus f3a61b0 and four excluded pairs remain open.

Staged offline make test passed, including 135 contracts and 109 benchmark tests. Separate staged development checks: 17 native tests, both exact 1,500-call controls, Python clients, 492 opens, 984 live reads, 73→74 sync and 1,444-file graph equivalence. Evidence: `.build/stars74/evidence.json`. [PY-COST](benchmarks/AGENT-REVIEW.md#cold-index-diagnostic) flags a 2.27× elapsed cost versus 68, already present on 72. No superiority or release claim.

## January reviewer replay — format 73

[Package and assignment repairs](benchmarks/AGENT-REVIEW.md) recovered ten selected CPython pairs over c40f497 with no lost call row. 929/1,022 imports, 2,502/2,504 local. Two previously found dynamic pager relationships remain missing versus f3a61b0. Four pairs require the unavailable exact ssl.py. No lost JS/TS pair or exact site. Only 6/18 cross-file controls pass in both layouts.

Staged macOS ARM64: 132 contracts, 17 native tests, both exact 1,500-call controls, CLI/MCP/SDK, 492 opens, 984 live reads, 72→73 sync and graph equivalence on 1,444 earlier inputs passed. Evidence: `.build/packages73/evidence.json`. Next: package star masking and external calls. Not release or timing qualification.

## Python scope ownership — 2027-01-01, format 72

[PY-SCOPE](benchmarks/PYTHON.md#python-scope-ownership): three new controls improved from 1/9 with three extra relationships to 9/9 with no extras. All three binding changes matched clean rebuilds, and both 1,500-call controls remained exact. Eight graph table multisets matched format 71 on 1,444 earlier inputs. No new timing or peer qualification.

Isolated pair `.build/scopes72/final/dist/`: 129 contracts, 17 native tests, Python clients and fresh recovery, SDK lifecycle, ranking, paths, 492 open cycles and 984 live reads passed. Explicit 71→72 upgrade preserved identity. Local evidence: `.build/scopes72/evidence.json`. Next: repeated package imports and dynamic binding limits. No installation changes.

## SDK disjoint batches — 2027-01-01, format 71 unchanged

[Selective retention](benchmarks/SDK.md#format-71-disjoint-endpoints) improved disjoint timings versus abde31a in both orders. Repeated-page effects changed sign with order. Preserve SDK-CHURN, the 12 red peer cells and the separate multi-reader blocker. Lifecycle, ownership, 492 open cycles, 984 live reads, ranking, paths and Python clients passed. Evidence: `.build/churn71/evidence.json`. Next: cold requests and shared reader verification cost.

## SDK page reuse — 2027-01-01, format 71 unchanged

[One checked page](benchmarks/SDK.md#format-71-page-reuse) reduced repeated 55-ID batch means from 90.70 to 24.27 µs (reversed start: 92.26 to 23.96 µs). All 12 ID cells **still lose** to the stronger pin. Nine single-reader latency tails rose against 9056529, none in both starting orders. No claim for eight-reader tails or total memory.

Local evidence: `.build/reader71/evidence.json`. Both staged adapters passed 492 open cycles and 984 live reads each. The new reader passed ownership, recovery, same-ID updates, ordering, ranking, traversal, Python clients and TypeScript checks. All 109 benchmark tests passed. Next: measure cache cost with disjoint working sets and isolate filesystem verification without weakening it.

## SDK endpoint batches — 2027-01-01, format 71

[ID controls](benchmarks/SDK.md#format-71-id-reads): added the missing `getNodesByIds` API. Both references and BG returned the requested endpoints, but all 12 internal competitive cells lost. Next: isolate safe reuse within one generation.

## Python namespace packages — 2027-01-01, format 71

[PY-NS](benchmarks/PYTHON.md#single-root-namespace-packages): 0/5 → 5/5 explicit calls, four sync/rebuild transitions and positive file precedence. CLI, MCP and live SDK controls passed on both layouts. Both 1,000-file Python controls retained all 1,500 calls with no extras. No multi-root or general runtime claim.

Local pair `.build/pep420-71/first/dist/`: 126 contracts, 17 native tests, 492 SDK opens, 984 live responses, path and ranking controls, synthetic 70→71 upgrade. All eight graph tables matched df4a057 on the three application inputs and the depth matrix. The timings below belong to format 70, not 71. Local manifest: `.build/pep420-71/evidence.json`. Next: reader overhead, linked tails and additional Python binding evidence.

## Value-only leaf refresh — 2027-01-01, format 70 unchanged

[Paired sync](benchmarks/EDITS.md#value-only-leaf-binding): on a dense Microsoft TypeScript edit, skipping unused annotation targets reduced median elapsed time by 6.5% and CPU by 6.4% versus the preceding worker. That result does not explain the much larger unpaired differences under load.

[Earlier edit matrix](benchmarks/edits-v70-replay.csv): 270/270 correct and timely, all nine cells 30/30, 9/9 rebuilds, maximum 556.044 ms. [Maximum load](benchmarks/stress-v70-values.csv): 30/30 correct, timely and covered, 3/3 rebuilds, maximum 1,170.278 ms.

[Maximum load](benchmarks/stress-v70-values-repeat.csv) repeat: 30/30 with both builds and both indexers throughout, maximum 1,395.550 ms. Separate staggered [Controlled load](benchmarks/stress-v70-values-staggered.csv): 30/30, maximum 976.869 ms. All eight readers remained connected; 3/3 rebuilds each. Retain the previous failure, sustained-load requirement and independent #41 tail investigation.

The isolated pair in `.build/values70/values/dist/` passed 125 contracts, 26 compiler tests and 17 native tests. Same 45,721 exact identities, 1,540 mapped positives, [eight table multisets](benchmarks/equivalence-v70-values.csv) and fresh storage as the previous pair. SDK path and Python client checks passed. Local evidence: `.build/values70/evidence.json`. Next: Python namespace packages, #41 and SDK-WARM. No installation changes.

## SDK path checkpoint — 2027-01-01, format 70 unchanged

[One-reader path diagnostic](benchmarks/SDK.md#format-70-sdk-paths): selective hydration cut the paired wide three-hop median from 1,154.8 to 519.8 µs. The separate comparison against both pins reached 2× on 6/15 latency cells and halved CPU on 3/5. Short paths lost. Neither search latency nor peak RSS was requalified. Path oracle: 196 ordered endpoint/filter combinations plus missing and newly reachable targets. Ownership, lifecycle, ranking, Python clients, 492 SDK cycles and 984 live reads passed. Evidence: `.build/paths70/evidence.json`. Next: SDK-PATH fixed costs, SDK-WARM hot IDs and #27 shared writer latency.

## Latest development build — 2027-01-01, format 70

[Python value references and recovery](benchmarks/PYTHON.md#value-references-and-syntax-recovery): all four missing value references per pin are now shared. No new graph differences. Three malformed Python files now warn; CPython rejected all three originals. The 211-file recovery audit matched clean graphs after damage and repair. Fresh MCP refused a partial update and recovered on the same connection. No relaxation of the 936/926 unclassified relationship gate.

Isolated pair `.build/pyrefs70/three/dist/` passed 124 contracts, 17 native tests, 26 compiler tests, 492 SDK cycles and 984 live reads. Both Python controls remained 1,500/1,500 with no extras. The exact-answer replay retained 45,721/45,890 and the 35/35, 18/18 and 18/18 language controls matched format 69. Local manifest: `.build/pyrefs70/evidence.json`. Next: investigate unsupported bindings and matched SDK operation costs. No new timing, public release or pilot evidence.

## Prior development build — 2027-01-01, format 69

[Python replay](benchmarks/PYTHON.md): verified 92 archive checksums, reproduced 0/500 imports on format 68 and recovered 500/500 on the reviewer's exact source digest. Both pins and BG reached 1,500/1,500. A separate repeated-name test reached 1,500/1,500 vs 1,000 on each pin. No Python speed claim. [Scope guards](docs/adr/096.md) and coverage notices passed the CLI, MCP and live SDK controls. All ten edit transitions matched rebuilds.

The isolated pair in `.build/python69/four/dist/` passed 122 contracts, 26 compiler tests, 17 native tests, 35/35 basic, 18/18 dispatch and 18/18 Ruby. Retained all 45,721 exact identities across 45,890 development sites; no gains or extra targets. SDK: 492 opens, 984 live reads. Synthetic 68→69 upgrade passed. Evidence: `.build/python69/evidence.json`. No release or installation changes.

[Strict review still fails](benchmarks/DEPTH.md#python-review-v69): 936/926 unclassified relationships, four missing Python references per pin, 31 differing families and 16 recorded diagnostics. Next: PY-REF and PY-PARSE. The maximum-load miss and SDK losses remain open. Format 68 freshness does not qualify 69.

## Independent review triage — 2027-01-01

[Four local issue drafts](docs/BLOCKERS.md#independent-linux-review--2027-01-01) under #26. First priority: Python imports, 0/8 recovered on both 142cf1a and de850d3, against 8/8 same-file controls. Do not infer safe deletion from empty results. The external Linux archive arrived after this triage; see the replay above. Local evidence manifests: `.build/namespace67/evidence.json` and `.build/assertions68/evidence.json`, including the independent Python probes under `review/` in the latter. No public changes.

## Prior development build — 2027-01-01, format 68

[TypeScript receiver fixes](benchmarks/RECEIVERS.md#asserted-selections-and-factory-results-on-format-68) recovered 12 Microsoft answers, reaching 2,941/3,066. All eight groups retained every prior exact identity. Combined: 45,721/45,890; 169 misses remain. A compiler expression review found one compatible target on each of three multi-call lines, not proof of edge coordinates.

Isolated pair `.build/assertions68/cast2/dist/`: 116 contracts, 26 compiler tests including the new span diagnostic, 17 native tests, [reader controls](benchmarks/SDK.md#format-68-reader-controls), [workspace replay](benchmarks/WORKSPACES.md#asserted-receiver-replay) and a disposable upgrade passed. No change to installations, clients or release status.

[Previous edit matrix](benchmarks/edits-v68-replay.csv): 270/270 timely and correct, 30/30 separately and 9/9 rebuilds, slowest 985.721 ms. All nine medians and p95s rose against the unpaired format-63 sample. Keep #41 open.

[Maximum load](benchmarks/stress-v68-assertions.csv) **failed**: 20/30 timely, 30/30 fully covered and correct, 3/3 rebuilds, slowest 2,842.961 ms. [Reader and matched-order analysis](benchmarks/EDITS.md#format-68-edit-replay). No cutover.

## Prior development build — 2027-01-01, format 67

[Namespace pattern calls](benchmarks/RECEIVERS.md#destructured-namespace-functions-on-format-67) now match 3/3 compiler targets in each of TS and JS. The development graph did not change: 45,709/45,890 exact answers, 1,540/1,540 enriched workspace positives. All 181 non-exact development sites still lack their endpoint. Next: parenthesized TS assertions, with negative controls for competing bindings.

Isolated pair `.build/namespace67/pick2/dist/`: 114 contracts, 23 compiler tests, 17 native tests, [reader controls](benchmarks/SDK.md#format-67-reader-controls) and synthetic upgrade passed. No installation changes. Freshness and timing evidence below remains version-specific.

## Prior development build — 2027-01-01, format 66

[Local pattern scopes](benchmarks/RECEIVERS.md#local-pattern-scopes-on-format-66): two more compiler-supported corrections, one Microsoft and one Excalidraw. 45,709/45,890 identities retained; 1,540/1,540 enriched workspace positives. Local draft IMPORT-PATTERN records unresolved destructured namespace calls. No claim about runtime callback targets.

Staged pair `.build/locals66/lexical1/dist/`. 113 contract tests, 22 compiler tests, 17 native tests, [reader controls](benchmarks/SDK.md#format-66-reader-controls) and an isolated upgrade passed. No installation or registration changes. Keep SDK timing and depth evidence tied to format 64 and standard edit evidence tied to format 63.

[Maximum load](benchmarks/stress-v66-locals.csv): 30/30 timely, correct and fully covered, 3/3 rebuilds, slowest 1,059.441 ms. [Unpaired median increase](benchmarks/EDITS.md#format-66-maximum-load). Local evidence: `.build/locals66/evidence.json` and `.build/params65/evidence.json`.

## Prior development build — 2027-01-01, format 65

[Parameter patterns](benchmarks/RECEIVERS.md#destructured-parameters-on-format-65): 11 compiler-supported corrections, 45,709/45,890 prior exact answers preserved by identity. [Workspace positives](benchmarks/WORKSPACES.md#format-65-parameter-replay) 1,540/1,540. New local draft LOCAL-SHADOW: six false calls involving locals, loops or catch parameters. Keep #29 open.

Staged pair `.build/params65/pattern1/dist/`. Passed 17 native, 112 contract and 21 compiler checks, [SDK controls](benchmarks/SDK.md#format-65-reader-controls) and isolated 64 → 65 reindexing. No deployment. SDK performance and depth reports remain format 64; full edit results remain format 63.

## Optional SDK update — 2027-01-01

[Batch hydration](benchmarks/SDK.md#format-64-page-hydration) cut warm 64-result pages from 240.33 to 102.02 µs and 64-caller lookups from 270.53 to 134.65 µs against the prior reader. All 16,128 measured responses per adapter matched. 492/492 opens and 984/984 live answers passed again. No change to the format-64 worker. Keep #35 open: this is not a peer comparison.

[Direct SDK replay](benchmarks/SDK.md#format-64-reader-tails-on-17bf866) on 17bf866: 6,144/6,144 correct top matches. Four median wins, none at target. Of 12 percentile cells, one green, eight yellow and three red. TS eight-reader p95 also rose in six paired batches against our prior adapter. SDK-TAIL remains open. Do not equate faster broad pages with faster concurrent single-result queries.

## Prior development build — 2027-01-01, format 64

[Dart constructions](benchmarks/DEPTH.md#dart-construction-sites-on-format-64): five missed explicit sites recovered. Rejected a first pass that credited a nested construction to its enclosing function. Reviewed 38 further label differences per pin; 943 release and 933 development relationships remain unresolved. Strict review fails. No change to the 31 differing language groups or 16 diagnostics. Controls: 35/35 basic, 18/18 advanced, 18/18 Ruby.

Staged pair: `.build/next61/dart2/dist/`. Local `.build/next61/evidence-manifest-64.json`: 712 SHA-256 entries rechecked. 17 native, 111 contract and 16 route/heritage tests passed. [Reader checks](benchmarks/SDK.md#format-64-reader-controls) and [isolated upgrade](docs/SUPPORT.md) passed. Keep the edit and TypeScript preservation evidence attributed to format 63. Keep #27, #29 and #41 open. No live upgrade, pilot or publication.

[Linked reader profile](benchmarks/EDITS.md#linked-reader-path-probe-on-format-64): rejected an absolute-path experiment. All 60 paired edit observations passed but none of the six timing or CPU intervals excluded equality. The worker remains de87965. Next isolate shared file verification costs without dropping root identity or either content check.

## Prior development build — 2027-01-01, format 63

[Plain parameters](benchmarks/RECEIVERS.md#plain-parameters-on-format-63): 51 incorrectly bound Microsoft TypeScript call occurrences removed on 50 lines. All 45,709 prior correct development sites retained by identity, no new competing targets. All four Excalidraw inventories matched. No inference of actual callback arguments. 111 contract tests, 20 compiler checks, 17 native tests, [reader controls](benchmarks/SDK.md#format-63-reader-controls) and an isolated 62 → 63 upgrade passed. Eight-reader Microsoft add, rename and removal each matched a clean build (570.287, 566.707, 575.715 ms). This was a separate one-cycle smoke test.

[Earlier edit matrix](benchmarks/edits-v63-replay.csv): 270/270 correct and timely, all nine cells 30/30, 9/9 rebuilds, maximum 597.214 ms. [Maximum load](benchmarks/stress-v63-parameters.csv): 30/30 correct, timely and fully covered, 3/3 rebuilds, slowest 1,088.148 ms. [Staggered](benchmarks/stress-v63-staggered.csv): 30/30, 3/3 rebuilds, maximum 915.851 ms. All eight readers remained connected.

Local evidence: `.build/next61/evidence-manifest-63.json`, 564 SHA-256 entries rechecked. Local staged pair: `.build/next61/param1/dist/`. The checkout's ordinary dist directory was not replaced. Do not mix workers, SDK versions or install over CodeGraph. The earlier paired linked edits and SDK speed evidence remain tied to 15466d2. Next: verify current linked tails, separate conditional callback evidence from direct calls and investigate binding-only workspace relationships.

## Prior development build — 2027-01-01, format 62

[Explicit Ruby block parameters](benchmarks/DEPTH.md#ruby-block-controls-on-format-62): 9/9 Ripper fixtures exact, 33 false calls removed, all 48 genuine calls retained. Also 18/18 append controls, 17 native tests, 110 contract tests, three append tests, four unchanged graph comparisons, SDK lifecycle, ownership, 492/492 opens and 984/984 live answers. [Upgrade control](docs/SUPPORT.md) passed on an isolated copy. No installation changes. The edit and latency results below remain format-61 evidence. Neither M5 nor M6 is complete.

## Development checkpoint — 2027-01-01, format 61

[Declaration-only refresh](benchmarks/EDITS.md#declaration-only-refresh) now retains proven unchanged nonlexical calls. [Prior matrix](benchmarks/edits-v61-leaf.csv): 270/270 timely and correct, 9/9 rebuilds, maximum 614.873 ms. [Maximum load](benchmarks/stress-v61-leaf.csv): 30/30 timely and fully covered, 3/3 rebuilds, maximum 1,162.498 ms. [Maximum load](benchmarks/stress-v61-leaf-repeat.csv) repeated 30/30 with full coverage and 3/3 rebuilds, maximum 1,683.772 ms. [Staggered](benchmarks/stress-v61-leaf-staggered.csv): 30/30, 3/3 rebuilds. All eight readers stayed connected. These local runs are not independent release qualification.

Ten matched Microsoft edits cut median explicit sync 27.4% and CPU 28.7% vs 8bc5392. [Open costs](docs/BLOCKERS.md): +3.2% sampled RSS and +16 KiB index directory. The [#39 recheck](docs/PARITY.md#upstream-drift-on-2027-01-01) passed. New [Ruby block parameter defect](benchmarks/DEPTH.md#ruby-block-parameter-development-control) and 29 upstream commits need follow-up. Keep #27 open for sustained sessions, #41 for matched linked edits and #29 for semantic correctness.

[Warm SDK](benchmarks/SDK.md#warm-sdk-diagnostic-on-15466d2): all four medians lower than both references, none at 2×. Only two of 12 percentile cells met the target. Rejected the second cache after mixed tails. The [linked comparisons](benchmarks/EDITS.md#linked-edit-check-on-15466d2) did not establish a stable win or regression on the two priority actions. Keep #41 open.

## Resumed from ed33c1b — 2027-01-01

The [empty-export guard](benchmarks/EDITS.md#empty-exported-instance-set) cut median explicit sync by 5.1% and CPU by 5.6% on the dense Microsoft edit. All 105 contract tests, 17 native tests, four graph comparisons and four workspace inventories passed. #27 remains open. The follow-up above tests a narrow incremental path. Keep #41 and #29 separate; #28 still needs owner approval.

## Prior pause — 2026-12-31, format 61

Local development checkpoint, not a release or cutover. [Prior matrix](benchmarks/edits-v61-replay.csv): 270/270 timely, 9/9 rebuilds, maximum 848.016 ms. Clean local build passed the test suite, 19 compiler checks, [SDK controls](benchmarks/SDK.md#format-61-local-recheck) and 4/4 relocation checks. No independent platform qualification. Accuracy is workload-specific, not a verified overall win over CodeGraph.

Retained local evidence: `.build/m5-next/evidence-manifest.json`; tested pair: `.build/m5-next/verified61/dist/`. Existing installations and client registrations remain unchanged. No background work scheduled.

## Current evidence and next work

- **M1 reproduced** at [37f1e1b](benchmarks/REPLAY.md) in a separate public checkout: 90 fresh indexes, all 21,600 ordered result lists and error flags matched the first run, all 90 explicit-sync controls passed. GitHub and local inventory checks found no new drift beyond [the reviewed CFML changes](docs/PARITY.md). This does not qualify subsequent binaries.
- **M2 failed for 463f4bd.** [The protected comparison](benchmarks/M2.md) scored 95/100 versus 90/100 but lost one exact answer and showed lower callee recall in two groups. This holdout is retired. Continue with independent compiler fixtures and a new evaluation corpus. Do not retry or tune on the protected records.
- **M2 passed for 815c281** on the [second independent split](benchmarks/ROUND2.md#815c281-m2-passed-on-the-second-sample). Both holdouts are retired.
- **M3 verified** for [cooperative focus handoff](docs/SNAPSHOTS.md#m3-verification-on-815c281), not chat history or live socket transfer.
- **M4 verified for the seven specified languages** at [319ffc2](benchmarks/LANGUAGES.md#m4-checks-on-index-v22).
- **M5–M6 open.** Keep CodeGraph installed. No cutover, release or change to client registrations.

### Format 61: factory evidence, upgrades and maximum load

[One local initializer beside an inherited call](benchmarks/RECEIVERS.md#local-factories-on-shared-lines-format-61) now matches the compiler in a fresh index and after incremental edits. All 45,709 prior exact answers and four workspace inventories were preserved. No gain on the large development sets. Both explicit index and sync now refuse to adopt an older owned-format database that lost its owner record. Use a disposable copy and the matching SDK.

[Instrumented maximum load](benchmarks/EDITS.md#format-61-maximum-load-profile) failed: 22/30 timely, 29/30 fully covered. All answers were correct and 3/3 rebuilds matched. The writer alone exceeded two seconds on three edits. The [import-filter experiment](benchmarks/EDITS.md#rejected-import-filter) was inconclusive and excluded. Next isolate receiver candidate processing and module binding under contention. Neither the format-60 standard pass nor an instrumented profile qualifies format 61.

The monitor separates timely answers from full 2×2 coverage. [Maximum load](benchmarks/stress-v61-instrumented.csv): diagnostic only. [Maximum load](benchmarks/stress-v60-retained.csv): retained writer. [Maximum load](benchmarks/stress-v60-maximum.csv): 19b6470. [Maximum load](benchmarks/stress-v59-maximum.csv): earlier lexical writer.

### SDK compatibility after 2a74716

[Projection checks](benchmarks/SDK.md#format-60-reader-projections) reject missing search and traversal tables on new and live readers. Restoration passed. Node 24.20.0, macOS ARM64: 492/492 clean opens and searches, 984/984 live answers. Prior SDK timings predate this change. Remeasure both ranking and non-search reads.

### Staged writer after 19b6470

[Keep clean lexical calls in place](docs/adr/084.md). Ten alternating sync pairs on Microsoft TS reduced median elapsed time by 12.3% and CPU by 12.8%. All eight graph tables matched across 1,444 input files against 19b6470. The [workspace replay](benchmarks/WORKSPACES.md#retained-writer-replay), 17 native tests and 103 contract tests passed.

[Loaded development](benchmarks/EDITS.md#keep-clean-lexical-calls-in-place) is still a blocker. 19b6470 had 29/30 timely with full overlap. The new writer had 25/30 timely, only 29/30 fully covered. Three misses affected all eight readers. Both runs had 30 correct answers and three matching rebuilds. No loaded improvement established. The new [Format 60 edit matrix](benchmarks/edits-v60-retained.csv) passed 270/270 and 9/9 rebuilds, but all six linked medians rose against the previous series. Investigate #27 and #41 separately. [Local drafts](docs/BLOCKERS.md) also track a same-line factory limitation exposed by the staged tests.

### Source access and pending changes, format 60

On macOS ARM64, an unreadable source previously lost both symbols during explicit sync. [ADR 083](docs/adr/083.md) now requires rollback on access failures. The full local test suite passed, including 492/492 SDK opens and 984/984 live answers. [Pending file counts](benchmarks/status-v60.csv) matched both pins on an isolated Git fixture. Reviewed upstream through [05955c37](docs/PARITY.md) without moving pins. Strict status and Shopify restoration remain open. The [depth review](benchmarks/DEPTH.md) still has 986/976 unresolved differences against release/development. None of these checks qualifies a release artifact.

### Linked edit recheck, 4bbd5b5

[Both starting orders](benchmarks/EDITS.md#linked-eight-reader-follow-up-on-4bbd5b5) passed 120/120 per build against v55. Microsoft addition medians improved in both orders. Excalidraw deletion tails changed direction. #41 remains open. Two interrupted, overlapping timings were excluded before the clean series. The [checkout lock](benchmarks/EDITS.md#timing-isolation-incident) now rejects competing edit runners.

### Nested receiver resolution, format 60

[Source-only compiler controls](benchmarks/preservation-v60.csv) retained 45,709/45,890 exact answers by identity, with no new competing destinations. [Workspace audit](benchmarks/WORKSPACES.md#nested-receiver-audit-on-format-60): 4,478 → 4,590 supported additions, zero lost. The broader oracle, not the implementation, explains the earlier 4,067 → 4,478 change. All three engines still found the same 1,540 positives with matched metadata. Keep 37 unconfirmed additions and #29 open.

[The standard matrix](benchmarks/EDITS.md#standard-replay-on-format-60) passed 270/270 edits with a maximum of 898.761 ms, and 9/9 rebuild comparisons. [Controls](benchmarks/DEPTH.md#format-60-regression-controls) passed 35/35 basic, 18/18 advanced and 18/18 Ruby. These do not close loaded freshness or language-depth gates.

A clean macOS ARM64 checkout passed `make test`, SDK ownership, recovery and ranking checks, 492/492 opens and 984/984 reader observations across 1, 8 and 32 readers. Four [local distribution checks](docs/SUPPORT.md#local-relocation-rehearsal) passed. This is not a release build, a private pilot or permission to switch installations.

### Sparse reference index, format 59

[Two further isolated sync checks](benchmarks/EDITS.md#sparse-facts-and-receiver-filtering) cut median CPU by 11.6% and 3.0% in separate comparisons. The new index costs 36–132 KiB on fresh snapshots. On the original staggered schedule #27 still fails: 28/30 timely, 30/30 correct, eight readers retained, 3/3 rebuilds. Both misses spanned two builds and two indexing jobs. No credit for a loaded win.

### Lexical refresh and maximum load, format 59

[Ten Microsoft sync pairs](benchmarks/EDITS.md#lexical-invalidation-on-format-59) reduced elapsed time and CPU by 17% against 6dbb2c4 with unchanged graphs. The new [maximum-load check](benchmarks/EDITS.md#maximum-load-on-format-59) failed: 18/30 timely and only 29/30 spanned by both builds and both indexers. All 30 correct, eight readers retained, 3/3 rebuilds equal. This is heavier than the original staggered run, not a like-for-like regression estimate. Keep #27 open.

### Reader provenance and lexical origins, format 59

[Two new SDK controls](benchmarks/SDK.md#format-59-reader-ownership) reproduced on ea296c2 and passed after the change. Migration, rollback and relocation passed on temporary projects. [Transition audit](benchmarks/format59.py) over 1,444 input files found only the planned lexical origin change (76,224 rows). Same-format graph checks remain strict. Old SDK timings do not qualify this version.

### Matched workspace inputs, ea296c2

[All three engines](benchmarks/WORKSPACES.md#matched-metadata-and-target-audit) found 1,540/1,540 named-import positives. TS 5.9.3 supports all 246 in-project destination rows on the 109 multi-target lines. Across the wider delta, 454/4,521 added rows remain unconfirmed. Keep #29 open.

### Loaded Microsoft TypeScript, format 58

**[Controlled load](benchmarks/stress-v58.csv) failed: 28/30 timely.** All 30 answers were correct, eight readers survived and 3/3 rebuilds matched. A removal and rename took 2,142.809 and 2,334.948 ms, both with [two builds and two indexers](benchmarks/EDITS.md#controlled-load-on-v58). Do not attribute the improvement over 25/30 to the writer change without paired evidence. Keep #27 open. No real-work pilot. The monitor now separates concurrency levels. Future [stress logs](benchmarks/EDITS.md#keeping-failed-stress-runs) retain each reader delay, not just extrema.

### Incremental binding publication, format 58

[Local production register](docs/BLOCKERS.md) tracks findings without changing #26. [Dense write probe](benchmarks/EDITS.md#binding-publication-on-format-58): 16,097 → 17 binding replacements, allocated WAL −37.4% on a Microsoft TypeScript edit. No reliable elapsed improvement. Preserved all graph tables across two orders, the metadata replay and three eight-reader edits. The clean build passed `make test`, SDK ranking and lifecycle, 492 open cycles, 984 committed-view checks and all four local distribution cases, including same-format fallback.

[SDK scan at c05671c](benchmarks/SDK.md#identity-guard-scan-at-c05671c) passed 64/64 searches on two shared workloads. All four median latencies beat both pins but missed 2×. Eight-client pure TS lost at p95 and p99. Keep transport, ranking and identity costs separate. The scan precedes the binding change.

### Reader ownership, format 58

[Local P0 draft](benchmarks/SDK.md#p0-local-draft-reader-follows-a-relocated-index): d83616a failed to detect a different workspace holding the same database. The fix verified 492/492 fresh open cycles and 984/984 ordered responses with long-lived readers at 1, 8 and 32 clients. This does not resolve the loaded-writer deadlines.

### Explicit workspace imports, format 58

[Excalidraw replay](benchmarks/WORKSPACES.md#format-58-replay): with 21 pinned metadata files, 1,540/1,540 named-import positives are present, up from zero without metadata. No source-only graph drift on four trees. This is not an exactness or superiority score. #29 remains open. The clean local build passed `make test`, the five public examples, SDK lifecycle, ranking and 492/492 reader cycles, plus three [migration and relocation checks](docs/SUPPORT.md#local-relocation-rehearsal). Same-format fallback was not tested on this pair. The SDK comparative timings below remain format-57 evidence.

### Source-only #29 comparison

[Workspace evidence](benchmarks/WORKSPACES.md) separates raw rows from endpoint differences. For 1,540 named-import positives supported by extra pinned metadata, the source-only candidate found none and each peer found 1,523. Do not alter the original manifest or infer package ownership by name.

### SDK scan, 5debc6a

[All 7 selected cells passed](benchmarks/SDK.md#matched-scan-at-5debc6a), up from 5. All 96 candidate SDK queries succeeded. Four comparable medians beat both peers but missed 2×. TS + Rust lost p95 and p99 with eight clients. The 740.5 ms first TS index remains unexplained. No release credit.

### SDK ranking, format 57

A [single-result phase probe](benchmarks/SDK.md#phase-probes-and-implementation) dropped from 5,302 to 74 µs. Ambiguous first searches still use Blood; repeat searches reuse only a generation-bound order. Do not extrapolate to other workloads.

### SDK reliability, format 57

[Local reader tests](benchmarks/SDK.md) reproduced 24 open failures in 492 attempts. A bounded SQLite busy handler passed 1,476/1,476 opens and known-hit searches in three repeats. WAL visibility, format rejection, replacement and recovery passed. This is development evidence, not SDK qualification or a change to #26.

### Language kit 1.0, frozen 2180164

[Local diagnostics](benchmarks/LANGUAGE-KIT.md) passed 29/29 eligible smoke cells plus 3/3 Liquid cells. All 40 trace states matched uninstrumented graph digests and expected facts. An unrelated non-JS-family file changed all 18 tested edits to ordinary resolution. The multi-day matrix was not run. These checks do not change M5, M6 or the existing live-edit failures.

**Original SDK blocker (2180164):** [Selected scans](benchmarks/LANGUAGE-KIT.md#ac-scan-where-to-spend-the-next-engineering-session) were clean in 5/7 eligible cells. Two lost an SDK client. A [one-file test](benchmarks/sdk-open.cjs) reproduced 12/96 concurrent open failures (SQLite 261) with 12/12 single opens successful. Resolve startup contention before optimizing per-query CLI launches. This is a local finding, not a posted issue.

### Reversed linked edits, 146675a vs 871692b

[Both starting orders](benchmarks/EDITS.md#linked-edit-order-check-on-v57) passed **360/360 per build**, 30/30 in each cell. The v57 maximum was 544.976 ms. Eight-reader Excalidraw deletions took 5.5% and 5.3% longer at the median; CPU rose 6.4% and 9.2%. Microsoft additions also rose in both orders. All intervals for these increases included equality. Trace both before assigning a cause. [#41](https://github.com/RobLe3/bloodgraph/issues/41) remains open, as does the separate [#27](https://github.com/RobLe3/bloodgraph/issues/27) stress failure. The [verified default callback fix](https://github.com/RobLe3/bloodgraph/issues/39#issuecomment-8248703103) closed one of 15 production sub-issues.

### Defaulted callback parameters, index v57

[Direct call checks](benchmarks/RECEIVERS.md#defaulted-callbacks-v57) improved from **8/16 to 16/16** across TS, TSX, JS and JSX. Both CodeGraph pins scored 16/16. All eight conditional uses remain indexed without inventing a fixed target. Four JS/TS syncs matched clean rebuilds, including removing and restoring a parameter. [#39](https://github.com/RobLe3/bloodgraph/issues/39) covers this bug; [#38](https://github.com/RobLe3/bloodgraph/issues/38) still requires conditional argument-flow evidence.

[All eight development groups](benchmarks/preservation-v57.csv) retained every previously correct site with no competing targets added. The wider comparison removed one Microsoft TypeScript call. The compiler confirmed the parameter, not the unrelated imported declaration. Development replays retained 284/300 and 294/300 by identity. Basic 35/35, advanced 18/18, Ruby 18/18 and depth results held. Core, SDK, isolated sessions, framework, migration from v56 and rollback checks passed. Same-format distribution case skipped pending a distinct v57 pair. [Upstream Shopify review](docs/PARITY.md#shopify-status-drift) opened [#40](https://github.com/RobLe3/bloodgraph/issues/40); neither pin moved.

[Format 57 edit matrix](benchmarks/edits-v57-replay.csv): **270/270** correct and timely, 30/30 separately, all clients retained and 9/9 rebuilds matched. Worst 1,255.640 ms. [Linked Excalidraw](benchmarks/EDITS.md#standard-replay-on-v57) with eight readers rose 19.38 ms at the median relative to the unpaired v55 series. Other smaller increases also need [paired investigation under #41](https://github.com/RobLe3/bloodgraph/issues/41).

**[Controlled load](benchmarks/stress-v57.csv) failed: 25/30 timely**, worst 2,484.075 ms. All five misses spanned two builds and two indexes. All eight clients survived, all answers were correct and 3/3 rebuilds matched. [#27](https://github.com/RobLe3/bloodgraph/issues/27) still blocks daily use.

### Production queue and writer profiling

The [release tracker](https://github.com/RobLe3/bloodgraph/issues/26) had three P0 and nine P1 sub-issues at b4d4249, before #39 and #40. Run `python3 scripts/progress.py` for current numbers and outstanding IDs. Only completed closures count. Issue progress is not milestone verification. All five [public CLI examples](docs/DAILY.md) passed their automated replay against the restored pair. The impact assertion checks only the watcher.

A [separate instrumented build](benchmarks/EDITS.md#shared-writer-trace-on-6b0e9c1) missed one deadline, with 1,725 ms spent in the writer and 263 ms verifying the result. Longest peer wait: 1,724 ms, overlapping the writer. This trace does not replace the 26/30 result. [Three rejected stream implementations](benchmarks/EDITS.md#rejected-lexical-streams) sped up explicit sync but raised sampled RSS. Two regressions persisted with 10 ms sampling. Keep the 100 ms comparison protocol.

### Public CLI trial and wide re-exports, index v56

[Production issues #27–#37](https://github.com/RobLe3/bloodgraph/issues/26#issuecomment-8248048725) now track exit criteria separately. The [authorized public trial](docs/DAILY.md) ran five CLI operations on temporary copies of the 362-file CodeGraph sample. Definition, source, five callers and three local callees checked against source. Impact was a smoke check, not a scored graph. No daily-use authorization or installation switch.

[Alternating trials](benchmarks/EDITS.md#wide-re-export-search-on-v56) against 0f6d063: median explicit sync and CPU fell 9%, eight-reader dense edit medians fell 7–8%. All seven tables matched across 1,444 inputs. Rejected two variants with higher sampled RSS. No CodeGraph performance credit.

**[Controlled load](benchmarks/stress-v56-shared.csv) failed: 26/30**, worst 2,443.871 ms with simultaneous compilation and indexing. Four missed deadlines, all answers correct, all readers connected and 3/3 rebuilds equal. [#27](https://github.com/RobLe3/bloodgraph/issues/27) remains a blocker. Do not extrapolate the v55 standard matrix to this worker.

[Default callback exposure](https://github.com/RobLe3/bloodgraph/issues/38) needs separate review. Both development replays retained all 284/300 and 294/300 exact identities. Core, SDK, sessions, compiler, framework, migration, rollback and same-format exchange with 0f6d063 passed. Basic 35/35, advanced 18/18 and Ruby 18/18 held. No change in the depth CSV. The online inventory reported no unreviewed drift.

### Eight-reader contention, index v56

**0f6d063 failed [Controlled load](benchmarks/stress-v56.csv): 29/30.** A Microsoft TypeScript addition took 2,405 ms. All eight clients remained connected, all answers were correct and 3/3 rebuilds matched. [Six edits overlapped two builds and two indexes](benchmarks/EDITS.md#controlled-load-on-0f6d063), including the miss. Do not start a pilot.

### Rust same-file resolution, index v56

[Rust discrepancies](benchmarks/DEPTH.md#rust-site-review-v56) fell from **37 to 19 per pin**. Fourteen references, six constructions and two calls now match. Four additional graph differences preserve specialized contract links and the owner of a static initializer. Reviewed 17 of the remaining 19 Rust pairs per pin, including three unsupported constructs. Strict review still fails at **986 release / 976 development unresolved** across all languages. The two unresolved Rust cases involve malformed code. The 16 diagnostics and 31 differing language groups remain.

Rust compiler, core, SDK, session, framework, migration and rollback checks passed. Same-format distribution case still needs a distinct v56 worker. All seven graph tables matched v55 on the three M1 snapshots; the 284/300 and 294/300 development replays kept every exact identity. Basic 35/35, advanced 18/18 and Ruby 18/18 held. These controls do not establish parity on production Rust crates.

[Earlier edit matrix](benchmarks/edits-871692b.csv) for **v55**, not v56: 270/270 timely and correct, 30/30 per workload, 9/9 rebuild comparisons, worst 1,378.638 ms. [Dense medians rose](benchmarks/EDITS.md#standard-replay-on-871692b) in all three projects compared with the separate v52 series. Investigate with alternating trials. Heavy-load qualification remains open.

### Nested query recovery, index v55

[CFML nested SQL](benchmarks/FRAMEWORKS.md#nested-cfml-sql-expressions-v55) improved from **4/20 to 20/20** on new extraction controls. The release pin scored 0/20 and development 4/20. Updated the separately hashed reader, not the comparison builds. Ordered calls, Unicode columns, query damage and repair, four sync/rebuild comparisons and existing component probes passed. No claim about runtime dispatch.

All seven tables matched v54 on the three M1 snapshots (362 + 321 + 550 files). Both development replays kept all previous exact answers. The basic, advanced, Ruby and depth matrices were unchanged; strict review still fails at 1,021/1,011 unresolved pairs. Core, SDK, isolated session, framework, migration and rollback checks passed; same-format distribution test skipped pending another v55 worker.

### Cold costs at 1938c37

[Ten fresh indexes per build](benchmarks/COLD.md#two-repository-cold-replay-at-1938c37) beat both CodeGraph pins on observed wall, CPU, sampled RSS and storage for Excalidraw and CodeGraph. **No performance gate credit:** call inventories differ. In a separate alternating comparison against 96ce6f2, v54 took 2.64% and 4.12% longer respectively and used 2.04% and 3.70% more CPU. Investigate both regressions and repeat Microsoft TS with controlled background load. These measurements do not apply to v55.

### All five development method floors, index v54

[Compiler checks](benchmarks/RECEIVERS.md#nested-bindings-and-inherited-instances-v54) reached Microsoft TS **2,929/3,066**, CodeGraph TS **5,007/5,040**, Excalidraw TS **3,105/3,116**, TSX **1,121/1,121** and vendor JS **188/188**. No exact site lost. Relative to abde199 that is 40, 31, 32, 1 and 0 additional exact answers respectively. All 33,359 named functions held. The remaining 181 nonexact sites and plain loop shadowing need further work. Independent release verification is still open.

Two development replays retained 284/300 and 294/300 by identity. Basic 35/35, advanced 18/18 and Ruby 18/18 held. Core, SDK, compiler, sessions, framework, migration from v53 and rollback checks passed. Same-format distribution case skipped pending a distinct v54 worker. [Upstream CFML changes](docs/PARITY.md) need new behavioral controls; both comparison pins remain fixed. The 31 differing language groups and 16 diagnostics remain open. No v54 performance, pilot or publication claim.

### Inline receivers, index v53

[Excalidraw TS](benchmarks/RECEIVERS.md#inline-parameters-and-imported-constants-v53) gained 11 exact sites without losses: **3,094/3,116**, one above both references but **11 below the required 3,105**. The other four method groups and all 33,359 named functions retained their previous results. The first implementation pushed existing callers off a full page. [ADR 069](docs/adr/069.md) records how the final ranking preserved both development replays by identity (284/300 and 294/300), without changing the page limit.

Core, compiler, sessions, SDK, framework, migration from v52 and rollback checks passed. Same-format distribution testing still needs a distinct v53 build. Basic 35/35, advanced 18/18 and Ruby 18/18 held. The language depth comparison did not change. The most recent full edit matrix is for v52, not v53.

### Destructured results, index v52

[Microsoft TS](benchmarks/RECEIVERS.md#destructured-results-v52) now passes at **2,927/3,066**, up 14 without losing an exact site. CodeGraph TS remains 5,007/5,040, TSX 1,120/1,121, vendor JS 188/188 and named functions 33,359/33,359. Four groups meet the minimum. Excalidraw TS needs **22 more** (3,083 → 3,105). Audit the [remaining declarations](benchmarks/receiver-types-v52.csv) and do not credit ambiguous additions as exact answers.

The initial flat-pattern change exposed an extra interface target on Vite. After limiting how renamed keys affect shadowing, the two development replays kept their 284/300 and 294/300 by identity. Basic 35/35, advanced 18/18 and Ruby 18/18 controls remained unchanged; 31 language groups still differ, with 16 diagnostics. [Build troubleshooting](docs/SUPPORT.md#worker-exits-immediately-after-a-local-rebuild) records a macOS worker replacement failure and recovery.

Core, disposable sessions, SDK, compiler probes, framework tests, v51 migration and rollback passed. Same-format distribution case skipped pending a distinct v52 build. A repeat worker build replaced the executable with a different inode and identical bytes. Both the CLI and worker indexed empty disposable roots. Do not apply earlier release rehearsals or timing results to v52.

[Previous edit matrix](benchmarks/edits-v52-replay.csv) at cbd6514: all 270 edits timely and correct, 30/30 in every cell, 9/9 rebuild matches. Maximum 1,336 ms on Microsoft TS. [Tail latency and linked updates](benchmarks/EDITS.md#standard-replay-on-cbd6514) need paired follow-up.

### Live-reader costs, index v51

[Rejected the grouped SQL variant](benchmarks/EDITS.md#nearest-scope-comparison-v51). It matched the previous graphs and saved 0.8–2.6% on explicit sync, but sampled RSS rose in both trials and improvements did not extend to every live operation. Added a lexical ambiguity test. The monitor now reports [controlled load](benchmarks/EDITS.md#controlled-load-on-81b3830) separately for each run, including failed deadlines.

### Guarded factory fallback, index v51

[Guarded reassignment](benchmarks/RECEIVERS.md#guarded-reassignment-v51): CodeGraph TS **5,007/5,040**, up 12 exact sites from v50 and five above the floor. No previously exact answer was lost. Three of five method groups meet the minimum. The remaining deficits are Microsoft TS 12 and Excalidraw TS 22. Surplus answers on CodeGraph do not count toward another project.

Core, compiler probes, sessions, SDK, framework checks, both development replays by identity (284/300 and 294/300), migration from v50 and rollback passed. The [two-export v51 replay](docs/repro-81b3830.json) then passed the same-format case and all three other lifecycle checks. Both binaries matched between local clean builds; neither contained the three tested directory prefixes. Basic 35/35, advanced 18/18 and Ruby 18/18 results and the language depth matrix matched v50. Reviewed upstream uninstall reporting through [c6012067](docs/PARITY.md); no benchmark pin changed. The matching full edit matrix in this section is for v50. **Do not cut over.**

[Controlled load](benchmarks/stress-v51.csv) at 81b3830 passed 30/30 on Microsoft dense edits, max 1,863 ms. All eight readers survived and all three rebuilds matched. Five edits overlapped two builds and two indexes, versus seven in the v50 failure. This is not a paired improvement or a fix for contention.

### TypeScript lexical ownership, index v50

[Both CodeGraph pins and site audit](benchmarks/RECEIVERS.md#scope-and-field-evidence-v50): 53 additional exact answers, no losses or new competing targets. Microsoft TS 2,913/3,066, CodeGraph TS 4,995/5,040, Excalidraw TS 3,083/3,116. **41 still needed** (12, 7, 22). TSX 1,120/1,121, vendor JS 188/188 and named bindings 33,359/33,359. Of 108 additional calls, 31 have several compiler choices on the same line. [Field evidence](benchmarks/field-origins-v50.json) confirms five earlier navigation destinations, not five runtime targets.

Core, disposable sessions, SDK, framework checks, both development replays by identity (284/300 and 294/300), migration from v49 and rollback passed. Same-format distribution testing still needs a distinct compatible build. The 35/35 basic and 18/18 advanced controls, Ruby 18/18 and depth inventory matched v49. All 31 differing language groups remain open. The new README tests caught a query that returned no matches on the demo. They now check actual query results and import traversal in disposable roots.

[Prior matrix](benchmarks/edits-v50-replay.csv): 270/270 timely, 30/30 in every cell, 9/9 matching rebuilds. Maximum 1,213 ms. [Tail latency investigation](benchmarks/EDITS.md#scope-aware-typescript-worker-v50) remains open.

**v50 failed the additional [Controlled load](benchmarks/stress-v50.csv): 27/30.** Maximum 2,419 ms. All clients survived, all answers were correct and all three rebuilds matched. All three deadline misses overlapped two builds and two indexes. Profile the common live check. The ordinary matrix is not a substitute. Keep the pilot blocked.

### Ruby method recovery, index v49

[Ruby Ripper controls](benchmarks/DEPTH.md#ruby-quoted-appends): 6/18 → 18/18 with both CodeGraph pins at 6/18. The two Unicode diagnostics on these new examples cleared. This does not change the 16 diagnostics on the frozen matrix, 31 differing language groups, or unresolved relationship counts. [Decision and limits](docs/adr/064.md).

The new worker matched all seven stored tables on the 1,444 prior paths. Both language-control reports (35/35 and 18/18) and the language depth report matched v48. [Site identities](benchmarks/preservation-v49.csv) and [call differences](benchmarks/call-delta-v49.csv) show no loss or gain across the TS/JS controls. Still 36, 26 and 32 below the three TS floors. The [two-reference comparison](benchmarks/RECEIVERS.md#index-v49-ruby-change) matched v48. Core, isolated sessions, SDK, both development replays by identity (284/300 and 294/300), framework and migration checks passed. Same-format distribution testing was skipped because no second verified v49 build was available. The timings below belong to v48, not to this build.

### Dense writer follow-up, [183a0ae](https://github.com/RobLe3/bloodgraph/tree/183a0ae), index v48

[Prior edit matrix](benchmarks/edits-v48-staged.csv): 270/270 below two seconds, 30/30 separately and 9/9 rebuild comparisons. Maximum 1,201 ms. Excalidraw linked edits with eight clients had a 29 ms higher median than in the prior unpaired run. That rise did not repeat in [alternating trials](benchmarks/EDITS.md#standard-matrix-and-regression-checks). A smaller Microsoft linked-add regression reversed with build order. Keep the tail checks open.

[Concurrent load](benchmarks/EDITS.md#dense-publication-and-controlled-load): reproduced three deadline misses with the original worker. The staged writer passed 30/30 Microsoft dense edits, max 1,741 ms, while clean native builds and CodeGraph indexing ran. Eight clients stayed connected. All three seven-table comparisons matched. [Thirty alternating pairs](benchmarks/EDITS.md#paired-writer-comparison) against 28e3937 reduced median elapsed time 15–16% and measured CPU 9–12%. Explicit sync sampled RSS rose 0.19% with an interval spanning equality. No comparison to CodeGraph or release qualification follows from this. [ADR 063](docs/adr/063.md) explains the transaction and rollback boundary.

The [cold comparison](benchmarks/equivalence-v48-staged.csv) matched all seven tables over 1,444 input paths. Both development replays kept the same exact identities (284/300 and 294/300). Core, isolated sessions, SDK, compiler probes, framework controls, four distribution checks and local portable CI passed. No holdout was reopened.

[Upstream review](docs/PARITY.md#fallback-ownership-ruby-appends-and-partial-setup) through d6a098c0: no pin, README or release change. On four new Ruby development examples, both pins and v48 lost the surrounding methods on both quoted appends to a local. The spaced append and genuine heredoc controls survived. The subsequent v49 check above covers more forms and uses Ruby’s parser.

### Prior development checkpoint: [28e3937](https://github.com/RobLe3/bloodgraph/tree/28e3937), index v48

[Portable CI passed](https://github.com/RobLe3/bloodgraph/actions/runs/52852491811). Local checks passed for the core, isolated sessions, SDK, compiler probes, supported framework controls and both development replays. The [strict relationship review](benchmarks/DEPTH.md#delphi-packages-and-relationship-review-v48) still fails. Next isolate shared writer cost under load, then investigate the remaining receiver and cross-language differences.

- [Receiver controls](benchmarks/RECEIVERS.md#captured-constructions-and-factory-chains-v48): 84 additional exact answers since v46, no selected losses. Still 2/5 floors. Need another 36 on Microsoft TS, 26 on CodeGraph TS and 32 on Excalidraw TS. Investigate reassigned factory locals, nested closures and the five unconfirmed Excalidraw targets. Keep compiler contracts distinct from implementations. Do not retry retired holdouts.
- [Documentation checks](GOAL.md#keep-documentation-current): update the README and affected guides with every behavior change. `make test` checks the worker, SDK and both README format numbers, the first-run example and relative links and sections across the project guides and benchmark reports.
- [Language audit](benchmarks/DEPTH.md#six-foreign-name-collisions-v43): 35/35 simple and 18/18 dispatch controls, not language parity. [All 17 warnings investigated](benchmarks/DEPTH.md#syntax-recovery-at-96ce6f2). Recovered the Delphi package. The other 16 are on malformed fixtures. [Relationship review](benchmarks/DEPTH.md#delphi-packages-and-relationship-review-v48) still has 1,021 unresolved pairs against release and 1,011 against development across a matrix with 31 differing language groups. [All 26 peer-only cross-language calls](benchmarks/DEPTH.md#all-26-cross-language-calls-v46) were sensitive to name changes. Three redirected, including one to a local helper. Do not copy name collisions. Verify mixed-language bindings separately.
- [Caller and callee parity](docs/PARITY.md#calls-between-definitions-with-the-same-name): 6/6 scoped and aggregate endpoints, up from 4/6. [Recursion](docs/adr/054.md) now 4/4 in MCP, including mixed calls. Measure the added text and latency on more recursive queries. [Development comparison](benchmarks/SEMANTIC.md#preserving-development-answers) preserved 284/300 and 294/300 after rejecting two regressions.
- [Support matrix](docs/SUPPORT.md): macOS ARM64 local builds only. Independent candidate review, platform delivery, full integration parity and a reversible authorized pilot remain open.
- [Early v48 stress run](benchmarks/EDITS.md#index-v48-missed-deadlines-during-concurrent-development): failed 3/30 deadlines on the Microsoft dense workload. All eight readers exceeded two seconds on all three edits. [Recorded stress matrix](benchmarks/edits-v48-early-stress.csv). The recorded v47 results below are not evidence of v48 freshness.
- [Upstream writer review](docs/PARITY.md#waiting-for-a-starting-writer): the first strict check stopped at 979cf8ea. Reviewed the change and added two unready record cases. All eight local contention tests passed. No change to either reference pin.
- [Revised v48 live edits](benchmarks/EDITS.md#index-v48-alternating-dense-edits): [Earlier edit matrix](benchmarks/edits-v48-replay.csv) passed 270/270 with 9/9 rebuilds, maximum 1,415 ms. The background indexing run continued, but the concurrent build did not. The earlier failure remains open.

### Cold costs and live edits at 96ce6f2

- [90 cold trials](benchmarks/COLD.md#scoped-receiver-replay-at-96ce6f2) on three repositories, both pins. All paths and selected declarations present. Wall, CPU, RSS and storage ratios were below their numerical targets. Call counts differ on every project. Microsoft timings include contention. No superiority gate credit.

- [Prior edit matrix](benchmarks/edits-96ce6f2.csv): all nine workloads passed 30/30, with 9/9 dense rebuild checks and a 1,392 ms maximum. [Six maxima rose](benchmarks/EDITS.md#96ce6f2-scoped-receiver-changes) compared with separate runs of 7815578. Investigate single-client rename tails and dense removals. Do not treat this as a test of later binaries.

### Earlier verification at 7815578

- [Prior edit matrix](benchmarks/edits-7815578.csv): 30/30 on each workload, 270/270 overall and 9/9 rebuilds matched. Maximum 1,428 ms. All six linked medians fell in separate runs, but all three dense medians rose. [90 alternating dense pairs](benchmarks/EDITS.md#7815578-batch-construction) then passed on both builds with no clear median regression. Several CPU and elapsed maxima increased. Investigate longer sessions and removal costs.
- [Rebuild handover review](docs/PARITY.md#rebuild-handover-after-pid-reuse): upstream 2df8817f reviewed, no README or release change. Both pins remain fixed. On the Bloodgraph build, 8/8 contention checks passed, including automatic writes with the same PID as a synthetic foreign record. This is not daemon parity.
- [Local lifecycle](docs/SUPPORT.md#rehearsing-a-failed-migration-and-same-format-fallback): 4/4 disposable macOS ARM64 checks passed. These include a failed migration, a successful retry and alternating v46 readers and writers. No real installation, editor or client registration was modified.

- [Edit matrix at 0d93795](benchmarks/EDITS.md#0d93795-full-matrix-after-writer-changes): 270/270 correct and on time, 9/9 dense rebuilds matched, maximum 1,426 ms. [9116dbb failed](benchmarks/EDITS.md#9116dbb-failed-freshness-gate) at 3,143 ms. The writer change addressed accumulating log cost, not every possible cause of a slow edit. In 180 further alternating linked pairs, both builds passed all edits. Investigate Excalidraw single-client tails, longer sessions and retained readers before a pilot.

### M6 development rehearsal, not a release candidate

[28e3937 rebuilt-pair replay](docs/SUPPORT.md#verify-migration-on-the-rebuilt-pair): four matching local exports across two runs, 4/4 lifecycle checks, identical rows in all seven compared tables on 1,444 paths. This is one macOS ARM64 host, not independent platform qualification. The new optional replay requires trusted ordinary and previous pairs. The ordinary worker is not a distributable.

[Two clean d448568 exports](docs/SUPPORT.md#local-reproducibility-rehearsal) produced byte-identical CLI and worker binaries on one macOS ARM64 host, matching a separate two-build trial. Both passed local relocation smoke tests. The ordinary developer worker contains build paths. Path rewriting alone failed to reproduce the worker. A [temporary Cargo workspace](docs/adr/058.md) above both local crates resolved the observed discrepancy. Do not distribute `dist/`. Independent builders, the final candidate, packaging, notices, verification on each platform and release approval remain outstanding.

### Batch construction, index v46 unchanged

[Fresh index checks](benchmarks/COLD.md#fresh-database-lookup-indexes) against f63981d: identical rows across all seven graph tables for 1,444 input paths. Median CPU fell 2.2–5.7% in ten alternating pairs per project. Fresh file sizes fell 260–552 KiB, more than the getter-related increase. Microsoft elapsed and Excalidraw RSS remain inconclusive. The [first prototype](docs/adr/057.md) failed on Go and Java. Preserving the two indexes used during dispatch fixed it. Local tests, isolated sessions, SDK, both development replays and a v45 rollback passed. These comparisons do not close the performance gate against CodeGraph.

### Typed getter verification

[Getter evidence](docs/adr/056.md) added 20 exact answers, with no lost selected sites or changed answers on either development replay. All 15 method rows were rebuilt against both pins. Of 124 added call tuples, 91 matched the compiler on a single-call line. The other 33 matched one of several calls. No tuples disappeared.

The 35-language, dispatch and graph audits reproduced the preceding matrices. Both development replays and the isolated session checks ran before a formatting-only change. The formatted pair produced identical rows across seven graph tables for all 1,444 input files. Repeated the local suite (60 contracts and 73 benchmark checks), TypeScript compiler probes, SDK checks against both pins and v45 migration and rollback on that pair. Sync only Bloodgraph indexes with matching binaries. [The previous edit matrix](benchmarks/EDITS.md#f63981d-typed-getters) passed 270/270 with 9/9 matching dense rebuilds. Investigate the slower first Microsoft edit cycle. A second cold series reversed the RSS result, but not the 72 KiB storage increase. See the [page breakdown](benchmarks/storage-v45-v46.csv).

## First working slice

- Rebuilt both binaries from a clean staged tree with fetched upstream sources. Blood check and lint passed. All four native tests and seven integration tests passed. The CLI integration suite sets an empty PATH.
- Checked TypeScript, TSX, JavaScript, JSX, Rust and Blood fixtures, including edits, deletion, rename, rollback, scoped MCP requests and self-indexing. `python3 tests/coexist.py` also kept a real CodeGraph 1.6.7 session usable across companion startup, sync and shutdown.
- [Two-order pilot](benchmarks/PILOT.md): all 27,943 compared symbol tuples matched. Many call pairs differed. Three TS files still produce native recovery warnings.

## Receiver and language follow-up

- A public checkout of `eab7721` reproduced the original pilot counts. The updated receiver rules increased overlap with CodeGraph to 15,311/19,552 TS and 11,108/20,458 Rust call pairs. See the [follow-up](benchmarks/PILOT.md#receiver-follow-up) for mismatches.
- All 445 symbol tuples matched across 18 upstream TS, TSX, JS, JSX and Rust fixtures. Two files needed recovery. A separate Blood example compiles and distinguishes service declarations from layer implementations.
- Current checks: four native Blood tests, one compiler-fixture test, ten integration tests and live coexistence passed. Run `sync` once to reindex prototype v1 data with the new extraction rules.

## Index and retrieval checks

- Added nested-worktree isolation, kernel decoder rejection tests, cycle-safe relative re-exports, structural tie-breaking, bounded source spans and canonical sync versus clean-rebuild checks. The index format is now v4. Run `sync` on a previous prototype index.
- `make test` passed: 2 Rust, 5 Blood (including the separate fixture), 17 CLI/integration and 5 benchmark checks. `python3 tests/coexist.py` passed with the installed reference in a temporary project.
- `python3 benchmarks/fixtures.py` matched 522 symbol tuples in 21 files, including 77 Ruby records. Three files still report recovery diagnostics. On the original 506-file sample against the release snapshot, shared TS call pairs increased from 15,311 to 15,315. Rust stayed at 11,108. This is not a new speed comparison.

## MCP profile and warm reads

- Run `python3 tests/profile.py --node /path/to/node24` with the development build in `.build/oracle` and 1.6.7 on PATH. All three default profiles negotiated 2024-11-05, answered ping and listed only `codegraph_explore`. Argument names, primitive types and required fields matched. The test does not equate descriptions, output or optional catalogs.
- All three returned a tool error for a missing query and JSON-RPC −32602 for an unknown tool, then answered a valid request. Both references returned non-error responses for a different temporary root and a limit of 21. Bloodgraph intentionally rejects both. This tests response classes, not access to another project's contents.
- Each MCP connection now reuses a read-only worker. A live test rejected stale source, observed a separate sync and honored file limits. `make test` passed (2 Rust, 5 Blood, 19 integration and 5 benchmark checks). Live coexistence passed. No session handoff or installation change.

## Frozen lookup comparison

- [First results](benchmarks/M1.md) for runtime `68df002` and [reproduction steps](benchmarks/LOOKUPS.md) at `37f1e1b`. Two independent preparations produced the same input and question hashes. The scored runs used 30 repetitions at one and eight clients: 21,600 replies. Bloodgraph answered 99/100 application questions first; each reference answered 96/100. Both references excluded the vendor files. All three passed 30/30 tiny explicit-sync changes.
- Only one fresh index was timed per project and engine in this run. The [ten-trial replay](benchmarks/REPLAY.md) followed. Bloodgraph still has fewer call rows on every snapshot. Investigate those differences before attributing the indexing gap to optimization.
- Next: check clean-run coverage and intervals, verify language-specific resolution and expand the independently scored tasks. The frozen lookup set is now development evidence, not a holdout.

## Blood compiler follow-up

The compiler exposed a missing `impl` container: a member appeared as a namespace function. The v5 extractor now matches all 11 top-level names, paths and kinds from `blood map --json --sig 'example.*'` on the compiler-checked fixture. The CLI tests check generic calls, trait and service implementations, explicit requirements, negative call edges and deletion. This does not qualify every Blood construct. Run `make test` and `python3 tests/profile.py --node /path/to/node24`.

## Rust module follow-up and clean replay

- The v6 index adds grouped aliases, simple parent imports, trait implementations and conservative typed-parameter calls. [Rust pilot](benchmarks/PILOT.md#rust-module-and-trait-follow-up): 11,467 shared call pairs out of 20,458. All 126 upstream Rust fixture symbol records still matched.
- `make test` passed: 4 Rust tests including two compiled fixture tests, 6 Blood, 1 compiler comparison, 20 integration and 10 benchmark tests. Run `sync` after upgrading from earlier prototypes.
- At `37f1e1b`, the separate public clone reproduced all 21,600 ordered result lists and error flags from the first measurement and all 90 explicit-sync controls. That runtime predates v5 and v6. The [ten-trial comparison](benchmarks/REPLAY.md) is not release evidence for later binaries.

## M2 development corpus

- [Protocol](benchmarks/SEMANTIC.md): froze 300 development and 100 withheld questions before the first candidate run. SHA-256 commitments: development `371d340c921d305b125b77bf74015b93a5b95969fe5fbec50c1aa01b8579ce3d`; holdout `c7157ecb3283b71e622a7a6cdb740dd18ba5fa877bb11b030fede5bf6404a14d`. No holdout score yet.
- Initial `e246e6c` development results: 61/75 caller sets, 62/75 callee sets, 74/75 first locations and 62/75 source inclusions. All 13 source misses lacked an export prefix. Preserving same-line export prefixes raised source inclusion to 75/75 without changing the other counts. This is single-client development evidence, not a comparison or release qualification.

## Upstream watch

On 2026-12-30, the local CodeGraph checkout matched `84428f98`. GitHub main was three commits ahead at `7b6bf85c`. CFML behavior changed without README changes. [Review and open gaps](docs/PARITY.md). The latest release was still v1.6.7. Existing benchmark pins, installations and registrations are unchanged.

## Typed receiver checks

- The v7 resolver follows named imports and re-exports for explicit TS parameter and `this.field` types. Ambiguous owners and union types remain unresolved. Blood ranks concrete members before interface declarations without redirecting interface calls. Run `sync` once to migrate older indexes.
- The development run now has 62/75 caller sets, 63/75 callee sets, 75/75 locations and 75/75 source inclusions. Four previous misses passed and one previous pass failed. The scorer conflates `SqliteDatabase::prepare` (interface at line 49) with `NodeSqliteAdapter::prepare` (body at line 105) because it checks name and file. Keep the failed score. Require declaration identities before a holdout decision.
- A query plan scanned symbols per receiver. Materializing candidate owners and looking them up by indexed qualified name reduced a single diagnostic TypeScript rebuild from 9.57 to 4.79 seconds, with 49,776 call rows and identical development scores. This is not a paired timing result. The host was shared with the clean replay. Recheck on an idle host before performance claims.

## Detached snapshot tests

Both schema-17 producer fixtures (extraction 30 and 31) passed `tests/bridge.py`, including an active WAL, authorized same-root import, cross-root and stale refusal, failed-rebuild rollback and unchanged original DB, WAL and export bytes over import. [Limits and replay](docs/SNAPSHOTS.md). The tests used synthetic temporary projects only. No live session was transferred. Cooperative delivery-state handoff remains open.

## Automatic refresh on request

- Run `python3 benchmarks/edits.py --fresh --clients 1` and repeat with 8. Without an explicit sync, all clients returned correct first results for 30/30 small edits per condition. Worst edit to last reply: 3.7 ms and 95.6 ms respectively (rounded up). All unchanged controls passed. This is a synthetic two-file maximum, not large-project latency or a comparison against either reference.
- `make test`, coexistence, profiles and both snapshot producers passed. Tests include same-size edits with preserved timestamps, refused cross-root writes, transaction failure and recovery, oversize sources and stale imports. The opt-in mode rereads every file. Default read-only sessions still require explicit sync.

## Type-only imports

On the frozen 300-question development set, the v8 resolver recovered six missing endpoints in Excalidraw without losing any previously exact answers. The counts are now 62/75 caller sets, 64/75 callee sets and 75/75 for both lookup and source inclusion. The resolver keeps type-only names out of value calls. Tests cover renamed imports, re-exports, compact syntax, a denied value call and deletion versus rebuild. Run `sync` after upgrading. The holdout remains unused.

## Static class calls and bounded graph replies

The v9 worker uses the kernel's static-method flag for direct class calls, named aliases and `this` dispatch. A class name in a type annotation no longer hides a valid class receiver. Unsupported parameter syntax can still leave calls unresolved. Blood now shows up to 100 direct callers or callees within the same 16,000-byte text budget and reports omissions. Other queries retain their existing caps.

`make test` passed including a 103-caller fixture, static/instance negatives and incremental deletion. On the same development split, three additional exact answers passed without losing previous exact answers: 64/75 caller sets, 65/75 callee sets, 75/75 locations and 75/75 source inclusions. Seven endpoints were missing and 18 extra by the frozen scorer. The larger response can cost more bytes. This is not a holdout or performance claim.

## Cooperative client tests

Both reference servers and the separate companion listed the same eight selected tool names. For `node` and `explore`, required keys, primitive types, enum values and defaults matched. [Client-driven focus tests](docs/SNAPSHOTS.md#resume-a-task-without-moving-a-connection) passed for both builds: approval withheld, same-root source request, cross-root denial, stale refusal, resync, fresh reconnect and rollback to the original connection. The test host implements approval, not a server-side authorization service. No live sessions were moved.

`make test` also covered line windows, exact file and symbol selection, duplicate basenames, hidden paths, stale source and outline reads. Five optional tools still lacked 15 inputs across files, callers, callees, impact and search at this checkpoint. This is not full MCP compatibility.

## Exact-name query plan

On the frozen development workload, SQLite scanned the symbol table for exact graph anchors and node reads. The name index used a different collation. The resolver now finds candidates through the existing case-insensitive index and still checks case-sensitive equality. A query-plan test and separate `scan`/`Scan` callers guard both requirements.

A subsequent Bloodgraph-only run matched all 18,000 pre-change correctness records and reply byte counts, not necessarily every reply byte. On the TypeScript snapshot at one client, the median of question medians fell from 3.152 to 0.081 ms for callers, 3.182 to 0.097 ms for callees and 3.913 to 0.803 ms for source. Eight-client caller p95 fell from 10.542 to 0.236 ms. This was a before/after diagnostic, not counterbalanced performance qualification. No source-hash check was removed.

## Optional graph and search inputs

Compatibility mode now honors file-qualified callers, callees and impact, graph pagination, impact depth, search kind and result limits. `make test` exercises two same-name roots, a second page, a depth change and invalid options. Both reference discovery runs now flag only the five file-listing options as missing. Discovery cannot prove equivalent output. Compatibility mode defaults to 20 direct neighbors, separate from the 100-result native graph cap.

## Eight-tool input checks

After adding file-list options, `tests/continuity.py` matched both pinned servers for all eight selected tool names, property names, primitive types, enum values, required lists and defaults. Neither annotations, descriptions, additional-property rules, rendering nor semantics are certified by this test. `make test`, both import producers, default profile checks and coexistence passed. The file suite exercises paths, glob filtering, depth, metadata, language and package grouping. Native syntax coverage and runtime limits still differ from the references.

## Namespace imports

The v10 worker follows direct namespace calls through relative imports and re-exports. Tests cover ambiguous star exports, hidden names, a shadowing parameter, type-only imports and nested access. On the same development split, exact caller sets rose from 64 to 66 of 75; all 65 previously exact callee sets and all 150 lookup and source answers still passed. Five endpoints are missing and 18 extra by the frozen scorer. The previous timing evidence predates this resolver. Run `sync` to rebuild earlier data.

## Lexical call visibility

The v11 resolver excludes JS/TS locals in unrelated scopes and object members that share a bare function name. This corrected a TypeScript compiler call with two same-file declarations. Development results are 66/75 exact caller sets, 66/75 callee sets and 150/150 lookup and source checks. Four endpoints are missing and 18 extra under the original protocol. This is not a full lexical binder. Tests include same-name property and inaccessible nested function cases.

## Paired development replay

[Two 54,000-reply runs](benchmarks/DEVELOPMENT.md) with one and eight clients finished without tool errors. At `9b951b8`, TypeScript one-client callers took 0.142 ms versus 0.423 and 0.426 ms median, but the source median of 0.837 ms missed the 20% target. Excalidraw callers lost 11/15 versus 12/15. Verifying line labels recovered all 74 application source answers for each reference; the unmatched vendor question is a coverage difference. The report separates raw and location-verified scores. Later resolver changes need another paired run.

## README-driven parser comparison and upstream review

The v12 scanner now routes standalone and embedded sources from the upstream extension list. [Fixture results](benchmarks/LANGUAGES.md): 4,782 matching symbol tuples against development, 4,775 against release. Release CFML disagreements, 17 diagnostic files and eight unrepresented extensions remain visible. Use `sync` after upgrading.

The upstream watcher check found another commit at `a31b01cc` without README changes. It corrects the search distance in a Rust performance test, not the resolver. [The review](docs/PARITY.md) includes a corresponding local correctness fixture. The CLI comparison found 14 unadvertised names out of 26. Neither CodeGraph pin changed.

## Project-scale strict freshness

[TypeScript edit controls](benchmarks/SEMANTIC.md#project-scale-strict-freshness) found a latency regression at `1fab270`: 30/30 correct edits met two seconds at one client, but **0/30** did at eight, despite all answers being correct. The slowest eight-client edit took 2,234 ms.

The worker now rechecks peer commits before repeating a sync. For JS/TS changes without outgoing calls or imports, it skips global resolution only after checking incoming imports against both the old and new manifests. Tests prove that unrelated edges survive and that adding or removing a higher-priority module still retargets calls as a full rebuild would.

On the same 321-file snapshot plus controls, 30/30 isolated edits passed per load. Worst times were 110 ms at one client and 210 ms at eight. Another 30/30 passed at eight clients with a linked caller and an extra callee check, worst 1,865 ms. One run per condition on a shared host. This evidence covers opt-in strict reads, not default automatic watching.

## CLI file graph checks

Blood now computes import components with Tarjan's algorithm and uses reverse breadth-first traversal to find affected tests. Run `python3 tests/dependencies.py --node /path/to/node24`. Both references and Bloodgraph passed a five-file case covering a cycle, its exit code, transitive test discovery, depth, stdin and removal after sync. Version flag checks also passed. As of the latest review, 15/26 registered upstream CLI names appear in local help; 11 do not. This checks names, not option or language parity.

## Repeated source checks

Against `585580d`, the worker now keeps a bounded per-session copy of previously verified files. A hit compares a new read of every byte rather than repeating the digest. A live MCP test rejects a same-size, same-timestamp change after two reads and sees the new body after sync. All 18,000 native development answers retained the same correctness fields and byte counts.

On the TypeScript snapshot, one-client source median/p95 fell from 0.795/0.892 ms to 0.218/0.274 ms. At eight clients they fell from 0.980/1.134 ms to 0.432/0.991 ms. This is a sequential diagnostic, not a paired win. Budget up to 8 MiB of retained source per connection; measure process-tree memory before qualification.

## Typed receiver resolution

The v13 worker follows a single field of a typed structural parameter, resolving that field in the declaring module. It also handles leading line comments and quoted literal types in other parameters. Three new positive cases failed before the change and passed afterward; union types, deeper chains and unrelated receivers remained unresolved. Removal and rebuild agreed. Run `sync` to refresh earlier indexes.

The development pass recovered three previously missing Excalidraw callers. Exact caller sets rose to 67/75 (13/15 on Excalidraw); callees stayed at 66/75. Lookup and source stayed at 75/75 each. One missing endpoint and 18 extra remain under the original scorer. No holdout data used.

## Bounded task context and parity check

`tests/context_cli.py --node /path/to/node24` initially passed both references and failed on Bloodgraph. It now passes all three for a cross-file call, JSON fields and counts, Markdown, node cap, no-code mode and invalid options. Native controls cover stale source, same-name decoys, UTF-16 sizing, oversized declarations and root refusal. This is one synthetic task, not ranking equivalence. The latest online check still found upstream at `a31b01cc`; 16/26 registered names appear in local help.

The [third load replay](benchmarks/DEVELOPMENT.md#repeated-source-verification-at-b86efea) at `b86efea` completed all 54,000 replies without tool errors. TypeScript source median was 0.229 ms at one client; at eight clients p95 was 2.334 ms against 2.915 ms for the faster reference. The latter interval spans a slowdown. Keep M2 open.

## Unicode recovery and strict freshness

[Scanner audit](benchmarks/LANGUAGES.md#ts-and-js-scanner-follow-up-v14): 12 of 203 UTF-16 parse trees differed before the scanner change, zero afterward. The 362-file CodeGraph snapshot no longer reports three incomplete files. Symbol, reference, binding and edge rows matched the previous index exactly. All 283 previously exact development answers still passed, with no gains or losses. Run `sync` to upgrade to v14.

The isolated strict edit workload now passes 30/30 on both CodeGraph and Excalidraw at both loads. Worst times at one and eight clients: CodeGraph 99/203 ms; Excalidraw 102/256 ms. Each trial used two extra synthetic files in an isolated copy. No watcher or linked-call performance claim.

## Incremental graph resolution

The [eight-client linked edit run](benchmarks/SEMANTIC.md#small-import-components) passed 30/30 per project. On CodeGraph the median fell from 794 to 193 ms. Tests compare all six fact tables after retargeting imports, switching type exports, breaking a cycle, renaming or deleting files, and falling back on a large component. A trigger that failed against the previous worker now confirms that a disconnected caller was not rewritten. Large connected edits still need measurement.

## Fourth development load replay

At [7260304](benchmarks/DEVELOPMENT.md#repeat-at-7260304) the repeat passed the 20% warm TypeScript latency target on this development workload, including eight-client source p95. All 54,000 requests completed without a tool error. The monitor now shows 283/300 always-exact native answers for each client count separately from the milestone bars. No holdout run or parity claim.

## Callback evidence

The v15 walker distinguishes anonymous callback arguments from direct calls without dropping them from navigation. The [supplemental diagnostic](benchmarks/SEMANTIC.md#supplemental-callback-diagnostic) explains 13 of 18 extra endpoints. Original development accuracy remains 283/300. Rebuild with `sync` for the additional attribution.

## Wider edit test and comparison scope

A [high fan-in test](benchmarks/SEMANTIC.md#editing-a-heavily-imported-file) found a latency regression the isolated edit test missed. On TypeScript at 7260304 only 3/30 edits cleared two seconds, even though all results and the three sampled rebuilds were correct. Keep this failure visible when evaluating fixes.

M5 now uses the supplied Veins and Codebase Memory results as [historical quality targets](benchmarks/README.md#historical-comparisons), not a requirement to reproduce inaccessible builds. The private comparison maps four TypeScript task families and separates exact questions, recall and precision. This does not relax the matched CodeGraph comparison or make unseen workloads passes.

## High fan-in refresh follow-up

At [ab37f26](benchmarks/SEMANTIC.md#repeat-at-ab37f26) all three eight-client stress runs cleared 30/30 within two seconds. All nine sampled rebuilds agreed. The TypeScript maximum was 1,901 ms. The plan regression test failed before the binding fix and now passes. These are development results; no gate changed.

The [upstream review](docs/PARITY.md) still found release 1.6.7 and main at a31b01cc. Ten registered command names remain absent. Keep existing clients on CodeGraph.

## Constructed receiver chains

The v16 resolver follows `importedInstance.field.method()` when both the exported constant and its field have direct, unambiguous constructors. It excludes static fields, calls through factory arguments and parameter shadows in the fixture. The positive test failed on v15; `make test` now passes. Run `sync` to refresh existing prototype indexes.

The native development pass recovered the last missing Excalidraw caller endpoint. Original scores: 68/75 caller sets, 66/75 callee sets, 75/75 locations and 75/75 source checks (284/300). All expected graph endpoints were returned, but 18 extras remain. The separate callback diagnostic leaves five extra endpoints. These are not new paired timings or holdout results.

## Edits during a strict read

The strict worker now discards the answer if the workspace fails a second check in the same read transaction. The injected edit test failed before the change. `make test` passed, including three live clients with 50 equal-size, fixed-mtime replacements. The 42 concurrent requests can fail explicitly or return a generation that overlapped the request. All clients must answer before and after the writes. This is not an atomic filesystem snapshot.

The TypeScript high fan-in retest passed 30/30 at eight clients, with a median of 1,637 ms, a maximum of 1,917 ms and 3/3 matching rebuilds. Repeat on the other projects and check the cost of strict reads separately from ordinary warm reads.

## Recovery review at upstream 3f966944

[The upstream setup change](docs/PARITY.md#interrupted-initialization) distinguishes partial indexes from healthy ones. Our exporter previously produced unusable snapshots of interrupted setups. The WAL and DELETE tests failed before adding a copied-schema check and now pass. Both pinned complete producers still pass the live bridge controls. No setup, recovery, lock or journal operation on the existing CodeGraph installation was performed.

## Direct calls and declaration selection

The [native replay at 625d89a](benchmarks/DEVELOPMENT.md#repeat-at-625d89a) completed without tool errors. Added a one-hop graph query and native MCP filters for file, declaration start line, page and callback-only exclusion. The new request was rejected before implementation. `make test`, live coexistence, both bridge and focus controls passed. Single development passes: native defaults stayed at 284/300; opt-in direct calls scored 295/300. The latter is not a paired improvement. One 20-neighbor compatibility page missed three endpoints visible on the 100-neighbor native page.

## Host-controlled task focus

The optional [focus adapter](docs/SNAPSHOTS.md#optional-python-host-adapter) now handles explicit approval and two-stage rereads outside the test harness. It has no client discovery, persistent history or automatic rerouting. Both pinned CodeGraph connections remained usable in separate temporary-root tests. Three host tests covered denials, exact focus, ambiguity, changed replies, repeated reads, edits and reconnect. Real editor integration and release verification remain open.

## Opposite-order compatibility replays

At cd61121 all 108,000 replies completed without errors. Bloodgraph gained eight exact answers and lost none relative to either reference at each load and order, counting located source separately from the raw inclusion test. The TypeScript development timing intervals cleared the 20% hurdle but do not establish the M5 margin. The first-page cap cost one exact answer relative to native defaults. The synthetic holdout-shaped scorer test used invented cases, not the withheld file.

## Bounded task context

A 110-caller test with long identifiers previously failed with a size error. Blood now fits the graph to the 64 KiB response budget using only the captured snapshot. It keeps whole nodes, drops edges and code blocks outside the retained set and reports omissions. `make test` passed, including JSON and Markdown with and without code. Both pinned reference context controls passed on the shared small fixture; the new stress case is Bloodgraph-only.

## Skip unused resolver passes

On a TypeScript-only sync, an instrumented worker spent about 60 ms scanning for Rust and Blood relationships. Eight alternating add/remove observations per variant gave median wall times of 1.20 s before and 1.14 s with a language-presence guard, at about 40 MiB peak RSS each. A separate larger SQLite cache experiment increased peak RSS to 55 MiB and was rejected. These are local diagnostics, not paired release measurements.

The production guard checks all files in the current transaction, not just changed paths. `make test` passed, including adding Rust and Blood together, rebuilding, removing Rust while retaining Blood service resolution, and removing the final Blood files. Repeat the strict eight-client runs before claiming headroom.

## Strict refresh and evaluator rehearsal

[cfe82c3](benchmarks/SEMANTIC.md#strict-refresh-at-cfe82c3) passed all 90 eight-client high fan-in edits within two seconds, with all nine sampled rebuilds equal. TypeScript peaked at 1,939 ms. The candidate must still clear small linked changes and both compatibility orders.

The [single-use evaluation protocol](benchmarks/SEMANTIC.md#single-use-m2-evaluation) records the exact candidate, requires opposite-order development evidence and reserves the attempt before opening any withheld data. The rehearsal used only synthetic inputs, including refusal of a changed registration and a second attempt. The original 100 questions remain unopened.

## M2 development candidate 463f4bd

The executable pair built for the [single-use protocol](benchmarks/SEMANTIC.md#single-use-m2-evaluation) matched both hashes from the cfe82c3 high fan-in checks. Each of the 90 high fan-in edits met the two-second bound, with nine matching rebuilds. The same binaries passed the linked edit workload at both loads:

| Project | 1 client: passed, median / max (ms) | 8 clients: passed, median / max (ms) |
|---|---:|---:|
| CodeGraph | 30/30, 138 / 144 | 30/30, 281 / 300 |
| TypeScript | 30/30, 154 / 160 | 30/30, 282 / 301 |
| Excalidraw | 30/30, 140 / 152 | 30/30, 396 / 446 |

All 180 changes included the dependency check. These tests use disposable copies, not the user's projects. Full tests, active-write controls, coexistence, live profile, snapshot, focus, task context and dependency checks passed. The online review found no new drift since 3f966944. No existing installation or client configuration was changed.

[Registered candidate and scorer](benchmarks/M2-candidate.json): 463f4bd, native index v16. Matched development requests produced 283/300 versus 275/300 for both references in each load and order. No lost exact answers or unstable questions. Worst upper TypeScript ratio bounds were 0.682 median and 0.608 p95. Three missed and 18 extra graph endpoints remain. The host was shared and independent development activity overlapped some indexing. These results do not meet every M5 target.

The [single-use evaluation](benchmarks/SEMANTIC.md#single-use-m2-evaluation) will use the identical scorer, binaries, compatibility request limits, two orders, loads and 30 repetitions. Report both raw source inclusion and exact located source. Require no lost exact answers, errors, unstable answers or per-cell graph precision/recall regression, and TypeScript repository median and p95 upper ratio bounds at most 0.8. Report undefined or underpowered comparisons rather than calling them wins. No withholding gate has been passed by this registration.

## Protected result at 463f4bd

The registered single-use run completed all 36,000 replies. The [report and per-order cells](benchmarks/M2.md) show why M2 stays open. Warm TypeScript timing cleared the 20% threshold, but recall failed on the TypeScript and Excalidraw snapshots. The monitor now displays each order and client load separately. Preserve the private reservation. Do not select fixes by opening the raw results.

## Independent language and companion checks (index v17)

- The [Rust and Blood compiler checks](benchmarks/LANGUAGES.md#independent-compiler-checks) caught a shadowed unit-struct call and incorrect ownership of calls inside Blood tests. Both regressions passed after the fixes. Named Blood failures and layers have separate queries. Run `sync` on older experimental Bloodgraph indexes, not on CodeGraph.
- [Seven-language controls](benchmarks/language-cells.csv) passed for all 14 tiny Bloodgraph cases. CodeGraph passed all six applicable application cases per build; the vendor controls were not indexed. Not an M4 qualification.
- The [optional companion](docs/SNAPSHOTS.md#compatibility-limits-at-index-v17) now reports tool hints, checks validation keywords against both references, tests focus rereads on a detached import and accepts unique graph path suffixes. The new hint and suffix tests failed before implementation. `make test`, coexistence, live profile, bridge, continuity, context, dependency and Rust comparisons passed. Online parity review: no new drift. One development compatibility pass remained 283/300. No repeat of the retired sample.

## After the first M2 attempt: receiver evidence

- At `9da42b9`, a new compiler-checked TypeScript fixture exposed eight missing calls. The v18 index now finds 11/11 vs 6/11 for each CodeGraph build. [Reproduction and limitations](benchmarks/SEMANTIC.md#receiver-regression-controls). No retry of the original holdout.
- `make test` passed, including nine negative controls, an alias edit and a full rebuild. The previous 300 development questions stayed at 283 exact (no change to any exact outcome). The language-cell CSV reproduced. The online upstream review found no new drift. M2 remains open.

## Second M2 corpus reserved

After `627074b`, froze [a separate source pool and question fingerprints](benchmarks/ROUND2.md): 1,033 files, 300 development and 100 protected questions. No engine had run against the new split at registration. The second sample does not erase the first failure. The original 100 remain retired.

## Second sample: development, single client

The paired run at `b12c4e1` scored 269/300 versus 260/300 on each pinned CodeGraph build, with three lost answers. After separating named default exports, tracking module-level constructions, assigning object methods their own calls and ranking implementations before mutable variables, v20 scored **292/300** versus 260/300. Callers 73/75, callees 70/75, lookup 74/75, located source 75/75. No tool errors.

One lost Vite caller still blocks qualification. Check inherited method resolution on nullable fallback receivers. The first development split stayed at 283/300, the receiver fixture passed 11/11 and `make test` passed. A limit-one MCP test caught inconsistent preselection; aligning it exposed a namespace tie regression, now covered by both checks. No load or protected result is implied.

## Second sample: inherited fallback

After `5b90cca`, v21 recovered the last lost Vite caller in the [development pass](benchmarks/ROUND2.md#development-observations). Bloodgraph scored 293/300 versus 260/300 for each reference; all 254 expected graph endpoints were returned, with seven extras. The original development set remained 283/300. The new fallback test failed before the change and passed after it, including override, shadowing, unrelated class and rebuild controls. `make test` and the separate compiler receiver regression passed. Run both paired load orders and the edit suites before considering registration.

## Upstream review after c63f4bf

[Upstream e8a53e98](docs/PARITY.md#short-sync-contention) changes sync contention, not the README or latest release. Reproduced a separate Bloodgraph issue: an existing reader and a waiting writer accepted an index upgraded by another process. Added transaction-bound version checks, a bounded CLI sync wait and quiet sync flags. Four contention tests and `make test` passed. Both pinned CodeGraph builds and Bloodgraph applied both quiet edits without output. Online inventory is current. Full rebuild detection remains different.

## 1e5d550: second development load passed; one late edit

[Two-order results and edit matrix](benchmarks/ROUND2.md#1e5d550-development-passed-freshness-failed). The matched run scored 293/300 versus 260/300 for each reference at both loads and in both orders. All 270 edits answered correctly, but a high fan-in TypeScript rename took 2,115 ms. The gate requires every one to finish in two seconds. The second sample stays sealed. The terminal monitor now shows both samples, labels the order and leaves the last block empty for incomplete bars.

## Reduce work on large edited files

A regression test showed that editing one declaration also deleted unchanged symbol rows and their search entries. Incremental JS/TS extraction now compares all symbol columns inside the write transaction and only replaces differing rows. Invalid input removes old declarations. A body-only edit no longer guarantees a symbol insert, so the rollback test now blocks the mandatory file-hash insert and verifies the previous hash.

On the same TypeScript copy, alternating additions and removals in the most imported file (16 explicit syncs per binary, ABBA order) reduced median worker wall time from 1.220 to 1.055 seconds. This diagnostic excludes the eight-client round trip. Increasing the SQLite cache was not adopted: a separate 16 MiB trial raised median peak RSS from 42 to 65 MiB.

`make test`, both reference profiles, continuity, WAL import, coexistence, dependencies, context, Rust and quiet-sync checks passed. Original development accuracy stayed at 283/300. At `1959025` the optional handoff adapter also rejects visible source replacement during either request, including an equal-size replacement with restored mtime. The second sample still needs a new full edit matrix and matched replay on the optimized binaries.

## Register 815c281 for the second M2 evaluation

[Registration](benchmarks/M2-second-candidate.json) binds the candidate, binaries, both development replays and prior commitments. Each order at one and eight clients scored 293/300 versus 260/300 on both references. Across 108,000 replies there were no exact losses, unstable scores, tool errors or graph precision/recall regressions. The largest upper timing ratios for application TypeScript were 0.373 at p50 and 0.380 at p95.

All 270 edits met the two-second limit, including 30/30 on the most imported TypeScript file (maximum 1,642.176 ms). All nine rebuild comparisons agreed. These results permit one protected evaluation after recording this registration in #26. They do not establish a pass.

## M2 verified at 815c281, registered by b300acc

The [second evaluation](benchmarks/ROUND2.md#815c281-m2-passed-on-the-second-sample) scored 95/100 versus 88/100 on withheld questions in every order and load. This time there were no lost answers or measured per-group precision or recall regressions. All timed application TypeScript groups passed. Four extra callee endpoints and one first-location miss remain. The prior failure stands.

The full suite, live context, compatibility, contention, snapshot and coexistence checks passed. Online inventory found no further upstream drift through e8a53e98. Continue with two simultaneous opt-in handoffs, reconnects and rollback against both CodeGraph pins. Do not change installations or client settings.

## M3 verified: cooperative continuity

The [combined session suite](docs/SNAPSHOTS.md#m3-verification-on-815c281) passed on the unchanged 815c281 binaries against 1.6.7 and 84428f98. Each run used two independently imported projects with the same symbol at the same path and line. Consent, isolation, refreshed source, reconnect and rollback passed with both originals still available. No existing workspace, registration or installation participated.

The upstream README and MCP handler distinguish listed tools from callable tools. The live test confirmed that both pins accept an unlisted node call by default. Bloodgraph requires explicit selection and one root per connection. Keep those restrictions. The online review found no new drift through e8a53e98. Next: score application and vendor queries separately in all seven M4 languages.

## M4: controlled seven-language queries

[Application and vendor controls](benchmarks/LANGUAGES.md#seven-language-mcp-controls-on-815c281) passed on the 815c281 binary pair: 43/43 per language and directory. Both references matched each applicable application group but not the vendor groups. These are authored graph shapes. Next check pinned third-party files both inside and outside the vendor directory before drawing conclusions about dependency coverage.

## M4: real library probes expose a JSX regression

[Six pinned libraries](benchmarks/LANGUAGES.md#real-library-development-probes) reproduce a difference that the synthetic graph missed. For six React Tabs declarations, Bloodgraph returned an arrow body without the binding. Both references returned the declaration outside vendor. An audit also caught a commented-out Rust example and corrected the Blood attribute bounds against the compiler. Keep this key separate from held-out tests. Fix the source span without changing symbol identity.

## M4 verification run, index v22

Fixed two regressions reproduced before the change: missing same-line arrow bindings in source and Blood attributes stored as signatures, hiding public visibility. The [library replay](benchmarks/LANGUAGES.md#m4-checks-on-index-v22) corrected all six JSX misses in every original layout. A fourth layout verified the CodeGraph README's vendor opt-in against both builds. At matched coverage all engines passed all applicable groups except one Rust first location on each reference.

The full suite, live Rust compiler comparison and session suite passed. The seven-language graph matrix reproduced exactly. The two development samples scored 283/300 and 293/300. Neither protected sample was rerun. Use `sync` with a disposable copy to upgrade a v21 prototype index. No CodeGraph installation changes.

## M5: measure gaps independently

The upstream review through e8a53e98 and M4 replays are recorded in [#26](https://github.com/RobLe3/bloodgraph/issues/26). The [private diagnostic](benchmarks/README.md#second-sample-development-diagnostic) separates paired requirements and historical planning lines. Do not rank unmatched workloads. Next address false outgoing edges in object literals, verify framework and embedded coordinates, and measure costs with matched opt-in vendor scope.

## M5: correct deferred calls in returned objects

The v23 worker records an anonymous arrow or function stored in an identifier-keyed object field as a method when walking a function body. Constructing the object does not run the deferred body or bind the key as a local function. A failing independent fixture now distinguishes defaults, immediate values, nested fields and an unrelated bare call. Changing the property into a direct invocation matches a full rebuild.

Single-pass development comparison: 295/300 against 260/300 on each CodeGraph build, up from 293/300 without any lost answers. Callers scored 75/75, callees 71/75, first locations 74/75 and located source 75/75. Three marked callbacks and an interface edge still count as extras. Original development remained 283/300. The full tests, session suite, Rust compiler comparison and both language matrices passed. This is not a new protected score or timing claim. A separate Next.js probe found six route nodes in each reference and none in Bloodgraph.

## M5: initial Next.js route support

The [six-route control](benchmarks/FRAMEWORKS.md) now matches both pins, including the navigation link. Blood CLI and native MCP expose handlers and destinations without adding names to the CodeGraph catalog. The worker checks project scope and manifest activation on sync and strict reads. The full tests, live session suite, route comparison, Rust comparison and M4 replays passed. The two development samples stayed at 283/300 and 295/300. Online drift review found no new delta. Upgrade a disposable Bloodgraph index with `sync` (format v24).

A new embedded-source probe found incorrect UTF-16 columns for inline scripts and missing component calls. These and the other framework routes remain open.

## M5: embedded declaration and call coordinates

[Host probes](benchmarks/FRAMEWORKS.md#embedded-source-index-v25) rose from 12/36 to 36/36, against 16/36 on each CodeGraph pin. All 72 native source reads matched. Index v25 projects first-line columns into the host and retains Razor methods. The strict upstream tuple comparison still fails in six development and eight release extension groups; see the report for the reviewed differences. Those results are separate from the authored probes.

The full tests, session suite, Rust compiler comparison and M4 replays passed. The two development samples stayed at 283/300 and 295/300. The upstream check found a new CFML change at e01c7d75. Next review prefixed tags and measure cold costs on an identical vendor manifest.

## M5: matched vendor costs and component recovery

[Cold replay at ecaf037](benchmarks/COLD.md): 60 indexes across two projects, identical paths and all 40 declarations on each. Median elapsed was 3.031 s versus 5.135 s on CodeGraph and 1.458 s versus 3.229 s on Excalidraw, using the faster reference per project. The first misses the 50% target. Different call graphs disqualify an overall win on either project. Next separate duplicate calls, unresolved references and distinct endpoint differences, and reduce cold time without dropping graph evidence.

[CFML scope](benchmarks/FRAMEWORKS.md#cfml-component-scope-index-v26) improved from 12 to 18 of 18 checks, against 14 for release and 12 for development. The build incorporates two checksum-pinned readers from e01c7d75 in its private kernel copy. Upgrade a companion index with sync (v26). Full tests, session suite, Rust compiler, M4 replays and embedded controls passed. Development replay: 283/300 and 295/300. Online drift review found no later changes. This did not execute a third complete CodeGraph build.

## M5: bounded cold extraction

For full indexes of 32 or more files, up to three parser threads hand one result each to a single writer in path order. Only new databases build the search index in bulk. Existing readers, triggers, per-file savepoints and incremental checksum checks stay in place. The three new bulk tests exercise rollback of a rejected write, malformed UTF-8, search after deletion, FTS integrity and incremental/rebuild equality.

All seven sorted graph tables matched the 6b2b3a0 worker on each of the three M1 snapshots, including the vendor opt-in. The full tests, session suite, Rust compiler comparison, both language matrices, framework probes, quiet sync and drift check passed. Development samples remained 283/300 and 295/300. A single cold smoke run improved elapsed time, but the paired replay is still required. Separately, a new barrel fixture reproduced a missing import when an unrelated nested object contains the same name.

## M5: TypeScript module exports

A failing barrel fixture confirmed that a nested member could displace a real export. Index v27 separates module names from public members in named and namespace imports. Replacing the member with an actual conflicting export correctly removes both links on sync and rebuild.

[Compiler control](benchmarks/COLD.md#call-coverage-after-indexing): gained 1,423 TypeScript import sites without losing a positive on any snapshot. Still 16,153/16,177 versus 16,172/16,177 for both peers. This does not measure precision. Verified the full tests, sessions, language and framework replays, quiet sync, Rust and online drift; both development samples held at 283/300 and 295/300. Next: isolate namespace collisions and remeasure fresh indexes.

## M5 cost replay and M6 preparation

[2bf32cf replay](benchmarks/COLD.md#replay-after-bounded-parsing-and-module-binding): 60 indexes. Both snapshots met the numeric median cost thresholds; Bloodgraph's own sampled RSS increased. Distinct call-pair differences still block a replacement claim. [Proposed support matrix](docs/SUPPORT.md): the macOS ARM64 relocation and index 26 → 27 → 26 rehearsal passed in temporary directories. No user installations changed. Platform qualification and distribution remain open.

## M5: namespace calls and a Flow regression

Index v28 distinguishes named module exports, namespace declarations and object keys. [Positive controls](benchmarks/COLD.md#namespace-and-object-scope-in-v28) reached 16,177/16,177 named-import sites and 1,617/1,617 declared-namespace sites on the TypeScript snapshot. Both peers reached 16,172 and zero respectively on those definitions. These are presence checks, not precision. The namespace sample is concentrated and endpoint differences remain.

The [full upstream fixtures](benchmarks/FRAMEWORKS.md#flow-regression-caught-on-the-full-fixture-set) exposed a Flow regression in the v26 parallel parsing change. Restored pragma routing and confirmed 118/118 JavaScript tuples against both references. Six development and eight release extension groups still differ. Run sync on an older companion index. Full tests, session suite, Rust, both language matrices, framework controls, migration and rollback from v27, quiet sync and online drift checks passed. Development samples remained 283/300 and 295/300. Next measure the Microsoft TypeScript cold workload and check the library interface against the upstream README.

## M6: first Node reader

Implemented an optional [Node 24 adapter](sdk/node/README.md) against the v28 companion database. The Blood CLI still owns ranked queries and verified source. No Node dependency enters CLI or MCP. The typed CommonJS and ESM surface covers explicit read-only opens, nodes, calls, paths, bounded impact and source. No write, watch, full context or viewer parity yet.

`make test-sdk` passed against the npm 1.6.7 and 84428f98 library entries in separate temporary homes. Selected identity, coordinates, source, two-hop results, cycle, impact and shortest path matched on five functions. Local controls verified stale-source refusal, an explicit sync, close during a pending read and linked-index refusal. This is not a full SDK qualification or a library speed comparison.

## M6: offline call viewer

The Blood CLI can export a read-only [call snapshot](docs/PARITY.md#viewer-boundary) with source omitted by default. Caller and callee navigation, keyboard filtering, source display and literal markup passed in an isolated Chromium profile. `make test`, both reference context checks, `make test-sdk` and online inventory review passed. Neither CodeGraph build offers its viewer by default. The opt-in server has features the snapshot lacks. No live viewer parity claim.

## M5: Next.js component navigation

Index v29 found [five of five intended navigation pairs](benchmarks/FRAMEWORKS.md#nextjs-component-transitions-index-v29) with no extras on a new fixture. Each peer found four with one extra. The first implementation missed an owner after an emoji. The parser reports bytes but the index uses UTF-16 columns. Fixed and covered by regression. Run sync on an older companion index.

Full tests, both live sessions, SDK, v28 migration and rollback, the two-reference navigation and sync controls and online inventory review passed. This does not qualify every router. Next check Blood calls and service contracts across namespaces against compiler output.

## M5: cross-namespace Blood calls and effects

Fixed a compiler-confirmed missed call and missing service, failure and layer relationships in index v30. [Blood compiler comparison](benchmarks/LANGUAGES.md#blood-namespace-lookup-index-v30): 15 declarations, 10 incoming calls and eight contract references matched. A second test verifies namespace shadowing, deletion and rebuild against compiler output. Sync older companion indexes before use.

`make test`, both session peers, SDK, v29 migration and rollback, Next.js probes, quiet sync and online drift review passed. The Microsoft TypeScript timing job uses the previous isolated c21ef63 build, not v30. Next exercise project-bound MCP startup outside the project directory.

## M6: editor launch from another workspace

Four [project-bound configuration previews](docs/SUPPORT.md#project-bound-mcp-launch) launched native MCP through the test harness. A fifth launch exercised the compatibility profile with fresh reads. All five selected the intended project, refused the other root and answered again. Both CodeGraph pins selected the explicit path. The Codex CLI parsed the entry in a disposable profile. No existing settings changed. Other clients have not been tested inside their own applications.

Full tests, reference sessions, SDK, distribution rehearsal, Next.js probes, sync checks and online drift review passed. The CLI now parses server options in a separate function. The self-index control checks every step in the resulting five-node path instead of only its old length.

## M5: checked callers as well as targets

The [owned-call control](benchmarks/COLD.md#owned-typescript-call-sites-index-v30) on 0645cc2 found 26,173/26,402 exact Microsoft TypeScript sites, versus 25,410 for each peer. No extra pairs were found on these selected lines; the candidate missed 229. CodeGraph and Excalidraw were exact for all three engines within this narrow subset. All 49 benchmark tests passed. Next investigate the typed namespace receivers without guessing on unrelated variables or dynamic assignments.

## M5: Microsoft TypeScript cold replay completed

[30 fresh indexes at c21ef63](benchmarks/COLD.md#microsoft-typescript-cold-replay-at-c21ef63) matched the 321-file manifest and 40 declaration checks. Median elapsed time was 2.295 s versus 88.796 s for the faster reference. CPU, sampled RSS and index size also met the cost targets. The machine was shared and call coverage differed. No replacement pass or extrapolation to later revisions.

## M5: optional TypeScript namespace values

Index v31 [recovered 60 selected caller/target pairs](benchmarks/COLD.md#optional-namespace-handles-in-v31) with no losses: 26,233/26,402. Forty-one other new records remain outside the compiler control. Development replays held at 283/300 and 295/300. Full tests, session peers, SDK, v30 migration and rollback, language and library matrices, Rust, embedded, CFML, Next.js, quiet sync and drift checks passed. Run sync after upgrading a companion index. Next inspect cross-file namespace re-exports, which account for many of the remaining differences.

## M5: namespace re-exports and lexical call targets

Index v32 reached [26,402/26,402 exact selected Microsoft TypeScript call sites](benchmarks/COLD.md#namespace-chains-and-lexical-ownership-in-v32). Each reference reached 25,410. All 16,177 named-import and 1,617 declared-namespace positives remained present. These checks overlap, and the development set informed the fixes. Another 290 new Microsoft records are outside the owned-site check. Distinct endpoint differences remain.

Full tests, reference sessions, Node SDK, compiler and language controls, Next.js, embedded and CFML probes, v31 migration and rollback and online drift review passed. Development remained 283/300 and 295/300. Sync a previous companion index. Measure the cold cost of the additional resolution work before comparing another candidate.

## M5: batched namespace resolution, still v32

[Ten alternating pairs](benchmarks/COLD.md#cost-of-namespace-resolution) cut median Microsoft TypeScript cold indexing from 2,729 to 2,278 ms versus 8b537d3. CPU fell 15.1%. All seven sorted graph tables matched on all three snapshots. This is a within-port comparison. No index migration.

Full tests, sessions, compiler and language controls, Next.js, embedded and CFML probes, SDK, migration and rollback and upstream inventory checks passed. Development remained 283/300 and 295/300. The broader upstream fixture comparison still flags six groups against development and eight against release, with 16/202 incomplete files. Next measure calls involving methods and function-valued bindings separately.

## M6: context in the optional Node reader

The [adapter](sdk/node/README.md) now supports the upstream README's asynchronous buildContext example. The strict TypeScript check and the five-function comparison passed for Bloodgraph and both CodeGraph libraries. Checks cover the selected entry, call target, source span, task description, no-code result and Markdown output. Bloodgraph also rejected stale source, unsupported options and reads completed after close. The adapter is still read-only; these checks do not establish full context or lifecycle parity.

## M5: new compiler control exposes a replacement gap

Fresh comparisons at 5ca70c9 [score 12,531 additional lines](benchmarks/COLD.md#calls-involving-methods-and-function-valued-bindings) involving class methods or function-valued bindings. All five cells trail both CodeGraph pins. The Microsoft TypeScript result is 2,298/3,066 versus 2,784. The earlier function-only sample did not cover these calls. Next resolve qualified annotations and check for losses on both controls.

## M5: qualified method receivers, default exports and caller ranking

Index v33 [recovers 377 selected lines](benchmarks/COLD.md#qualified-receivers-and-default-exports-in-v33) across five cells without a selected loss. It needs at least 852 more exact answers across those cells to reach the half-error thresholds, including 365 on Microsoft TypeScript. All five are still behind CodeGraph. Rebuild previous companion indexes with sync.

Direct calls now precede callback-only neighbors on bounded pages. The first development set rose from 283 to 284/300. The second fell from 295 to 294/300 versus 260 for each peer. The extra result is a real call to an interface member, but the key expects concrete bodies. Keep the failed score. Next separate interface contracts from implementation evidence without dropping useful navigation. No protected sample was reused.

Full tests, reference sessions, Node SDK, migration and rollback, language and library checks, Next.js, embedded and CFML controls and online drift review passed. The compiler receiver fixture scored 11/11 versus 6/11 for each peer. The broader fixture comparison still flags six development groups and eight release groups.

## Cutover estimate, 30 December 2026

**Keep CodeGraph as the default.** Side-by-side evaluation is possible now, with separate storage and clients. Four verified gates are not two-thirds of the effort. The following ranges assume one focused engineering effort, access to the required test machines and no major compiler or upstream changes. They are planning estimates, not measured throughput or a release commitment.

| Decision | Estimated effort from now | Evidence needed |
|---|---|---|
| Evaluate a limited macOS ARM64 CLI/MCP switch | 2–4 focused weeks | Close priority receiver and paging gaps, freeze new unseen tasks and replay paired latency, accuracy, edits, session coexistence and rollback on the same candidate. |
| Evaluate v1 across the proposed platform matrix | 3–6+ months, including the pilot | Meet M5 per workload, cover remaining language and framework behavior, complete CLI, SDK, viewer and client integrations, and verify reproducible builds and lifecycle tests on native runners. |

Re-estimate after the next full comparison. Additional elapsed time for unavailable platforms and final owner approval is unknown. A trial does not waive any release gate or authorize switching.

## M5: compiler-guided receiver resolution

Index v34 [recovered 328 selected method and binding lines](benchmarks/RECEIVERS.md), with no selected losses. Commander reached 188/188 versus 185 for each reference. The other four groups still need 525 additional exact answers to reach their respective floors. A new diagnostic traces 60 TSX failures to differing line anchors with matching files and names. Check source spans next. The cold Microsoft TypeScript median rose 2.0% versus 8dd47f3; the interval includes equality.

After changing a CommonJS export, an incremental test caught a stale edge. Both incremental shortcuts now include these dependencies. Sync an older companion index. Full tests, live reference sessions, language and library controls, Next.js, embedded and CFML probes, SDK, contention, migration and rollback passed. Development remained 284/300 and 294/300. The interface mismatch remains open. Reviewed [upstream writer recovery](docs/PARITY.md#busy-windows-writer-records) after the strict check detected drift. The rerun passed. Windows behavior is unverified.

## M5: multiline function bindings and compiler diagnostics

Index v35 [corrects 61 declaration locations](benchmarks/RECEIVERS.md#multiline-bindings-v35). Fresh Excalidraw TSX scored 1,120/1,121 versus 1,061 for each pin. TS reached 3,034/3,116. No selected losses. The change moved 17 position-based IDs. Sync only the companion and reselect moved declarations before handing off focus.

Two of five method floors now pass. The other three require at least 493 additional exact answers. The [compiler breakdown](benchmarks/receiver-types-v35.csv) identifies 169 misses involving call-initialized variables and 68 involving outer parameters with named types. Next test factory return types and captured parameters without inferring from bare names. The interface mismatch remains open.

Full tests, reference sessions, library and language checks, Rust, Next.js, CFML, embedded, SDK, contention, migration and rollback and strict upstream review passed. Development remained 284/300 and 294/300. No protected replay, approval or switch.

## M5: typed factories and nested blocks

Index v36 [recovered 106 more method answers](benchmarks/RECEIVERS.md#factory-results-and-nested-blocks-v36) without a selected loss. Two of five floors pass. Microsoft TS now leads both references by five but still needs 136 answers. Across the three failing groups the minimum remaining gain is 387. Investigate the 133 additional call facts outside this control and the **2.4% cold wall and 2.3% CPU regressions** before claiming a speed win.

Full tests, reference sessions, seven-language and library probes, embedded, CFML, Rust, Next.js, SDK, contention, index migration, rollback and upstream checks passed. The two development sets stayed at 284/300 and 294/300. The interface mismatch is open. Do not retry protected samples. No installation or session change.

## M5: all 35 upstream language rows

[Index v37](benchmarks/DEPTH.md) found 211/211 inputs but still differed in 31 languages. The new basic controls improved from 27/35 to 35/35 against 33/35 for each peer. The harder dispatch sample scored **3/18 vs 15/18**. Do not switch. Prioritize false targets, Dart scope, Pascal implicit calls, ArkTS components and receiver typing.

Full tests and reference sessions passed, as did the SDK, migration and rollback checks, language, library, Rust, Next.js, embedded, CFML and contention probes. Development stayed at 284/300 and 294/300. The five compiler-selected groups retained their v36 scores. Fresh CodeGraph and Microsoft replays confirmed v36 against both pins. Upstream review found no new drift beyond 87016908. M5 and M6 stay open.

## M5: dispatch follow-up

Index v38 improved the [nine-language dispatch set](benchmarks/DEPTH.md#receiver-follow-up-v38) from 3/18 to **12/18** vs 15/18 on both references. No selected losses. The six remaining cases are Rust (3), Java (2) and Go (1). The simple controls stayed 35/35. Differences remain in 31/35 upstream language rows. Verified 16 pinned source texts in a fresh cache and again offline. No new runtime requirement.

Full tests including 55 benchmark tests, both session references, SDK, migration and rollback, language and library controls, Rust, Next.js, CFML, embedded, contention and upstream checks passed. The two development sets stayed 284/300 and 294/300. The TypeScript and JavaScript controls were unchanged. No protected replay. The cold regression, 387 missing answers to the method floors, broader language qualification and M6 remain open. Keep CodeGraph as the default.

## M5: typed dispatch and compiler checks

Index v39 reached [18/18 advanced controls](benchmarks/DEPTH.md#typed-dispatch-v39) vs 15/18 on each pin. Compiler outputs agreed on the six new targets. Simple controls stayed 35/35 vs 33/35. The broader graph comparison did not change: 31/35 language rows still differ.

Full tests, reference sessions, Rust, language and library probes, embedded, CFML, Next.js, contention, SDK and v38 migration/rollback checks passed. The two development sets stayed at 284/300 and 294/300. Named bindings stayed 33,359/33,359. The method controls still need 136 Microsoft TS, 180 CodeGraph TS and 71 Excalidraw TS answers. No retired holdout was replayed.

The online check flagged [a new upstream daemon fix](docs/PARITY.md#slow-daemon-handshakes). Reviewed the change and tests, then reran the strict check successfully. Neither pin moved. Cold indexing, independent evaluation, broader parity and M6 remain open. Keep CodeGraph installed and active.

## M5: cold export lookup

[Ten alternating Microsoft TS pairs](benchmarks/RECEIVERS.md#cold-export-lookup-v39) showed 4.4% less median elapsed time and 3.3% less CPU vs 13e39de. All seven canonical tables matched across 1,444 input files. Compared directly with v35, timing intervals include equality and storage rose 0.28% with 177 more call rows. Do not count this as a CodeGraph speed win. Rejected a separate index experiment that raised sampled RSS by about 11%.

Full tests, reference sessions, distribution, strict drift and development replays passed without score changes. Dispatch stayed 18/18, basic links 35/35. M5 and M6 remain open.

## M5: nullable and structural TypeScript receivers

Index v40 added [79 exact answers](benchmarks/RECEIVERS.md#interface-fields-and-nullable-receivers-v40) with no selected losses. Still needed: 113 Microsoft TS, 131 CodeGraph TS and 64 Excalidraw TS. TSX and vendor JS stayed above their floors. Of 306 changed call tuples, all additions, 217 target matches came from single-call lines and 89 from lines with multiple calls. These checks do not qualify whole-project accuracy.

Full tests, both session references, distribution migration and rollback from v39, strict drift and the surrounding language, SDK and framework checks passed. The two development sets stayed 284/300 and 294/300. The benchmark suite now has 56 tests. Both holdouts remain retired.

Fresh indexes for both pinned CodeGraph builds and Bloodgraph reproduced all 15 method rows across 1,233 files. The raw comparison differed only in engine ordering.

## M5: local declarations and type references

Index v41 recovered [134 directed pairs per reference](benchmarks/DEPTH.md#local-relationships-v41) across ten language groups. No existing pair was lost. An early patch falsely treated an unnamed Dart extension as a declaration of Map. The corrected build requires declaration evidence and passes the new negative control. The new worklist still shows 335/334 peer-only calls, 58 candidate-only calls, 617 other peer-only links and three other candidate-only links. Warnings remain on 17 files despite matching declaration tuples. Do not copy cross-language name collisions.

Full tests including 58 benchmark tests after the diagnostics follow-up, both reference sessions, distribution migration/rollback from v40, upstream and language checks passed. Method scores, named bindings, both development replays and 35/35 and 18/18 controls stayed unchanged. [Cold Microsoft TS medians](benchmarks/RECEIVERS.md#cold-check-after-v40-and-v41) rose 0.30% elapsed and 0.39% CPU vs 53f4f47; all four intervals include equality. Real-world language depth, competitive timing and release qualification are still open.

## Portable checks and live edit regression

[Portable CI](https://github.com/RobLe3/bloodgraph/actions/runs/52812889620) passed on 5f2f19c. Its scope is [source-only controls](docs/SUPPORT.md#continuous-integration-scope), not a Linux product build. The monitor now shows the five development method floors separately from milestone counts. Missing, duplicate or wrong-sized cells cannot earn a pass.

[Strict edit replay on eaa606a](benchmarks/EDITS.md) failed: 29/30 dense Microsoft TS edits within two seconds with eight clients. One correct answer took 2,031 ms. The other eight cells met every deadline. All 270 answers, all live controls and nine rebuilds were correct. Preserve this failure independently of subsequent runs.

## M5: measuring the cost of freshness

Added [paired writer and live-client checks](benchmarks/EDITS.md). Rejected larger writer caches: the 16 MiB experiment met all 270 deadlines but increased sampled sync RSS by 59%. Sorting only integer keys in the resolver did not establish a speedup and still missed a Microsoft TypeScript deadline at 2,042 ms. Kept the regression test for duplicate binding paths versus ambiguous targets. Neither prototype changes the shipped query or cache settings.

A new two-writer test exposed readers waiting for a second writer even after a peer commit. Fast polling fixed the wait and passed 270/270 with all nine rebuilds equal. A separate alternating comparison found 13–19% more CPU on high fan-in Microsoft edits, so the 15 ms approach is not a release fix. Keep the failed results. These comparisons are between Bloodgraph builds, not head-to-head CodeGraph scores.

## M5 and M6: verified reads and command help

A CPU profile placed most of the excess in clients rescanning together, not waiting on SQLite. [ADR 051](docs/adr/051.md) combines peer-commit detection with bounded reads and a reusable scan buffer. [Paired Microsoft TypeScript changes](benchmarks/EDITS.md#cpu-profile) took 9.1–11.0% less median elapsed time than eaa606a. Both sides passed 30/30. CPU medians ranged from −1.7% to +2.2% with all intervals including equality. Smaller regressions remain possible. No competitive speed claim.

[Blood-native command help](docs/PARITY.md#command-help-without-a-workspace) works without a worker, index or Node. Seven help forms passed on the candidate and both pins in disposable projects. The CLI still lacks nine upstream command names. The current build matched all seven canonical tables across 1,444 input files against eaa606a. Dispatch, basic languages, method scores and named bindings were unchanged. The full local suite includes ten worker tests, ten native Blood tests across two packages and 61 benchmark tests.

Both reference session suites, SDK, distribution migration and rollback from v40, upstream drift, language and framework checks passed. The two development replays stayed at 284/300 and 294/300, the latter versus 260/300 on each pin. No retired holdout was used. The complete nine-cell edit run and cold indexing on the combined build are separate checks. M5 and M6 remain open. No cutover.

## 4797dd1: combined verification

[All nine edit cells](benchmarks/EDITS.md#combined-build-4797dd1) passed 30/30 with no stale answers, 270/270 total and all nine rebuilds equal. Worst edit 1,725 ms. [Portable CI](https://github.com/RobLe3/bloodgraph/actions/runs/52817957065) passed. Ten alternating Microsoft TS cold pairs did not establish a timing or RSS change. The 28 KiB median index increase led to a reproducible insertion-order failure in a 24-file namespace control. The graph contents matched; physical storage still matters.

## M5: stabilize namespace edge order

Ordering namespace writes made the [ten Microsoft index sizes](benchmarks/EDITS.md#repeating-namespace-inserts) identical versus a 64 KiB spread on 4797dd1. All canonical tables matched across 1,444 input files. The namespace regression and full local suite passed, including 63 benchmark tests. No method, binding or dispatch change. CPU and elapsed intervals include equality. The candidate had a worse elapsed maximum (3,140 vs 2,475 ms), cause unresolved. Report ranges separately from intervals.

## M5: typed defaults and renamed object bindings

Index v42 gained [19 exact method answers](benchmarks/RECEIVERS.md#object-parameters-and-typed-defaults-v42) with no selected extras or losses. Still needed: 106 Microsoft TS, 129 CodeGraph TS and 54 Excalidraw TS. TSX and vendor JS stayed above target. The five floors apply separately. No call tuple was lost across the three snapshots. Eight initially unnamed compiler destinations were arrow initializers of declared class fields. Fixed only the diagnostic and preserved both reports. Fourteen of 57 additions matched one of several calls on a line and remain less conclusive.

Local tests, both reference sessions, distribution migration and rollback from v41, SDK, upstream, framework and language checks passed. The two development replays stayed at 284/300 and 294/300. All 33,359 named binding sites, 18/18 advanced dispatch and 35/35 basic controls stayed exact. The language corpus still has 17 diagnostics. Do not assign v41 timing or edit results to v42.

Fresh indexes of all 1,233 files on both pinned CodeGraph builds and Bloodgraph matched all 15 retained method rows. This used the development selector, not either retired holdout.

## a4413e4: measured cold indexing, not equivalent work yet

[Sixty fresh indexes](benchmarks/COLD.md) on two snapshots, ten per engine per repository, included the same source files and vendor policy. Against the faster median on each snapshot, Bloodgraph took 1,814 vs 4,857 ms on CodeGraph and 767 vs 2,998 ms on Excalidraw. CPU, sampled RSS and storage were also lower. The candidate recorded 1,192 and 5,979 fewer call rows respectively. Row counts do not measure correctness. Do not credit speed or storage as equivalent until those differences are explained. Microsoft TypeScript needs a separate cold run. The new reporter retains trial order and maxima without exporting local paths.

[Strict edits](benchmarks/EDITS.md#a4413e4-v42-edit-replay): 30/30 within two seconds in each of nine workloads, 270/270 overall. All nine dense rebuild comparisons matched. Worst edit 1,643 ms. [Interrupted writer](docs/SUPPORT.md#interrupted-writer-rehearsal): 3/3 temporary indexes recovered, a connected MCP reader refused stale source and returned the new source after sync. These results do not qualify an installer or a live cutover.

## M5: captured TypeScript receivers

[ADR 052](docs/adr/052.md) separates typed locals and captured contracts from runtime construction. The first attempt improved all three TS rows but removed ten other compiler-supported call tuples. After repairing callback shadowing and complex defaults, [index v43](benchmarks/RECEIVERS.md#typed-locals-and-captured-parameters-v43) retained all v42 tuples and gained 794. The compiler matched 506 on single-call lines. The other 288 matched one of several calls. Do not treat those as unique confirmations.

[Site-by-site replay](benchmarks/preservation-v43.csv): 67 more exact method answers with no losses or new competing targets. All 33,359 named binding controls stayed exact. Still needed separately: 75 Microsoft TS, 96 CodeGraph TS and 51 Excalidraw TS. TSX and vendor JS stayed above target. Tests cover a contract, a shadowing class parameter, an explicitly typed local constructed from that class and an unknown receiver. No protected data or runtime compiler dependency.

Fresh indexes on both pins and the candidate reproduced all 15 method rows. The local suite passed, including 55 contracts, the interrupted-writer cases, both reference sessions, the SDK and migration and rollback from v42. Development replays scored 284/300 and 294/300. The second scored 260/300 on both pins. The strict upstream inventory still reports head 8713ef8 without changing either reference. All 18 dispatch and 35 basic controls stayed exact. The language corpus still reports 17 diagnostics. Do not assign v42 edit timing to v43.

[Ten matched Microsoft TS pairs](benchmarks/cost-v42-v43.csv) showed **+1.44% wall and +1.54% CPU** against v42. Index size rose 256 KiB. Investigate both latency and storage, including the one-row difference between added rows and distinct tuples.

## 5883c8e: strict edits and receiver costs

[All nine edit cells](benchmarks/EDITS.md#5883c8e-lexical-capture-replay) passed 30/30. All nine dense rebuild comparisons matched. Worst edit 1,649 ms. Two identical calls in one line of Microsoft's scanner explain the extra row versus unique tuples. Keep both.

Profiling found 10,776 potential static lookups for 46 actual static edges. [ADR 053](docs/adr/053.md) skips impossible queries and reuses typed destinations within one resolution transaction. [Ten paired Microsoft cold indexes](benchmarks/RECEIVERS.md#profiling-typed-and-static-receivers) now take 1.27% less elapsed time and 0.54% less CPU than v42 with 627 more call rows. The 256 KiB storage increase remains. Neither CodeGraph comparison nor a release pass.

[Same-graph comparison](benchmarks/cost-v43-targets.csv) vs 5883c8e: 3.11% less elapsed and 2.21% less CPU for cold Microsoft indexing. Sampled RSS rose 1.11% at the median with the interval crossing equality. Index sizes matched. The new [equivalence runner](benchmarks/graph_equivalence.py) confirmed all seven graph tables including repeated rows across 1,444 files, not just totals.

The optimized pair passed local tests, both reference sessions, SDK, distribution upgrade and rollback from v42, strict online drift and both development replays (284/300 and 294/300). All 270 edits met their deadlines with nine dense rebuilds equal. Worst edit 1,646 ms. Excalidraw linked medians rose on both client counts in the non-interleaved replay. They need a matched check, not an assumption of timing noise.

## ff90e3c: language differences under controlled renames

[Six of 26 foreign call pairs per reference](benchmarks/DEPTH.md#six-foreign-name-collisions-v43) disappeared when only unrelated target names changed. Both peers also switched a Kotlin call from Scala to the local Kotlin helper. Bloodgraph kept the local target. All 18 indexes retained the same-file positive control. Keep the original v41 matrix counts. No exemption for the other 20 foreign calls. [Full edit results](benchmarks/edits-ff90e3c.csv).

## ff90e3c: matched linked edits

[All six linked cells](benchmarks/EDITS.md#alternating-linked-edits-5883c8e-vs-ff90e3c) passed 30/30 per build. No paired interval established a median slowdown. Repeating three cells with higher maxima added 90/90 successful pairs. The Excalidraw eight-client addition maximum was still higher for CPU, and the wall maximum changed direction. More independent tail samples are needed. Both builds are Bloodgraph; this is not a CodeGraph watcher comparison.

## M5: sibling defaults and overload diagnostics

[Version 44](benchmarks/RECEIVERS.md#sibling-defaults-and-overload-diagnostics-v44) gained six exact Microsoft TS and eleven Excalidraw TS answers. The [site check](benchmarks/preservation-v44.csv) found no losses or new competing targets. All 15 method rows reproduced on fresh indexes. No call tuple was removed. Two added calls in the Microsoft snapshot point to the unique body of an overloaded function, not the selected signature. Both discrepancies remain in the original diagnostic. The separate body report is explanatory only.

Local tests passed, including 57 contracts, 69 benchmark checks, both reference sessions, v43 rollback, SDK, strict upstream checks and the separate compiler test. Both development replays stayed at 284/300 and 294/300. The 35 basic and 18 dispatch controls stayed exact; the 17 matrix diagnostics remain. Sync a previous Bloodgraph index before reading it with the v44 pair. Do not modify CodeGraph indexes or sessions.

## Nested generic receivers, v45

[Seven more exact answers](benchmarks/RECEIVERS.md#nested-generic-arguments-v45) on CodeGraph TypeScript. All seven additions matched the compiler; no call tuples disappeared. No previously exact answer was lost on either development replay. All 15 method rows reproduced on fresh indexes. The 35 simple, 18 dispatch and 211-file comparison rows were unchanged, including 17 diagnostics. Still 198 answers short across three separate floors.

An initial SDK test correctly rejected v45 because the optional Node adapter still expected v44. Updated its version and guide, added a [portable version check](tests/test_index_format.py), and reran the SDK, migration and rollback checks successfully. Local checks included 59 contracts, 72 benchmark tests, isolated sessions with both peers and strict upstream review. The [v44 MCP checks](docs/PARITY.md#mcp-recursion-evidence) still passed. For an older Bloodgraph index, use the matching pair or sync with both new binaries. Never sync or upgrade an existing CodeGraph installation as part of these tests.

## Automatic writer and upstream review

The ninth Microsoft rename on 9116dbb failed at 3,143 ms. [Follow-up](benchmarks/EDITS.md#keep-the-automatic-writer-through-verification): all 30 alternating pairs were correct and on time. The previous binary's write-ahead log reached 720 MB. The new build peaked at 27 MB in post-edit samples and ended at zero. The [connection lifetime change](docs/adr/055.md) reduced median CPU 5.3–5.9% across the three actions. That does not prove the initial outlier was entirely due to log growth. Recheck all nine workloads, longer runs and pinned readers.

The strict drift check caught [b3f49981](docs/PARITY.md#reused-writer-identifiers). Reviewed lock ownership changes, changelog and tests. The new synthetic preservation check and both pinned quiet-sync runs passed. No README or latest release change. Kept benchmark pins unchanged. No claim about executing the newer revision.
