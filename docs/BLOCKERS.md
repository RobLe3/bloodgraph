# Local production blocker register

[Release tracker #26](https://github.com/RobLe3/bloodgraph/issues/26) remains open. The read-only review on 2027-01-01 found 14 open children and one closed (#39). Only [verified development checkpoint pushes](../GOAL.md#make-each-verified-format-available-for-benchmarking) are authorized. Do not change remote issues. The IDs below are local drafts, not GitHub numbers. Check for duplicates and use the [production gap template](../.github/ISSUE_TEMPLATE/production-gap.md) after authorization. Keep CodeGraph primary. Do not start a live pilot on the strength of these diagnostics.

## JVM-INTEROP

**Open · #29 / #31 · macOS ARM64, 70fba5e, format 147.**
Run [the mixed JVM control](../benchmarks/DEPTH.md#mixed-language-site-review)
with the pinned JARs. Bloodgraph indexes the files and destinations but
misses all four verified edges in both layouts. Missing callers can hide
an actual Scala dependency. Both references find four but add two invalid
implementations when damaged examples are present.

[ADR 153](adr/153.md) resolves objects within one language. The JVM join
requires identical language keys. Removing that restriction would not
prove receiver identity, package visibility or whether a Java interface
is an annotation. Add explicit JVM interop facts for proven compatible
declarations and receivers. Do not use global name matching.

Require 4/4 exact edges and zero extras in each layout, reject wrong
packages and shadowed or duplicate owners, preserve same-language
bindings, and match fresh graphs after changes, removal and restoration.
Keep the separate 211-file collision guard. Build source sets and other
JVM interop forms still need evidence.

**Format 148:** [Both JVM controls](../benchmarks/DEPTH.md#jvm-interop-control)
now pass 4/4, with zero extras. The package and same-directory checks
are deliberately narrow. Typed imports across source sets, general
overloads and interop beyond this shape remain unqualified.

## INDEX-WINDOW · performance follow-up · #41

The [local cold-index comparison](../benchmarks/VEINS.md#bounded-parser-window)
showed higher peak RSS in 7/8 Excalidraw pairs. Extra queued buffers
are bounded, but this test does not isolate allocator effects. Preserve
the controls and measure a smaller window before claiming a memory win.
Do not treat faster indexing as evidence for edit latency or SDK queries.

## CPP-CTOR · missing constructor calls · #29

The Linux format 146 review reported missing constructors. On macOS
ARM64, run the [constructor checks](../benchmarks/DEPTH.md#cpp-constructor-bodies)
with 146 revision 8 and 147. The former found 0/11 body targets on the
local fixture. A class reference or a declaration cannot tell a caller
which overload it depends on. Syntax alone also confused a macro and a
free function with constructors in the first attempted fix.

Format 147 requires a unique visible matching body and rejects those
collisions. All 11 local and 19 review targets matched Clang, with no
constructor edges in the abstention fixture. Keep this control and
require exact site counts, no extra targets and rebuild equivalence for
future extensions. Cross-file definitions, conversions and complex
templates remain open. Empty results cannot establish non-use.

## KERNEL-PIN · build evidence · #35

The first format 146 scheduling diagnostics on macOS ARM64 reused
a generated kernel from a different revision. Running Cargo directly
bypassed regeneration. Internal graph agreement masked a difference
of 13 CodeGraph call rows versus 077120c. [Corrected evidence](../benchmarks/VEINS.md#verified-worker-comparison-on-macos-arm64)
rejects those results and the unconditional queue change. Require a
fresh build, input stamp and reference-worker graph comparison. The
new preflight checks inputs, not arbitrary generated-file changes or
the origin of an executable. Retain the old measurements as ineligible.

## Closure candidate: #27

[Results and reproduction](../benchmarks/EDITS.md#format-146-recovery-and-load-replay)
supersede the #27 row below. Local draft for #27 and #26, not posted:

> At 077120c on macOS ARM64, 270/270 standard edits met the deadline
> with 9/9 matching rebuilds. Two maximum-load passes and the separate
> staggered run each passed 30/30 with 3/3 matching rebuilds and no
> disconnected readers. The slowest edit took 1,910.579 ms. Three writer
> interruptions recovered automatically with eight connected clients per
> case. All 7,200 subsequent responses matched. Keep #41 for slower tails
> and #28 for actual daily-use qualification. Repeat on the exact candidate.

## PASCAL-FOLD · #32 local draft

At 077120c on macOS ARM64, [diagnostic recovery](../benchmarks/DEPTH.md#format-146-diagnostic-recovery)
found no function declaration for `Folding` at line 98 of
`preparse-pascal.pas`. A warning survives. Earlier mixed Delphi syntax
and conditional directives precede or split the body. The responsible
construct is not yet isolated. Navigation can miss this declaration.
Reduce the file and verify both branches against compiler evidence before
changing extraction. Require the exact declaration, no fabricated siblings,
preserved warnings for genuine damage and edit/rebuild equivalence. The
passing field rename does not meet that requirement. Six absent recovery
probes in the harness are now covered. Keep #32 open.

## Closure review

Read-only review of all 15 open GitHub issues on 2027-01-02 at
[64f93da](https://github.com/RobLe3/bloodgraph/commit/64f93da44cdf1cd5aca8879fe17881326622ad51).
None met its full exit criteria. The linked reports refer to different
builds. Do not combine passes into a single release qualification.

| Issue | What prevents closure |
|---|---|
| #26 | M5 and M6 open. No authorized release or published-install check. |
| #27 | [Two maximum-load runs and staggered overlap](../benchmarks/EDITS.md#uninstrumented-freshness-replay) passed on format 70. Recheck current overlap, sustained readers and interrupted writes together with the standard matrix. |
| #28 | [Pilot](DAILY.md) not authorized beyond the disposable public copy. |
| #29 | [Call completeness](REVIEW-2027-01-01.md) still lacks a full endpoint and multiplicity reconciliation. |
| #30 | [Development controls](../benchmarks/RECEIVERS.md) clear floors, not every residual. |
| #31 | Strict review rerun on [146](../benchmarks/depth-v146.csv): 696/686 unresolved vs the title's 986/976, plus six unsupported per pin. |
| #32 | The same matrix counts 25 files with diagnostics per comparison, not the original 16. Reconcile files individually and check damage, repair and rebuild. This is not a count of confirmed defects. |
| #33 | [CLI parity](PARITY.md) lacks all 26 behavioral contracts or approved exceptions. |
| #34 | SDK opens do not qualify watcher, editor, viewer and full MCP behavior. |
| #35 | [Direct reads](../benchmarks/SDK.md#format-146-macos-identity) remain slower. Coverage and matched resource gates still open. |
| #36 | [Distribution targets](SUPPORT.md): 0/6 independently qualified. |
| #37 | No fresh independent evaluation of a frozen release pair. |
| #38 | Conditional uses are retained, but forwarding, changing defaults and conditional destinations are not qualified. This is not closed #39. |
| #40 | Repeated the [Shopify probe](PARITY.md#shopify-status-drift) with a readable marker: two Liquid files indexed, both theme JSON files skipped, zero warnings. Need section edges and marker-loss recovery. |
| #41 | [Linked-edit tails](../benchmarks/EDITS.md) still require attribution across all three projects and both reader counts. |

Replayed [default callbacks](../benchmarks/RECEIVERS.md#defaulted-callbacks-v57)
against both pins: 16/16 direct controls per engine, 8/8 conditional sites
retained by Bloodgraph. The #39 shadowing test passed. Leave #39 closed.
Local evidence: `.build/context146/issues/` and `.build/context146/recheck/`.

## CONTEXT-COST · P1 · #35

At 64f93da on macOS ARM64, each JSON context built unused Markdown.
[Reproduction, results and adverse cases](../benchmarks/CONTEXT.md).
The split saves renderer CPU but does not establish a CLI win. Keep
the byte-for-byte control and isolate process costs, especially no-code
JSON, before claiming the elapsed and resource thresholds.

## SDK-NEIGHBORS · P1 · #35

At 9663158, macOS ARM64, 648 declarations crossed the adapter for
49 outgoing nodes. [Reproduction and results](../benchmarks/SDK.md#format-146-dense-neighbors).
Revision 5 filters visited targets before hydration on converging
frontiers. Require identical steps, visibility and ordering, no worse
tails and half the best eligible latency and CPU. Dense walks improved
internally; short chains and direct callers still lose. Check comparable
metadata, high fan-out memory and multi-reader tails before closing.

## Independent Linux review — 2027-01-01

[Issue drafts, reproductions and acceptance tests](REVIEW-2027-01-01.md). Reported Linux evidence is for ed33c1b, not the current macOS build. No remote issues changed.

| Priority · draft | Related | Next decision |
|---|---|---|
| P0 [PY-IMPORT](REVIEW-2027-01-01.md#p0-py-import--python-imports-lose-caller-and-callee-edges) | #29, #31 | Format 69 passed the [review replay](../benchmarks/PYTHON.md); broader package and runtime dispatch coverage is open. |
| P0 [EMPTY-CALLERS](REVIEW-2027-01-01.md#p0-empty-callers--distinguish-no-recorded-callers-from-proven-non-use) | #28, #29, #34 | Format 75: [unresolved import counts](../benchmarks/PYTHON.md#empty-caller-diagnostics), live clients and failed-publication rollback passed. Check agent behavior before pilot. |
| P0 [January follow-ups](REVIEW-2027-01-01.md#second-handoff-local-production-issues) · #29, #31 | Format 74: 17 missing imported pairs on 683 CPython files, two dynamic local misses, four pairs not replayable. | Verify wildcard masks, rebinding, new rows and the [four remaining external probes](../benchmarks/AGENT-REVIEW.md#ruby-relative-loads). |
| P0 [PY-QUAL and PKG-LINK](REVIEW-2027-01-01.md#package-handoff-and-qualified-python-calls) · #29, #31 | [Format 80](../benchmarks/AGENT-REVIEW.md#python-targets): 331/331 bare, 690/691 qualified calls on matched files. | Review indirect mutations and conditional providers. [Format 83](../benchmarks/AGENT-REVIEW.md#external-linkage) passes both layouts; verify real headers, build boundaries and transitive loads. |
| P1 [PY-COST](../benchmarks/AGENT-REVIEW.md#cold-index-diagnostic) · #41 | Python cold indexing took 2.27× format-68 elapsed on the larger subset. | [Lazy placement](../benchmarks/AGENT-REVIEW.md#avoid-unrelated-parent-lookups-format-74) reduced median elapsed 39.1% vs 4cdb9e8. CPU rose slightly in [six follow-up pairs](../benchmarks/python-scope-v77.csv). Isolate the summary cost before attribution. |
| P0 [RUST-ALIAS](REVIEW-2027-01-01.md#rust-child-and-rust-alias--29-31) · #29, #31 | Format 77 matches all four direct calls in the MIR fixture. | Keep nested imports, alias chains and configuration handling open. |
| P0 [PY-SCOPE](../benchmarks/PYTHON.md#python-scope-ownership) · #29, #31 | fdefc13: 1/9 expected calls plus three false targets. Comprehension variables escaped and writes affected the wrong scope. | Format 72 recovered 9/9 with no extras and three matching rebuilds. Keep callback ordering, dynamic rebinding and broader package checks open. |
| P0 [PY-NS](../benchmarks/PYTHON.md#single-root-namespace-packages) | #29, #31 | Format 70 missed 5/5 explicit namespace calls. Format 71 recovered all five and passed four sync/rebuild transitions. Additional roots and dynamic path changes remain open. |
| P0 [PY-REF](../benchmarks/PYTHON.md#failures-and-remaining-work) | #29, #31 | [Format 70](../benchmarks/PYTHON.md#value-references-and-syntax-recovery) recovered four exact references per pin without adding calls. Check broader receiver and scope cases. |
| P1 [PY-PARSE](../benchmarks/PYTHON.md#failures-and-remaining-work) | #31 | Format 70 warns on all three known damaged trees. Repair and rollback passed. An unfinished import can still hide a following declaration. |
| P1 [SDK-CHURN](../benchmarks/SDK.md#format-71-disjoint-endpoints) · #34, #35 | abde31a retained 55 rows even on disjoint reads, adding 5–6% vs 7478e2e. | Selective admission improved both orders. Require no lost or stale rows and no repeatable penalty on cold, disjoint or overlapping streams. Cold cost and order-sensitive results remain open. |
| P1 [SDK-IDS](../benchmarks/SDK.md#format-71-id-reads) · #34, #35 | 9056529 lacked the batch method offered by both pins. Per-ID calls repeat validation and can span commits. | [ADR 101](adr/101.md) adds one checked snapshot. Lifecycle, owner loss, duplicate/missing IDs, chunking and both peers tested. Require 2× warm performance without stale results; all 12 cells still red after [bounded page reuse](../benchmarks/SDK.md#format-71-page-reuse). Measure reader RSS, cache churn and validation costs separately. |
| P1 [SDK-WARM](REVIEW-2027-01-01.md#p1-sdk-warm--explain-the-linux-sdk-losses-by-operation) | #34, #35 | Profile the archived hot-ID and sweep-ID losses. Keep separate from SDK-TAIL and initialization. |
| P1 [GRAPH-COVERAGE](REVIEW-2027-01-01.md#p1-graph-coverage--reconcile-fewer-call-rows-before-crediting-speed) | #29, #31, #35, #37 | Reconcile the reported 11.6% row difference. Do not equate it with a recall deficit or a speed advantage. |

The [format-68 maximum-load failure](../benchmarks/EDITS.md#maximum-load-failed-on-format-68) stays under #27. The [format-70 development pair](../benchmarks/EDITS.md#uninstrumented-freshness-replay) passed the standard matrix, two maximum-load runs and staggered overlap. Sustained load and release builds remain unverified. Linked tail losses remain under #41. Neither is a Linux rebenchmark result.

## Local issue drafts

These findings concern macOS ARM64 and the pinned language kit on Node 24.20.0. The evidence links contain the reproductions, sample sizes and failed attempts.

| Draft and parent | Expected vs observed | Diagnosis and action | Acceptance and status |
|---|---|---|---|
| P0 SDK-OPEN · #34 | Valid readers must open. At 2180164, 24/492 failed with SQLite 261. | [WAL initialization](../benchmarks/SDK.md#p0-simultaneous-opens): bound the SQLite busy handler before the first schema read. | All readers at 1/8/32, zero unavailable or stale. Local reproducer passes. Repeat under sustained contention and recovery before closing. |
| P0 SDK-ROOT · #34 | At d83616a a displaced reader still accepted the same database in a different project directory. | [Workspace identity](../benchmarks/SDK.md#p0-local-draft-reader-follows-a-relocated-index): bind directory identities as well as file identity on each read. | c05671c rejects the swap and accepts the restored original. Require independent platform and long-lived reader checks. |
| P1 SDK-TAIL · #35 | 17bf866, macOS ARM64, Node 24.20.0: replay the [two warm rings](../benchmarks/SDK.md#format-64-reader-tails-on-17bf866). TS eight-reader p95 rose in 6/6 pairs against 98c8429. Three tails lost to at least one peer. | Single-match queries do not enter the batch branch. Identity checks and transport remain material, causal attribution open. Keep both rejected probes; isolate startup and scheduling next. | All 6,144 peer-comparison observations and 9,216 paired observations correct. Require no lost clients, no wrong answers, no regression and half the best eligible latency at each percentile. |
| P1 SDK-RANK · #35 | One process per search at 2180164; 6.27 ms versus 0.188 ms on TS/Rust. | [Ranking](../benchmarks/SDK.md#identity-guard-scan-at-c05671c): use the indexed candidate stream, keep ambiguous ordering in Blood. Isolate bridge and scheduling cost next. | Same ordered answers and errors, at most half the fastest eligible time by load and percentile. Four median wins but none at target in the format-61 replay. [Broad read improvement](../benchmarks/SDK.md#format-64-page-hydration) is internal. Keep first-call and comparative tails open. |
| Investigation MIX-REFRESH · #35 | At 2180164 a non-JS file selected ordinary resolution on 18/18 substitutions. Cost regression unconfirmed. | [Refresh control](../benchmarks/SDK.md#investigation-mixed-language-refresh): test reversed order with identical components, then check real dependencies. | No guard change without repeatable cost, full graph equivalence and safe dependency handling. Not a confirmed defect. |
| P0 SDK-PREOPEN · #34 | ea296c2 accepted a relocated database before any handle existed. | [Format 59](../benchmarks/SDK.md#format-59-reader-ownership) persists local workspace identity. | Require foreign-root rejection plus successful restore and independent root lookup. Passed locally, platform coverage open. |
| P0 SDK-SCHEMA · #34 | ea296c2 opened a valid-version database missing its edges. | Validate traversal fields before exposing the session. | [SDK controls](../tests/sdk_ownership.cjs) reject sync and async opens and recover on restoration. More malformed inputs and platform checks needed. |
| P1 SPARSE-COST · #35 | Format 59 on macOS ARM64, after 252d26a: expected lower CPU without storage growth. | [Page accounting](../benchmarks/EDITS.md#sparse-facts-and-receiver-filtering) attributes 36–132 KiB to the partial index. Compare temporary projections and compact keys, including cold cost. | Keep sync gains, verify exact rows and meet the 30% storage reduction against both eligible pins. Open. |
| P0 NESTED-OWNER · #29 | On macOS ARM64 at 5a4fe62, nested calls such as `this.app.out.save()` could report an unrelated imported function as a caller's dependency. | [The walker dropped the receiver](../docs/adr/082.md). Preserve its path, require unique class fields in declaration scope. Run `python3 tests/test_contracts.py -k test_nested_this_does`. | Reproduced before; format 60 fixed five wrong method destinations and removed a false fallback. [Audit](../benchmarks/WORKSPACES.md#nested-receiver-audit-on-format-60) found no lost supported sites. Keep deeper paths, ambiguous owners and runtime dispatch open. |
| Verification TIMING-OVERLAP · #35 | macOS ARM64, format 60: retry after a shell error started two partial paired edit runs. | The wrapper continued after the error. Both raw series rejected. [Four edit CLIs](../benchmarks/EDITS.md#timing-isolation-incident) now share an exclusive checkout lock. | A second process must be refused and a clean run allowed after failure. Regression fixture passed locally. Other tools and clones still need manual isolation. |
| P0 ACCESS-LOSS · #27/#29 | macOS ARM64, 4bbd5b5: deny read access to an indexed source. Explicit sync returned 0 but discarded two symbols. | [ADR 083](adr/083.md): flattened I/O errors reached replacement. Abort on source access failure. Run `python3 tests/test_contracts.py -k denied_source`. | macOS control passed rollback, restored access and real deletion. Verify other platforms and concurrent permission changes. |
| P1 STATUS · #33 | 4bbd5b5 showed only stored counts even for pending deletions. | [Status control](PARITY.md#pending-changes-and-access-failures) checks added, modified and removed totals without writing. | Matched both pins on two synthetic states. Strict health, full schema and partial directory access still open. |
| P1 EDIT-TAIL · #41 | macOS ARM64, [format 60 standard replay](../benchmarks/EDITS.md#keep-clean-lexical-calls-in-place): linked medians rose 2.6–10.0% relative to 4bbd5b5 despite 270 timely edits. | Both single and eight-client cells moved. Causality unknown. Compare 19b6470 with the retained writer in both orders by action, recording whether the staged path ran. | Open. Explain every adverse change, preserve exact graphs, meet the per-workload latency and CPU gates. |
| P0 FACTORY-LINE · #29 | Format 60, macOS ARM64: resolving an inherited method on a local initializer line hid a later call. | The line-level count included unrelated methods. [ADR 085](adr/085.md) uses direct lexical evidence for the narrow local case. | [TypeScript oracle](../benchmarks/RECEIVERS.md#local-factories-on-shared-lines-format-61) and staged retargeting passed. Other same-line, alias and callback cases remain unqualified. |
| P0 UPGRADE-OWNER · #27/#34 | A format-60 writer accepted a synthetic format-59 database after its owner row was removed. It should have refused any upgrade. | Owner validation applied only to the current version. Schema setup filled the missing row. Require existing ownership before writing all formats since 59. | [Missing-owner fixture](../tests/sync_contention.py) now rejects sync and index, preserves facts and version, and recovers after restoring the test owner. Still need platform qualification. |
| P0 SDK-SEARCH-SCHEMA · #34 | 2a74716, macOS ARM64: renaming the search table left a valid-looking SDK open. | [Projection control](../benchmarks/SDK.md#format-60-reader-projections): only symbol and traversal projections were checked at open. Reject missing tables at open and after commits. | Both missing-table controls now reject and recover, 492/492 open cycles. Still require cross-platform and sustained-client qualification. |
| P0 DART-NEW · #29 | macOS ARM64, 3c0598e: index a function returning `new Box(2)` with a local Box class. A reference existed but no construction edge. The first fix counted a nested site three times. | [ADR 090](adr/090.md): require exact spelling, innermost executable owner and one same-file class. Run the two `dart_local_new` route tests. | [Format 64](../benchmarks/DEPTH.md#dart-construction-sites-on-format-64) passed 5/5 sites and 1/1 nested site with no loss of previous class uses. Keep open for typed implicit, named, imported and generic constructions, compiler checks and query parity. |
| P0 ASSERTED-SELECTION · #29 | On macOS ARM64, 142cf1a missed both compiler targets for a field and an indexed selection with explicit TS assertions. | Peeling discarded the type. Keep the assertion at the use site, resolve its visible declaration and reject masked names. | [ADR 095](adr/095.md). Test `asserted_receiver` including removal and restoration. Both positive controls pass. Do not equate an interface target with an implementation. |
| P0 NONNULL-FACTORY · #29 | At 142cf1a and in the first assertion experiment on macOS ARM64, `const x = make()!; x.act()` lacked a call to the returned class. | The const path dropped the initializer at the non-null wrapper. Preserve the actual call for the existing unique return proof. | [ADR 095](adr/095.md). Test `non_null_factory`: two missing calls recovered, owner changes and competing returns match rebuilds. Keep unproven origins open. |
| P0 IMPORT-PATTERN · #29 | macOS ARM64, a3a1efc and format 66: `import * as other from './lib'; function viaImport(){const {tick}=other;tick()}` missed the exported function in TS and JS. A require probe also had no link. | A local binding masks the global; neither build carries the namespace member through this destructuring. Prove an immutable module export before selecting a concrete target. Treat dynamic require separately. | [Format 67](../benchmarks/RECEIVERS.md#destructured-namespace-functions-on-format-67) passed renamed members, captures, shadowing, absent and conflicting targets and recovery. Keep CommonJS, non-function exports and runtime values open. Do not select by name. |
| P0 LOCAL-SHADOW · #29 | macOS ARM64, format 64 and 65: [local destructuring, loop and catch probes](../benchmarks/RECEIVERS.md#destructured-parameters-on-format-65). Six false positives across TS and JS. | Formal-parameter masks do not cover lexical locals. Require a binding-position witness scoped to the block, loop or handler. A nearer declaration wins. | [Format 66](adr/093.md) passed the expanded six-negative/seven-positive fixture in both languages and the compiler and rebuild checks. Keep broader scopes, function-scoped var and dynamic arguments open. |
| P0 PARAM-SHADOW · #29, related #39 | Format 62 on macOS ARM64: calling a plain parameter pointed at a global or import, overstating impact. | The walker masked only defaulted slots. [ADR 089](adr/089.md) keeps a separate parameter fact and respects nearer declarations. | [Format 63](../benchmarks/RECEIVERS.md#plain-parameters-on-format-63): five false calls per TS/JS fixture removed, positive and sync/rebuild checks passed, 51 compiler-supported reclassifications. [Format 65](adr/092.md) covers parameter patterns. Runtime arguments remain open. |
| P1 RUBY-BLOCK · #29 | Format 61 declaration-only worker, macOS ARM64: [parameter fixture](../benchmarks/DEPTH.md#ruby-block-parameter-development-control) produces five method calls instead of four, misleading callers and impact. | Bare identifiers lack block scope. Exclude bound reads without losing explicit invocations. | [Format 62](../benchmarks/DEPTH.md#ruby-block-controls-on-format-62) passes 9/9 block controls, scope restoration, sync/rebuild and 18/18 append controls. Verify wider Ruby cases independently; no general lexical parity claim. |
| P1 LEAF-COST · #35 | Format 61 declaration delta vs 8bc5392 on macOS ARM64: [10 sync pairs](../benchmarks/EDITS.md#declaration-only-refresh), +3.2% sampled RSS and +16 KiB index directory. | Transient snapshots and lexical rewrites are suspects, not proven causes. Profile allocations and pages separately. | Open. Retain the graph, rollback and load controls, reduce both costs, then compare against both peers. |

## Existing issues and next verification

- **SDK-RANK · #35:** [15466d2](../benchmarks/SDK.md#warm-sdk-diagnostic-on-15466d2) missed all four 2× median targets. A second identity cache helped repeated single-reader lookups but not reliably under load. Keep it out. Separate JSONL, scheduler and reader costs before changing the synchronous API.

- **P0 #27 and P1 #41:** [Dense writer](../benchmarks/EDITS.md#binding-publication-on-format-58). The [v58 repeat](../benchmarks/EDITS.md#controlled-load-on-v58) missed two deadlines under double build and index overlap. [Maximum-load v59](../benchmarks/EDITS.md#maximum-load-on-format-59) missed 12 deadlines and lacked full load on one additional edit. [19b6470](../benchmarks/EDITS.md#maximum-load-on-format-60) had complete overlap but missed a removal at 2,122.991 ms. [Retained lexical writer](../benchmarks/EDITS.md#keep-clean-lexical-calls-in-place): 25/30 timely, 29/30 fully covered. Check the three misses affecting every reader separately from the two slowest-reader misses. The [instrumented format-61 run](../benchmarks/EDITS.md#format-61-maximum-load-profile) missed eight deadlines. The [empty-export guard](../benchmarks/EDITS.md#empty-exported-instance-set) improved unloaded sync only. The [declaration delta](../benchmarks/EDITS.md#declaration-only-refresh) passed 30/30 with full overlap and 270/270 standard edits. A full-overlap repeat and the separate staggered workload each passed 30/30 with 3/3 rebuilds. [Format 63](../benchmarks/EDITS.md#format-63-edit-replay) passed 30/30 under full overlap, 3/3 rebuilds. [Format 66](../benchmarks/EDITS.md#format-66-maximum-load) repeated 30/30 and 3/3, with a higher unpaired median. Sustained sessions and broader edit shapes remain open. Compare overlap classes separately. Require all 30 loaded edits below two seconds plus the separate 270-edit matrix. Never pool misses. The [linked recheck](../benchmarks/EDITS.md#linked-edit-check-on-15466d2) was inconclusive on Excalidraw removals and Microsoft additions. Microsoft removal p95 rose in both orders. The [format-64 path probe](../benchmarks/EDITS.md#linked-reader-path-probe-on-format-64) did not isolate a speedup. Avoid repeating that trade-off.
- **P0 #29:** [Workspace calls](../benchmarks/WORKSPACES.md#format-58-replay). All three engines tied on [matched named-import controls](../benchmarks/WORKSPACES.md#matched-metadata-and-target-audit). Investigate [37 unconfirmed additions](../benchmarks/WORKSPACES.md#nested-receiver-audit-on-format-60), peer-only pairs and vendor endpoints. Keep source-only evidence unchanged.
- **P0 #28:** [Pilot](DAILY.md). The approved scope remains the pinned public CLI copy only. No private workspaces, client changes or migration.
- **P1 #30–#32, #38, #40:** preserve [answer identities](../benchmarks/RECEIVERS.md), distinguish conditional callbacks, adjudicate [language differences](../benchmarks/DEPTH.md) and the current diagnostic files, and validate Shopify status. Use the current ledger rather than older issue-title counts.
- **P1 #33–#37:** verify [CLI and integration behavior](PARITY.md), matched costs, a fresh independent evaluation and [six platform distributions](SUPPORT.md). Local builds do not qualify artifacts.

## SDK-PATH · P1 · #34 and #35

Reproduce the [format-70 comparison](../benchmarks/SDK.md#format-70-sdk-paths)
with both pins on macOS ARM64. One-edge and three-edge chain p50s were
30.83 and 37.04 µs vs 5.79 and 14.83 for the faster peer. Dense paths
benefited from selective hydration, but small requests still pay fixed
costs. A separate two-node control measured median batch averages of
21.76 µs for a checked node, 26.31 µs for the path, 8.70 µs for canonical
path resolution alone and 1.52 µs for a raw prepared ID read. These
different operations are not additive or equivalent.

Investigate validation and transaction boundaries without dropping any
checks. Retain all [path controls](../tests/sdk_paths.cjs), reader isolation,
restoration, generation changes and ordered metadata. Require 2× per
percentile and half the CPU on each matched path. Replay both starting
orders and multi-reader tails before treating short-path cost as resolved.

### TS-CATCH · P0 · #29

Format 80 on macOS ARM64 both omitted legitimate handler calls and linked
calls on exceptions to unrelated enclosing parameter types. A developer
could miss a cleanup dependency or see an incorrect caller. The local
[reproduction and verification](../benchmarks/RECEIVERS.md#catch-bindings)
cover direct, constructed and destructured receivers. The first attempted
fix left constructor shadowing unresolved. Format 81 passes both suites.
Keep dynamic exceptions and unsupported binding patterns unresolved;
recheck the exact candidate before closing. Of the 35 three-peer misses,
34 remain open. No remote issue was changed.

### TS-NS-PARAM · P0 · #29

Format 83 on macOS ARM64 used file-level type lookup for parameters
inside TypeScript namespaces. This hid legitimate callers and linked
some calls to an unrelated class, including through a generic shadow.
[Fixture, compiler and edit checks](../benchmarks/RECEIVERS.md#namespace-parameter-types)
now pass on format 84: select the declaring block, preserve callback
kinds and reject the tested shadows. Require the same on the release
candidate. Merged exports, aliases and nested namespaces still need
independent controls. Of the original 35 three-peer misses, 25 remain.

### TS-MODULE-LET · P0 · #29

Format 84 on macOS ARM64 indexed a lazy module cache with zero incomplete
files but no calls to its pool. Declare two module-level variables of type
`Pool | undefined`, initialize the first inside an absence check and
initialize the second from the first's `clone()`. Call `seal()` on each
after assignment. TypeScript 5.9.3 selects three methods; Bloodgraph
retains bare receiver references and empty variable signatures. Both
negative controls (a parameter and a local namesake) stayed unlinked.
See `.build/lazy-typed85/before.log`. Before using the module annotation,
prove scope, reject ambiguous types and preserve closure shadows. Require
all three selected sites, neither decoy, sync/rebuild equivalence and
no lost development identities. Do not infer runtime construction.

**Format 85 follow-up.** The [compiler and edit checks](../benchmarks/RECEIVERS.md#module-cache-annotations)
pass. The first attempt dropped three valid calls near unrelated `var`
bindings. The revision distinguishes hoisted names from nested declarations
and keeps the tested shadows unlinked. Recheck the release candidate;
conditional narrowing and unannotated caches are not covered by this fix.

### SDK-WARM and SDK-TAIL · format 85 · #34, #35

[macOS reader comparison](../benchmarks/SDK.md#format-85-macos-path-checks):
parent checks reduced ID lookup and search medians. A candidate-first
top-four p99 loss persisted at smaller magnitude in a focused repeat.
The top-64 loss did not repeat. No cause established. Keep both findings
open. All 12 ID cells still lose to both pins. Verify larger working sets
and multi-reader tails without skipping identity or freshness checks.

### TS-RESULT-FIELD · P0 · #29

On macOS ARM64, 7227707 (format 85) records all three calls to a
factory but no calls through the returned object's constructor
property. Reproduce in a disposable TypeScript file:

```ts
class Catalog { lookup() {} }
class Page { constructor(readonly catalog: Catalog) {} }
class Consumer {
  fetch(): Page { return new Page(new Catalog()) }
  run() {
    const saved = this.fetch().catalog
    saved.lookup()
    this.fetch().catalog.lookup()
    const {catalog} = this.fetch()
    catalog.lookup()
  }
}
```

The expanded fixture and TypeScript 5.9.3 spans in
`.build/field86/before.log` select `Catalog.lookup` three times.
Bloodgraph reports zero incomplete files. The first call has an
unresolved local receiver. The inline chain records only `fetch`.
The destructured call has field evidence, but the factory projection
accepts interface owners only. This can hide genuine callers. Extend
the existing resolver with proof of the specific instance property;
never fall back to a same-named method in another class. Require all
three lookups, no lost factory edges or links through ordinary
constructor parameters, static members, generic shadows or conflicting
owners. Recheck alternate imports, removal, sync and clean rebuilds.

**Format 86, local fix.** All three lookups and all three inner calls
now match the compiler. Imported aliases retargeted correctly across
edits, removal and restoration. Negative controls and clean rebuilds
passed. [Six source-tree additions](../benchmarks/RECEIVERS.md#instance-fields-on-factory-results)
match compiler targets. This does not resolve deeper projections,
overloads or every same-line ambiguity. Keep #29 open.

### RS-VARIANT · #29 · record construction

On macOS ARM64, df8682a (format 86) extracted the terminal name `C`
from `Mode::C { x }` but did not link the constructor. A missing edge
can hide dependencies. The [MIR control](../tests/rust_compiler.py)
distinguishes construction from a match arm. The first format-87 build
also linked a disabled function that rustc excluded. Require exactly one
live constructor there, no match or disabled edge, and both occurrences
in the same-line pair in [the scope test](../tests/test_contracts.py).
The local repair checks the source path, scope and record declaration.
Attributed contexts remain outside this rule. See [ADR 118](adr/118.md).

### RS-CHAIN · #29 · method result after a field read

On macOS ARM64, format 86, index the Rust compiler control above.
`s.inner.store().put("k")` has two call references but no edges. rustc
selects `Channel::put`, not the same-named trait method. Missing callers
can distort impact analysis. The current local chain rule expects a
zero-argument inherent factory returning Self. Follow a uniquely typed
field and method return instead, verifying scope, imports, trait
precedence and mutable receiver requirements. Require both calls by
identity, no trait guess, no edge for a missing field, and equivalent
graphs after type replacement and clean rebuild. See [the format-89 result](#rs-chain-and-rs-borrow--29--typed-field-results).

### RB-SCOPED · #29 · missing scoped class relationships

On macOS ARM64, format 86, replay the [depth inventory](../benchmarks/DEPTH.md#rust-and-ruby-review).
Both pins link `ScopedSuper < A::B::C` and the class reference in
`Billing.helper` at `Charge.build.call`. Bloodgraph extracted both
names but not the edges. This hides inheritance and dependencies.
Resolve explicit paths and lexical constants independently of method
dispatch. Require both relationships by identity, reject shadowed and
reopened ambiguities, and test retargeting and rebuild equivalence.
Do not infer `call` from the class reference. See the format-88 replay below.

**Clean control, format 87.** The same gap occurs without malformed
input. In `.build/depth86/classes/cases.rb`, a subclass explicitly
inherits `Transport::Wire::Packet`. Inside `Service.run`, `Worker.start`
names the nested class, not `Other::Worker`. Ruby 2.6.10 compiled both
lookups to instructions without running the source. Bloodgraph retained
the superclass, constant and call references but published no relationships
other than containment. Test each independently. A constant reference
does not by itself prove a singleton method call.

**Format 88.** [Replay](../benchmarks/DEPTH.md#ruby-class-resolution):
the two reported relationships now match both pins, and the clean
control matches all three Ripper expectations. Also recovered the direct
`build` call but not the call on its result. Qualified reopening,
replacement and visibility regressions were reproduced and fixed.
**Remaining risk:** dynamic aliases, reflective changes outside the
recognized syntax and inherited singleton dispatch can still defeat
static lookup. Four Ruby differences remain per pin. No general Ruby
parity or remote issue closure.

### RS-CHAIN and RS-BORROW · #29 · typed field results

**Format 89, local fix.** Format 88 on macOS ARM64 missed both calls
on a named field and its result. The first design ignored file-level
configuration; an intermediate implementation declined every receiver
with a trait implementation. On the [MIR comparison](../benchmarks/DEPTH.md#rust-field-dispatch),
that left two default-method calls unresolved. Both pins instead chose
the wrong inherent mutable method. The revised implementation checks
receiver order before giving priority to inherent methods. All 12
occurrences now match rustc with no extras. Recheck exact declarations,
ambiguous trait ties, edits, rollback and rebuilds. Blanket and generic
implementations, macro-generated methods, imported chains and implicit
dereferencing still need independent evidence.

### SWIFT-OWNER and SWIFT-PARAM · #29 · implicit receivers

**Local format-90 fix, macOS ARM64.** With both a global and a member
named `valid`, format 89 reported the global even when a parameter
shadowed both. That can misdirect caller and impact queries. File-level
lookup had lost the receiver distinction. The [Swift check](../benchmarks/DEPTH.md#swift-instance-calls)
requires all six occurrences, no extra calls and no edge to either
declaration for the parameter. The first fix missed a method inside a
same-name initializer. The next still linked a parameter to the global
after removing the method. Check parameter bindings before member lookup.
All three regression cases in `tests/test_routes.py -k test_swift` now
pass, including edits and rebuilds. Nested binding and closure scopes
still need separate evidence.

### SWIFT-DEPTH · #29, #31 · missing values, types and member calls

**Original finding, format 90, macOS ARM64.** Replay the 211-file comparison and
filter the [ledger](../benchmarks/depth-reviews.csv) for Swift. Each pin
exposes the same 12 missing relationships: five function values, four
type references, a construction and two calls. For example, the array
at torture.swift:99 refers to two functions without invoking either.
A global name match or call edge would give incorrect impact results.
The instance-only rule also excludes the nested owner at
preparse-composition.swift:35 and the closure at broken-newer.swift:54.
Add scope-aware value and type facts and verify them against Swift,
including shadows, mutations and clean rebuilds. Require exact endpoints
and relationship kinds. Review the separate preview macro and seven
uncertain Swift differences before claiming parity.

**Format 91 follow-up.** The [site audit](../benchmarks/DEPTH.md#swift-values-and-stored-receivers)
matched all 12 previously identified omissions per pin. Keep SWIFT-DEPTH
open: the seven uncertain differences and the preview macro still need
work. Compare overloads, unrelated modules and malformed declarations
before relying on empty callers.

### SWIFT-MEMBER · #29 · global type eclipses a field or nested alias

An intermediate format-91 build on macOS ARM64 linked both reads in
[Shadow.swift](../tests/fixtures/swift/Shadow.swift) to the top-level
enum. This overstated impact and obscured the real member. The first
type pass considered file names without checking the declaring scope.
The revised walker consults direct members first. Require 2/2 compiler
targets, no global links, and identical sync and rebuild graphs after
removing the enum, renaming the field and restoring both. Passed locally.
Inherited names and extension-defined aliases need broader controls.

### SWIFT-COMPOSITION · #31 · partial property types

On macOS ARM64, index preparse-composition.swift from the pinned audit.
Format 90 reported no incomplete file despite a dropped protocol suffix
after an implicitly unwrapped property. Format 91 reports partial results,
and recovers the independent alias and method use. The edit test verifies
warning → clean → warning with rebuilt graphs. Keep open: a warning
does not recover the lost type. Require a grammar-backed check of the
full type and the surrounding declarations before clearing it.

### DART-LIBRARY · #29 · unresolved relative calls

On macOS ARM64, run the [library check](../benchmarks/DEPTH.md#dart-library-calls)
on format 91. The old walker and resolver lacked a cross-file route
for all 11 direct calls, which could hide real callers. Format 92
stores explicit directives and follows visible exports. The local
control passed 11/11 with no extras and matched clean rebuilds through
23 states. Keep package, conditional, deferred and part resolution open.
Require independent application cases and correct negative controls
before treating an empty caller list as meaningful.

### DART-EXTENSION · #29 · spurious construction target

Index [extensions.dart](../tests/fixtures/dart/extensions.dart) on macOS
ARM64. Format 91 used the receiver fallback as a declaration name and
linked Map construction to an unnamed extension. This could misdirect
impact queries. Format 92 gives unnamed extensions non-callable owner
names. Four edit states passed: no false classes or constructor edge,
all three methods retained, named extensions preserved, sync equal to
rebuild. The pinned Map case also passed. This does not resolve general
extension-member dispatch.

### PASCAL-UNITS · #29 · missing unit and bare calls

Run the [compiler comparison](../benchmarks/DEPTH.md#pascal-unit-visibility)
on macOS ARM64. Format 92 recovered none of 16 calls per layout.
It lacked unit visibility evidence and treated bare statements as
references. The first resolver still lost four visible calls when a
later unit had a private homonym. Format 93 distinguishes public and
private routines and passed all three 16-call layouts, three rejected
sites and 19 scope and edit states with rebuild checks. Keep project
search paths, overloads, methods and conditional builds open. Do not
infer non-use from incomplete callers.

### PASCAL-PARTIAL · #31 · silent syntax damage

The first format-93 resolver returned zero incomplete files for a unit
whose procedure body contained `x := ;`. The kernel warned only if it
recovered no declarations. This concealed incomplete dependency data.
Run `python3 tests/test_routes.py -k test_pascal_broken`. Four states
now verify warning and recovery, preserving the import but withholding
the call during damage. The 211-file comparison also reports
preparse-pascal.pas as partial. Its declarations and outgoing pairs
still match both pins. Investigate the remaining parse error separately
before claiming full recovery.

### PASCAL-FORWARD · #29 · missing inheritance through a forward class

On macOS ARM64, index Torture.pas. Format 93 records TBase twice (a
forward at 22 and its body at 31). The uniqueness guard in routes.rs
drops TDerived's extends edge at 57. Both pins target line 31. A smaller
Delphi-mode Free Pascal control emits a child VMT pointing at the base,
but the graph has no parent. This can hide derived types from impact
analysis. Distinguish a same-section forward from two full bodies. Require
the definition as the only target, no fallback to another file, and
rebuild-equivalent updates after removal, conflicting bodies and repair.

**Format 94 retest:** the [forward-class control](../benchmarks/DEPTH.md#pascal-forward-classes-and-helpers)
now selects the definition at line 31 and both helper targets. Ten
type states pass with clean rebuilds, including an absent definition,
multiple forwards, competing bodies, separate sections and a foreign
decoy. The reported failure is fixed locally, not a general Delphi pass.

### PASCAL-HELPER · #29 · missing implicit method call

On macOS ARM64, index [sample.lpr](../tests/fixtures/pascal/forward/sample.lpr).
Format 93 and the first type-only build missed Step → Walk at line 26.
A caller query could omit the class helper because the worker never
connected the bare statement to the extended class. Format 94 uses a
resolved class-helper reference and a unique matching method. Seven
edit states passed with rebuild comparisons. Free Pascal confirmed
the direct call and an indirect call after adding a same-name callback.
Keep overloads and dynamic dispatch open.

### PASCAL-INHERITED · #29 · missing parent calls

On macOS ARM64, index the [overload control](../tests/fixtures/pascal/dispatch/sample.lpr)
and compare the call rows with the [compiler listing check](../benchmarks/DEPTH.md#pascal-inherited-calls).
Format 94 missed six calls. Named inherited references lacked the argument
shape needed to distinguish overloads. Parent methods could look unused.
Format 95 follows the validated immediate parent and checks each site
against implemented signatures. All six calls now match, without extra
edges. A false positive on duplicate child declarations during development
is covered by the 14-state rebuild test. Other overload sets, longer
ancestor chains and ordinary virtual receivers remain open.

### TF-ADDRESS · #29 · missing module references

On macOS ARM64, format 95 resolved just one of twelve
[HCL traversals](../benchmarks/DEPTH.md#terraform-module-addresses).
The SQL selector accepted only variables, including for locals that
the extractor stores as constants. It skipped modules and resources.
Dependency queries could therefore omit an entire input. Format 96
matches all twelve by directory, address, kind, site and count.
Rebuild comparisons include conflicts, removal, rename and neighboring
directories. Provider aliases, actual child outputs and overrides remain open.

### TF-SHADOW · #29 · loop variables mistaken for module dependencies

Index the same fixture at format 95. Output nested at line 10 incorrectly
references var.region. Two dynamic iterators also caused false input
references in the routing test. The expression walk discarded binding
scope. Format 96 excludes bound roots without hiding the collection or
later uses. No extra occurrences remain in the HCL control. Recheck
more complex dynamic blocks and malformed expressions separately.

### TF-SIBLING · #29 · lost output after a malformed resource

On macOS ARM64, index [damaged.tf](../tests/fixtures/terraform/damaged.tf).
Format 96 ended the resource on line 5, not 6, and lost the output at
line 8. In the pinned broken-wide.tf both CodeGraph pins assigned the
line 14 traversal to the resource itself. HCL v2.23.0 retains the output
in both inputs. Format 97 recovers the following output and its target
in [these cases](../benchmarks/DEPTH.md#terraform-sibling-recovery).
Five states matched clean rebuilds, including a real list and repair.
Keep general recovery open. A warning means the graph may be incomplete.

### TF-PARTIAL · #29 · silent syntax errors in nonempty trees

In damaged.tf replace the emoji with `${var.x}`. The first format-97
build reported zero incomplete files despite the stray bracket. The
parser emitted a warning only when it extracted no symbols. The revised
worker reports partial results for nonempty error trees too. Four
negative cases now warn without taking the special recovery path.
Repair clears the warning. This doesn't detect all invalid configurations.

### TF-PROVIDER · #29, #31 · missing explicit provider dependencies

On macOS ARM64, ece50d2 lost all five links in the
[provider fixture](../benchmarks/DEPTH.md#terraform-provider-selections).
The linker discarded provider addresses. The first repair passed valid
sites but linked an invalid mixed-case name. Format 98 requires syntax
evidence at both endpoints. All five links now match HCL without extras.
The two route tests cover 24 states including duplicate targets, invalid
aliases, repeated attributes, edits and restoration. Each graph matched
a clean build. Keep implicit selection and module boundaries open.

### TF-LABEL · #31 · invalid aliases still look like defaults

The pinned torture.tf:28 alias needs a variable. The parser cannot
decode it as a static string but still labels the namespace as an
unaliased provider. Format 98 rejects this destination for links, not
for symbol display. See the [declarations](../benchmarks/terraform-providers-v98.csv).
Require explicit uncertainty on the invalid label without losing the
source location or changing valid default lookup. Add a search and
repair regression before treating navigation results as validated.

### DART-VALUE · #29 · missing function-valued dependencies

On macOS ARM64, 4b14d10 missed all eight [function values](../benchmarks/DEPTH.md#dart-function-values)
despite storing generic candidates. These collapse repeated arguments
and include shadowed names, invocation heads and enclosing owners.
Agents can miss a registration even when direct calls look complete.
Format 99 checks whole expressions: eight values, five calls, no extras.
Six edit states matched rebuilds. Keep method, closure, imported value
and part-file behavior open. Do not treat a reference as runtime dispatch.

### DART-LABEL · #29 · callback name also used as an argument label

The first format-99 build suppressed the argument in
[setup(click: click)](../tests/fixtures/dart/labels.dart) on macOS ARM64.
Its conservative shadow check also treated a later call as a possible
binder. The revised parser distinguishes labels and call heads from
bindings. The Dart analyzer distinguishes the argument from the label.
Four states now preserve the value and call separately, reject parameter
shadowing and match clean rebuilds. Complex patterns still need review.

### DART-TYPEDEF · #29, #31 · unrelated parameters hide class uses

On macOS ARM64, 37f85b4 missed all ten [typedef sites](../benchmarks/DEPTH.md#dart-typedef-scope).
One parameter masked an entire file, and a prefix excluded a name from
local lookup without routing it to its library. Format 100 matched the
ten analyzer positions with no extra targets. Eight library states
matched clean rebuilds, including filtering, competing imports and
replacement of a class with an extension. Verify package and part
boundaries before relying on arbitrary project layouts.

### DART-PREFIX · #29 · type parameters shadow import prefixes

The first format-100 worker linked the imported class in
`typedef Use<M> = M.Item;` despite an analyzer error. The same issue
affected function-type parameters declared after the return type.
Reject a masked prefix rather than navigating to the wrong file.
The corrected worker passed five states including the two denied
cases, two positive cases and reintroduction. Broader inheritance
and method scope checks remain open.

### DART-MEMBER · #29 · missing named and static calls

On macOS ARM64, d5bbd2c returned none of 12 calls or their class
references in the [member control](../benchmarks/DEPTH.md#dart-class-member-calls).
The adapter did not join the class and method declarations for these
sites. Format 101 matches all 24 without extras, including two calls
on one line. Eight states cover renamed, ambiguous and incompatible
declarations. Cross-library member resolution is not established.

### DART-MASK · #29 · incorrect static targets

The first format-101 worker assigned lines 9 and 16 of masked.dart
to Parcel.count, ignoring a field and a getter. Independent declaration
renames identify Receiver.count. An inherited field at line 12 does
not mask the library class. Check lexical members before assigning
static targets. The five-state test rejects both false positives and
preserves the two static calls. Resolving the two actual instance
targets remains open.

### DART-STANDALONE · #29 · surrounding syntax dropped calls

The scoped format-101 worker missed adjacent.dart lines 6, 7 and 11.
The parser splits statement type arguments into a selector. A lambda
also cleared unrelated calls from its owner. Accept the split form
only for constructors and skip lambda bodies independently. The final
worker preserved all three sites and rejected a generic static access
across four states. Nested calls still require their own owner.

### DART-STATIC-READ · #29 · shared pairs hide missing reads

On format 101, inspect TortureCommentChains.dart:63,65,67 by site.
Both pins have three ConfigT references. Bloodgraph has only line 65:
the new selector handles calls but not field reads. Check the two
reads with independent declarations, then require correct class and
field targets, no invented calls, receiver shadow controls and rebuild
equivalence after a declaration change. Pair counts cannot close this.

Format 102 on macOS ARM64 restored both missing class occurrences
and linked the field tokens on lines 64 and 67 to the declaration at
line 7. The [static control](../benchmarks/DEPTH.md#dart-static-reads)
improved from 2/18 to 18/18 with no extras. Nine incremental states
matched rebuilds. Mutable fields and instance receivers remain open.

### DART-QUALIFIED-CONSTANT · #29 · duplicate and misbound reads

On macOS ARM64, the first format-102 worker emitted three references
for two uses of Config.LIMIT and one each for an unrelated object and
a parameter named Config. The legacy bare-name scan ran after precise
member lookup. Exclude dotted member tokens from that scan. The
caps.dart test verifies two occurrences on
line 5, no unrelated targets, one surviving bare read and a two→one→two
edit sequence. Broader bare-name lookup is not verified by this test.

### DART-LOCAL-SCOPE · #29 · function declaration discarded surrounding sites

On macOS ARM64, a named local in nested.dart made the first format-102
worker discard both Flags.size and Flags.age() in the enclosing function.
Register the local name as a possible mask and skip its body. Three
states restored both calls, rejected both when shadowed and matched
clean rebuilds. Captured references inside the local still need review.

### DART-IMPORTED-RECEIVER · #29 · missing typed method call

On macOS ARM64, 2954aeb rejects two [invalid calls](../benchmarks/DEPTH.md#dart-unbound-receivers)
but links only the imported helper after both signatures are corrected.
The analyzer accepts both. The import resolver blocks parameter names
as library prefixes without following the parameter's explicit type.
This can hide real dependencies. Resolve the visible class first and
require a compatible instance method. Verify two valid targets, no
incompatible, private, ambiguous or shadowed targets, no unrelated
namesake and rebuild equivalence on edits. Do not infer the runtime
implementation from an annotation.

Format 103 resolves both valid calls and neither invalid call. The
16-state test covers relative and prefixed imports, a re-export,
collisions, shadowing, visibility changes, signature edits and
restoration. All states matched clean rebuilds. The narrow import
case now passes. Inherited methods, optional parameters, additional
library layouts and nontrivial control flow are not qualified.

### Typed parameters across files · #29 · four open reproductions

On macOS ARM64, 605dc1a found item.score in each caller and both
declarations, but no edge in the four cases below. Both pins got both
receivers right per language. [Reproduce](../benchmarks/DEPTH.md#cross-file-typed-receivers)
with the compiler and rename checks. Missing callers can mislead
impact analysis. For each issue require 2/2 typed destinations,
no extra targets, negative controls for scope and competing types,
and incremental equality on edits, removals and restoration.

- **JAVA-PARAM:** same-package classes. Extend the current static
  member join to declared instance methods. Respect visibility and overloads.
- **GO-PARAM:** same-directory structs. The parameter lookup is file-local.
  Require a matching package, receiver, argument count and build scope.
- **RUST-PARAM:** explicit sibling module and inherent method.
  Preserve the parameter's module path through lookup. Test aliases and privacy.
- **SWIFT-PARAM:** two structs in one compilation. Preserve the parameter
  type across files only with evidence of a shared module. Never assume
  that an arbitrary workspace is one Swift module.

**JAVA-PARAM / GO-PARAM, format 104:** the narrow reproductions now
pass 2/2 each, with [negative and incremental checks](../benchmarks/DEPTH.md#package-parameter-calls).
Imports, broader build scopes and runtime dispatch remain open. RUST-PARAM
and SWIFT-PARAM still reproduce. No general parity claim.

**PACKAGE-ORACLE (local test defect):** On macOS ARM64, the original
format-78 control still checked at 605dc1a required Java bytecode to
contain `Other.rate` but omitted it from the expected graph. It rejected
the correct format-104 edge as extra. Reproduce with the old
`benchmarks/package_compilers.py` against the new pair. The expanded
control requires this destination, excludes the shadowed class and
retains all five old sites. Both the compiler check and incremental
fixture pass; they cover direct declarations only.

**RUST-PARAM / RUST-AUTOBORROW, local:** format 104 did not retain
a parameter's child module. The first format-105 worker on macOS ARM64
then added an incorrect inherent call when a by-value trait method won.
Reproduce with `python3 -B tests/rust_compiler.py`. Rustc MIR selects
`<Alpha as Own>::score` rather than `Alpha::score`. An incorrect caller
could misdirect impact analysis. [ADR 136](adr/136.md) excludes competing
trait scopes. The corrected worker passed the add/remove trait check,
including restoration of the valid call, and 17 incremental states.
Resolving the actual trait target and imported aliases remains open.

**SWIFT-PARAM / SWIFT-SHADOW (local, macOS ARM64):** 154df3d lost
all seven calls in the [SwiftPM control](../benchmarks/DEPTH.md#swift-package-receivers).
An initial format-106 worker then propagated the outer type through
`if let` and `guard let`, attributing callers to the wrong method.
Swift compiler declarations point to Beta, not Alpha. A text-only
manifest reader also missed the generated library layout. Require 7/7
destinations without extras, no test-target leakage, and rebuild equality
on binding and manifest edits. [ADR 137](adr/137.md) now passes these
checks. The original source-only cases still miss both calls. Track
compiler file-list evidence separately from SwiftPM. Never guess module
ownership to fill an empty caller list.

**SWIFT-EXTENSION / SWIFT-OPTIONAL (#29, local):** On macOS ARM64,
4c5a8ba emitted both the class and extension as class symbols, suppressing
the unique owner. Optional result types also lacked a direct type fact.
This hid dependencies even in a one-file project. The [compiler control](../benchmarks/DEPTH.md#swift-extension-ownership)
now passes 4/4 and all nine edit states on format 107. Five ambiguous
Session uses per pin still need module or recovery evidence.

**SWIFT-SELECTOR (#29, local):** The same replay found no reference
for broken-shapes.swift:76 on 106 or 107. The parser retains a function
candidate, but the damaged file fails the value walk. The compiler
rejects this selector while identifying the global function. Require a
diagnostic and precise recovery without a call edge; verify an actual
Objective-C method selector, name conflicts and repair/removal against
rebuilds. Unsupported and open.

**SWIFT-SIBLING / SWIFT-EXTRA (#29, local):** On macOS ARM64, f234d8a
lost all six local relationships with duplicate names in two SwiftPM
targets. An unrelated extension hid three valid calls. Both failures
can leave a caller or reference query empty. The global conflict check
ignored target ownership and the parameter lookup counted the extension
as a second owner. [Format 108](adr/139.md) recovers all nine missed
sites without extra edges in the [matched fixture](../benchmarks/DEPTH.md#swift-sibling-targets).
The route and typed dispatch suites still reject unknown owners and
competing overloads. Dependencies, custom target paths and missing
manifests need separate visibility evidence.

### PASCAL-IMPLICIT · #29 · missing statements without parentheses

Format 108 (6e310b8, macOS ARM64) extracted bare-call markers without
resolving either of two five-call [compiler fixtures](../benchmarks/DEPTH.md#pascal-implicit-statements).
This omitted callers and understated impact. Format 109 matched all ten
sites across both variants and preserved callback exclusions and repeated
calls. The first two attempts failed nested ownership. Keep the 13-state
rebuild check. Arbitrary receivers and overloads are not covered.

### PASCAL-ARITY · #29 · incompatible direct call

Open. In 6e310b8 on macOS ARM64, declare a parameterless Integer
function Size and call Size(1,2,3,4,5) from Work. Free Pascal rejects it;
Bloodgraph records Work → Size just as it does for valid Size(). The
lexical lookup accepts a unique name without checking argument count.
The pinned source comparison also contains a shared suspect call to
Area2 at TortureMore.pas:184. A false caller can distort impact analysis.
Require a compiler-backed regression covering wrong and correct counts,
overloads, defaults, shadowing, duplicates on a single line and sync.
Preserve unresolved syntax without publishing a false relationship.

**Format 110:** [Scoped fix](../benchmarks/DEPTH.md#pascal-explicit-calls).
The reproducer, grouped parameters, overloads and shadowing now have
regression coverage. Keep #29 open for unsupported signatures, implicit
conversions and type checking outside the selected overloads.

### DEPTH-DEFAULT · #31 · stale comparison matrix

The format 109 review tool defaulted to format 102 without an explicit
matrix. This could reject current results as inconsistent. Select the
highest numeric version by default; pass the matching matrix explicitly
for older data. The version-selection regression runs in the benchmark suite.

### EDIT-GUARDS · #29 · unrelated edits hide six calls

The independent Linux [format 108 review](../benchmarks/DEPTH.md#linux-review-of-format-108)
reported two lost calls each after adding a blank Go import, unrelated
Java type import or Rust lint attribute. Both CLI directions went from
12/12 to 0/12 and back on removal. Rebuilds agreed. File-wide exclusions
in package and Rust child extraction can understate impact even with no
parser warnings. Narrow the exclusions, preserve decoys, conflicts,
conditional modules and unknown attributes, and check exact endpoints,
both directions, sync, rebuild and upgrade. Track imported targets and
C/C++ header visibility separately.

**Format 111:** [All six selected calls](../benchmarks/DEPTH.md#unrelated-edits)
survived the edit on ARM64 macOS. Added separate regressions for mixed
import groups, type and name conflicts, path overrides and conditional
compilation. Confirm on Linux before treating the platform gap as closed.

### PACKAGE-IMPORT · #29 · four imported calls missing

Formats 108 (review) and 110–111 (local replay) miss the two imported
targets per Java and Go project in the mixed-package control. Both pins
and compiler mutations confirm them. The current directory join only
connects siblings. An empty result understates downstream impact.
Require 8/8 selected calls, no decoy, no duplicate on shadowing and
upgrade, sync and rebuild agreement. Resolve class or module identity
before method selection. Do not guess from the path suffix.

**Format 112:** [8/8 mixed calls](../benchmarks/DEPTH.md#package-imports)
with no extras. The first implementation incorrectly accepted duplicate
Java class owners and conflicting Go packages. Both now retract the
calls. Require the conflict, manifest and clean rebuild tests. This is
not general classpath, module or overload resolution.

### HEADER-VISIBILITY · #29 · C and C++ declarations in headers

Linux format 108 review: moving otherwise identical prototypes to a
quoted header lost 8/8 global calls. Explicit C++ namespace calls were
0/8 across both placements. The C walker rejects every preprocessor
directive and requires local prototypes. Reproduce the 12 compiled
programs in the review, verify all 24 targets, keep static decoys out,
reject conflicting signatures and check header changes against rebuilds.
Do not infer visibility from filenames alone.

**Format 113:** [24/24 calls](../benchmarks/DEPTH.md#header-visibility)
without extras. The first attempt failed shared includes and qualified
names in sizeof. All 64 edit states now match rebuilds. Keep conditional
headers and arbitrary build settings out of this claim.

### BREADTH-40 · #31 · definitions missing in eleven projects

The [108 and 112 matrices](../benchmarks/DEPTH.md#breadth-against-the-independent-development-set)
show no expected definitions in Zig, Haskell, OCaml, Clojure, Julia,
Fortran, F#, Tcl, Perl, Elixir or Bash. This set extends beyond the
35-family comparison. Check discovery and parser coverage per language
before assigning causes. Require at least 39/40 complete symbol sets and
29/40 complete projects per layout, including the negative controls.

**Format 138:** [40/40 full symbol sets and 39/40 complete
projects](../benchmarks/QUICKCHECK.md) in both layouts. Both floors pass.
No project in this panel lacks an expected definition.
Swift has all eight expected symbols but misses both external calls.
A [separate SwiftPM variant](../benchmarks/DEPTH.md#swift-static-receivers) recovers both calls, not the original. [Unchanged per-project results](../benchmarks/breadth-v137.csv).

### PY-ALIAS-WRITE · #29 · assigned imports disappear

Confirmed on format 113, macOS ARM64, against the Linux 108 review's
12 runtime expectations in `testnext/extra_scope.py`. In either file
creation order 9/12 calls link, none to a wrong target. Three are
absent: `use = ping; use()`, `ping = left.ping; ping()` and
`mod = pair.right; mod.ping()`. The latter two override another
import. The index reports no incomplete files and zero unresolved
import calls, but correctly warns that coverage is not exhaustive.
The count does not cover these indirect bindings. Do not infer non-use.

The Python walker binds ordinary assignment targets as unknown for the
whole function. This prevents a false fallback to the original import,
but also loses the value on the right. Trace assignment provenance
through lexical scope. Require 12/12 in
both orders without new speculative calls. Test conditional writes,
later reassignments, closures, alias cycles, source edits and provider
removal. Preserve prior Python targets by identity. Retain the warning.
Local replay: `.build/header113/python.log`.

**Format 114:** [12/12 without extras](../benchmarks/PYTHON.md#saved-python-imports)
in both creation orders. The initial patch retained three wrong targets
after member writes. A second trial still linked three callers after
tuple assignment, nested unpacking and multi-target deletion through a
different alias. The direct-attribute check skipped nested targets.
The revised walker checks target containers too. Require no links from
these mutations and preserve both unrelated-member positives in
`test_python_assigned_import_rejects_mutated_members`. The reproduced cases pass. Keep #29 open:
conditional aliases, arbitrary mutation and dynamic targets remain
incomplete. The 683-file CPython replay still misses three pairs.

### PHP-USE-FUNCTION · #29 · imported functions missing

Format 114 on macOS ARM64, both PHP layouts in the format 108 review.
Require a sibling file with `require_once __DIR__ . '/tariff.php'`,
import two functions using `use function Tariff\zone_rate;` and call them by
short name. Add an unrelated function under `Other` with either the
same or a distinct name. Only the local call resolves (1/3 per layout).
The import and call references and qualified declarations are present,
but no binding connects them. Callers and impact therefore omit users.

PHP 8.6.1 OPcache compilation with `-n` and pre-optimization output
confirms both Tariff destinations and the required file. No fixture
code was executed. Both CodeGraph pins select the wrong namespace for
the duplicate, despite finding both imports in the distinct layout.
Local evidence: `.build/php115/probe/`.

Require 3/3 in each layout with no wrong targets or parameter reads
reported as calls. Bind explicit imports to the unique qualified
provider rather than searching by short name. Test aliases, ambiguous
or conditional providers, duplicate names, provider edits and removal
against clean rebuilds. Keep dynamic includes and autoloading separate.

**Format 115:** [3/3 in both layouts](../benchmarks/DEPTH.md#php-function-imports),
no extras. All four PHP contracts pass. The first candidate overlinked
a pre-load call and an invalid import collision, and missed a comma-list
alias and a fully qualified local call. Byte-order checks, conflict
masks and corrected import scope resolved those cases. Keep #29 open:
transitive includes, dynamic loading, multiple namespaces and other
unverified PHP forms can still leave callers missing.

### OBJC-CLASS-MESSAGE · #29 · static receiver lost across files

Format 115, macOS ARM64, both Objective-C layouts in the format 108
review. Import a sibling header, send two no-argument messages to the
declared class and define the class methods in a sibling implementation.
Add a different class with the same selector. Bloodgraph links only
the local helper (1/3); both pins recover 3/3 in both layouts.

Clang's syntax-only AST identifies both receivers as class `Quarry`
and the matching methods as class methods, not instance methods.
Bloodgraph stores both dotted call references and both qualified method
symbols, but no relationship between them. Caller and impact results omit
the callers. Local evidence: `.build/objc116/probe/`.

Require 3/3 with no extra targets per layout. Check header visibility,
class versus instance methods, duplicate implementations, categories,
shadowing, selector arguments and competing build targets. Require
incremental equivalence after header edits and removals. A compiler
declaration alone does not establish the runtime implementation.

**Format 116:** [3/3 per layout](../benchmarks/DEPTH.md#objective-c-class-messages)
with no extras. Clang confirmed two false targets and one omission
in the first candidate due to receiver scope. The second lost unlabelled
selector positions and linked `rate::` to `rate:`. The final candidate
checks lexical lifetimes and records every colon. Four contracts cover
these cases and incremental rebuilds. Keep #29 open for conditional
headers, search paths, build configurations, inheritance, Objective-C++
and runtime dispatch.

### OCAML-UNITS · #31 · compilation units not discovered

The format 116 macOS ARM64 replay reported zero files, symbols, calls
and diagnostics for all eleven languages missing from BREADTH-40, in
both layouts. The format 116 extension map had no route for those fixture
suffixes. A clean extraction report does not mean they were analyzed.

On each OCaml layout, 116 and both CodeGraph pins indexed none of
the three files. OCaml 5.5.2 typed them with `-nopervasives -nostdlib
-stop-after typing -dtypedtree -c`. Compile the provider and decoy
before the caller. The typed tree distinguishes the local application,
two applications through `Paints` and an unrelated parameter read
shadowing the local function. Local evidence: `.build/ocaml117/probe/`.

Require 8/8 definitions, 3/3 exact calls and no edge for the parameter
read in each layout. Resolve compilation units, not global names.
Check ambiguous units, nested scopes, recursion, interface visibility
and invalidation on edits, renames and deletion. Keep unsupported
build configurations visible. Do not execute project build scripts.

**Format 117:** [Both layouts](../benchmarks/DEPTH.md#ocaml-compilation-units)
pass discovery, 8/8 definitions, 3/3 calls and the noncall. The first
working candidate misattributed a nested call and lost four sites after
parenthesizing a callee or introducing a module. Reproduce with
`test_ocaml_local_scopes_and_unit_rename`. The worker now isolates nested
bodies, unwraps parenthesized callees and captures simple aliases when
declared. The regression and an in-memory case-sensitive collision test
pass. Nested callers, build-aware resolution and signature compatibility
remain outside this evidence. Do not infer non-use from missing callers.

### TCL-SOURCE · #31 · literal source and namespace calls not discovered

On macOS ARM64, replay the two hash-checked Tcl projects from the
format 108 packet. Format 117 and both pins index 0/3 files per layout.
There is no Tcl discovery or parser route. The system Tcl parser
(`Tcl_ParseCommand`, no evaluation) found command substitutions for
`amber`, `::paints::cobalt` and `::paints::violet`; `$amber` is a variable,
not a call. Local evidence: `.build/tcl118/probe/log`. A successful
empty index cannot exclude dependencies.

Add static parsing for literal procedure bodies, namespaces and source
paths. Require 8/8 definitions, 3/3 exact calls, no variable-read or decoy
edge, no execution of scripts, and sync/rebuild agreement after changing
the provider. Test dynamic commands, quoting, comments and ambiguous paths
separately. Open; these parser observations are not runtime dispatch proof.

### TCL-TERMINATORS · #31 · complete commands reported as syntax errors

On macOS ARM64, the first format 118 candidate passed the reviewer
fixtures but reported three incomplete files in a client replay without
trailing newlines. The second candidate still rejected adjacent commands
like `amber; return [amber]`. Both failures suppressed real calls.
Tcl 8.5.9 parsed the same commands without evaluation. The grammar
inserted a missing newline at EOF or inferred concatenation before a
separator. See the [recovery design](adr/149.md). Require correct
physical rows, UTF-16 columns, multiplicity, quoted text and braced data;
unmatched braces must still warn. Run the `test_tcl_final_command` and
`test_tcl_semicolon_commands` contracts and verify the live clients.

**Format 118 verification for both Tcl findings:** [Both layouts](../benchmarks/DEPTH.md#tcl-script-visibility)
passed 8/8 definitions and 3/3 calls without extras. Four contracts and
the isolated CLI/MCP/live SDK replay passed. The two terminator failures
are covered. Dynamic evaluation, namespace imports and project-specific
working directories remain unverified. Local evidence:
`.build/tcl118/evidence.json`. This is not a closure of #31.

### BASH-SOURCE · #31 · sourced shell functions not discovered

Format 118 and both CodeGraph pins indexed zero files in each three-file
Bash layout on macOS ARM64. The worker has no shell route. The system
Bash parser accepted all six source files with a clean environment and
`--noprofile --norc -n` (syntax only, no evaluation). See
`.build/bash119/probe/log`. A successful index does not establish that
a function has no callers.

Resolve literal command names through explicit sources. In each layout
require 8/8 definitions, three exact calls, no link to the unsourced
same-name function and no edge for a variable read. Verify removal,
renaming and restoration against rebuilds. Keep shell startup, expansion
and project execution out of the indexer. Open.

**Format 119:** [Both Bash layouts](../benchmarks/DEPTH.md#bash-script-visibility)
passed 8/8 definitions and 3/3 expected calls, zero extra targets.
The independent variable-read control, source removal, conflicting paths,
rename and restoration checks passed. This does not resolve dynamic
loading or shell execution order. Keep #31 open.

### PY-REBINDS · #29 · saved imports after multiple writes

Run the [114 Quickcheck](../benchmarks/QUICKCHECK.md) with both layouts.
Linux 114 and macOS ARM64 114, 118 and 119 returned 7/12 positive
assignments and 4/4 clear negatives. The two rebind calls, two saved
values before rebinding and one module-level alias had no target.
The missing callers can make live imports appear unused. These patterns
fall outside [ADR 145](adr/145.md). Trace the most recent proven write
at each read, not the last write in the function. Reject conditional
or ambiguous values and preserve mutation vetoes. Require 12/12 and
4/4 with no extras on initial, swap, clean and restore; preserve all
earlier answers. Baseline: `.build/bash119/quick-brew/`.

**120:** [All four states passed](../benchmarks/PYTHON.md#python-rebindings).
The first macOS ARM64 candidate incorrectly linked `alias = a.find`
after `globals().update(alias=b.find)`. The timeline missed a namespace
write that does not name its target syntactically. The second candidate
rejects detected dynamic namespace mutation instead of asserting A.
`test_python_rebinding_does_not_override_dynamic_or_captured_writes`
failed before the fix and passed afterward. No broad dynamic resolution
claim. Retain the guard and verify independently on Linux. Investigate
the additional 17 unresolved import sites separately under #29.
Local evidence: `.build/pyrebind120/`.

### QUICKCHECK-RO · diagnostic reader compatibility

A one-file format 114 index on macOS ARM64 had no SQLite sidecars after
the worker exited. The default local Python/SQLite pair could not read
the format in read-only mode. The same reproduction passed using another
installed pair. [Versions and workaround](../benchmarks/QUICKCHECK.md).
The failure occurs before scoring and is not an SDK regression. Keep the
reader read-only. Determine the build or filesystem dependency before
claiming portability. Require a positive format check, integrity check
and wrong-format rejection on each supported diagnostic environment.
Local evidence: `.build/bash119/reader.log`. Open.

### LUA-TABLE · #29 · missing imported table calls

On macOS ARM64, 120 and both reference pins saw one of three calls
per Lua and Luau project. In [both layouts](../benchmarks/DEPTH.md#lua-and-luau-tables)
the reader had dot calls and import strings, but no mapping between
receiver, exported key and local function. A caller could disappear
even without a name collision. Format 121 joins literal local loaders
to explicit returned keys. Require 3/3 per project, no extra targets
and a clear value read. These cases passed. The contracts also check
repeated calls, key retargeting, deletion, syntax damage and recovery
against rebuilds. Keep mixed loaders, runtime overrides and mutable
exports outside this bounded result. Broader #29 verification is open.

### LUAU-PATH · #29 · ambiguous sibling modules

The first 121 worker on macOS ARM64 linked three calls incorrectly.
Reproduce with `test_lua_luau_reserved_init_and_directory_ambiguity`.
It treated an init caller as an ordinary file, accepted a literal
`./init` file and missed an indexed directory competing with a sibling
module. These edges could direct a developer to the wrong function.
The [CLI resolver](adr/152.md) distinguishes all three. The second
worker declines init paths and tests the indexed directory prefix.
All three incorrect edges disappeared. Removing the conflict restored
the ordinary call. Reintroducing it retracted the call. Each state
matched a rebuild. Unindexed and empty directories remain invisible.
Evidence: `.build/lua121/negative.log` and `.build/lua121/second/typed.log`.

### JVM-OBJECT · #29 · missing package object calls

On macOS ARM64, 121 retained `Quarry.commonStone` but no proof of its
package owner. The [review replay](../benchmarks/DEPTH.md#kotlin-and-scala-objects)
found only the local call in both layouts for Kotlin and Scala.
Missing callers can hide a live dependency. Format 122 matched all
three calls per project without extras. Require those identities,
package moves, competing owners, visibility, import aliases, provider
removal and restoration to stay rebuild-equivalent. [ADR 153](adr/153.md)
limits this result to a subset of singleton dispatch.

### JVM-ARITY · #29 · comments counted as arguments

Reproduce on the first 122 macOS ARM64 worker with
`test_jvm_objects_comments_are_not_arguments_and_shadowing_is_not_static`.
The parser supplied a named comment in `rate(/*no arguments*/)`.
Counting every named child sent both languages to the one-argument
overload on line 4 instead of line 3. Filter extra syntax nodes for
declarations and calls. The corrected worker passed both zero-argument
and one-argument controls. Preserve same-arity ambiguity. Evidence:
`.build/jvm122/extra.log` and `.build/jvm122/second/typed.log`.

### JVM-INSTANCE · #29 · scoped receiver destinations still missing

On macOS ARM64, run the [scope comparison](../benchmarks/DEPTH.md#reproduce-the-jvm-checks).
Formats 121 and 122 omit `shadow`, `masked` and `bill` → `Tariff.rate`
in both languages. The 122 guard excludes singleton dispatch but has
no positive proof for a parameter, its local copy, or an implicit
member. This can hide callers. Use type declarations and scope-aware
binding evidence, then distinguish declared targets from runtime
overrides. Require 6/6 in each language separately and together, no
extras, no cross-project links and clean rebuilds after receiver edits.
Current 122: 3/6 per language with no extras. Open. Evidence:
`.build/jvm122/{verified,mixed}/`.

**Format 123:** [6/6 in each language and layout](../benchmarks/DEPTH.md#declared-jvm-receivers)
with no extras. Each source and prior disassembly hash was verified.
Field edits, provider moves and owner conflicts matched rebuilds.
This resolves the six reproduced omissions, not general JVM dispatch.
Type arguments, mutable values and runtime overrides remain outside
the proof. No remote issue was closed.

### PERL-LOAD · #29 · missing Perl module callers

On macOS ARM64 at f7190e4, index the [Perl fixture](../tests/fixtures/perl/basket.pl)
with its sibling library. The suffix registry ignored both files, so
dependent callers disappeared without a syntax warning. Require six
correct call sites, including both repeated calls, no calls from saved
references or strings, safe ambiguity handling and sync/rebuild equality.

**124:** [Four regressions and two layouts](../benchmarks/DEPTH.md#perl-package-calls)
passed after adding parser and module-path evidence. The first attempt
missed an explicit call with a literal library path. Keep broader Perl
support open: runtime search paths, overloaded imports, object methods,
dynamic calls and lexical scope are not fully modeled. A missing caller
does not establish that a function is unused.

### CLJ-NS · #29 · missing Clojure namespace calls

At 9c7a7a3 on macOS ARM64, index the [cart fixture](../tests/fixtures/clojure/src/ledger/cart.clj)
and its fee table. The file registry omitted both. This hides callers
from navigation. Require seven directed sites, correct alias and private
visibility, no calls from quoted data or shadowed names, and exact
incremental rebuilds after conflicts, deletion and recovery.

**125:** [Both contracts passed](../benchmarks/DEPTH.md#clojure-namespace-calls)
after correcting the initial root traversal. Broader Clojure semantics
remain open, including macros, nonstandard classpaths and destructuring.

### ZIG-IMPORT · #29 · missing Zig callers

At 1cd2fc1 on macOS ARM64, index the [Zig fixture](../tests/fixtures/zig/main.zig)
and its modules. The file registry omitted every Zig file, hiding all
nine compiler-confirmed calls. Require nine directed sites with correct
paths, no false value calls, no fallthrough to private or ambiguous
targets, and rebuild-equivalent graphs after provider edits.

**126:** The [module controls](../benchmarks/DEPTH.md#zig-module-calls)
passed using literal paths, immutable aliases and visibility checks.
Keep broader Zig support open. Build-defined modules, nested container
methods, computed imports, indirect calls and general compile-time
semantics are not established. Verify absent callers independently.

### CFML-SPACE · #29 · extra query reference

**Reproduced on macOS ARM64 before 127.** Format 125 (1cd2fc1) and the
126 Zig worker both treat a bare query inconsistently. In a component
method index the following with a space at the marker, then substitute
U+200A, U+200B, U+2060, U+00A0 or U+FEFF.

```text
collect(<space>queryExecute("SELECT fakeSQL(), #price(/* # */ rate())#", [amount()])); finish();
```

All six inputs report zero incomplete files. Ordinary space gives
`collect`, `price`, `rate`, `amount`, `finish`. Each other case adds
a `queryExecute` call reference. This may mislead caller searches.
An erroneous resolved edge has not been established. The upstream
[scanner change](https://github.com/colbymchenry/codegraph/commit/524e696864607f4dd7d467eae33ab7050bb9bbac)
checks the previous character instead of just a byte. Check the
adapter's actual boundary predicate, keeping the pinned kernel intact.
Require identical references in all six cases after sync and rebuild,
preserve identifier prefixes, member calls and dynamic arguments, and
check nested SQL. Reproduction and raw results: `.build/zig126/cf.sh`
and `.build/zig126/cf.log`. No release credit.

**Format 127 follow-up.** [57/57 exact files](../benchmarks/FRAMEWORKS.md#cfscript-query-boundaries)
after aligning the boundary check with the pinned lexer. All ten
extra references disappeared. Four upgrades retained identical edges
and matched rebuilds. The bounded regression passes. Broader framework
coverage and the newer upstream behavior remain separate checks.

### FORT-USE · #29 · missing and misdirected module callers

On macOS ARM64, index the [fixture](../tests/fixtures/fortran/cart.f90)
with [its provider](../tests/fixtures/fortran/rates.f90). Format 127
(5be7038) did not recognize these files. The first 128 worker followed
the imported Fee from nested instead of the internal fee. That false
caller could misdirect an impact analysis. GNU Fortran emitted a local
procedure. The corrected resolver checks the nearest procedure scope
first. Require eight exact sites including both calls on line 7,
no false targets, and sync matching rebuild after provider changes.
[These checks pass](../benchmarks/DEPTH.md#fortran-module-calls).
Broader support remains open: main programs, generic interfaces,
optional arguments, transitive exports and type-bound dispatch.

### EX-MODULE · #29 · missing Elixir dependencies

On macOS ARM64, index [cart.ex](../tests/fixtures/elixir/cart.ex)
with [rates.ex](../tests/fixtures/elixir/rates.ex). Format 128
(b607633) ignored both extensions, hiding all nine direct calls.
The [129 control](../benchmarks/DEPTH.md#elixir-module-calls) requires
nine exact destinations by module, definition line and arity, including
the pipe argument and repeated calls. No call may be invented for a
capture, dynamic receiver or private remote function. These tests and
ten sync/rebuild states pass. Broader Elixir coverage remains open:
macro expansion, dynamic dispatch, defaults and multi-clause functions.

### JL-IMPORT · #29 · missing Julia callers and ambiguous imports

On macOS ARM64, 0175cd7 ignored the [Julia fixture](../tests/fixtures/julia/cart.jl).
The first 130 worker recovered its eight direct sites but also linked
[an ambiguous call](../tests/fixtures/julia/conflict.jl) to A.cost.
Julia rejected the call: B also exports cost, with a different arity.
A wrong edge can misdirect impact analysis. Require the qualified call
only, then both calls when B stops exporting cost, then only the
qualified call after restoration. Format 130 checks exports before
matching argument counts. These [regressions](../benchmarks/DEPTH.md#julia-module-calls)
pass. General dispatch, package environments, nested modules and
dynamic includes remain open.

### HS-IMPORT · #29 · missing Haskell callers

On macOS ARM64, 5ca5052 did not register .hs files. Index the
[Cart module](../tests/fixtures/haskell/Cart.hs) and its provider.
All eight direct applications were absent, making callers invisible.
Format 131 checks module identity, import and export lists, shadowing
and supplied argument counts. Require all eight sites, no edges for
the partial application or the four local shadows, and no guessed
provider on conflict. [The fixture](../benchmarks/DEPTH.md#haskell-module-calls)
passes, including nine edit states compared with clean rebuilds.
Package identity, re-exports, operators and complex bindings remain open.

### FS-ALIAS · #29 · missing F# modules and short abbreviations

On macOS ARM64, 26ac2ad ignored both [F# files](../tests/fixtures/fsharp/Cart.fs).
The first 132 worker resolved eight direct calls but lost the target
after changing `module R = Billing.Fees` to `module R = Other`.
The parser classified the short form as a module definition. An
unrelated R could then receive the call. Accept the single-name
abbreviation shape separately. Require an exact retarget despite
the R decoy and no private, partial, dynamic or duplicate-provider
targets. [Ten states](../benchmarks/DEPTH.md#fsharp-module-calls)
matched clean rebuilds. Project membership, compile order and nested
modules remain unverified outside the controlled fixtures.

### BREADTH-LINK · #29 · qualified references without edges

On macOS ARM64 with the measured format 132 pair, index the seven
incomplete projects in the [duplicate layout](../benchmarks/breadth-v132.csv).
Each has three indexed files, no diagnostics and one local call edge.
The two external sites are present as qualified call references in
each database. None became edges. Discovery alone cannot fix this.
Inspect ownership and visibility before making any change. Local
reproduction and raw facts: `.build/fsharp132/inspect3.sh` and
`inspect3/results.json`.

- Erlang: [format 133](../benchmarks/DEPTH.md#erlang-module-calls)
  restores both sites by checking explicit exports and arity. The
  separate compiler fixture matches 5/5 direct calls without promoting
  a capture. Preprocessing and runtime dispatch remain open.
- C# and VB.NET: [format 135](../benchmarks/DEPTH.md#c-and-vb-module-calls)
  restores both static sites per language. See NET-RECEIVER below
  for missing instance targets and unresolved compilation boundaries.
- Pascal: [format 134](../benchmarks/DEPTH.md#pascal-empty-argument-lists)
  restores both sites. On macOS ARM64, d594184 dropped all four
  orders-unit calls. The mode-only fix found 1/4 and still missed
  three inherited calls with empty parentheses. The argument node
  is absent, not unknown. Checking explicit call syntax recovers 4/4
  unit and 6/6 inheritance sites. Preserve both compiler controls and
  reject private targets. Includes and conditionals remain open.
- Solidity: [format 136](../benchmarks/DEPTH.md#solidity-named-imports)
  restores both sites via named imports, relative paths and library
  visibility. See SOL-PARTIAL and SOL-RESULT below for two failures
  that passed the panel.
- R: [format 137](../benchmarks/DEPTH.md#r-source-environments) recovers both calls through an explicit environment. General dynamic loads and parameter receivers remain open.
- Swift: require same-module evidence and keep the no-manifest case
  separate. Do not join unrelated same-named types.

Require both external calls with correct owners, no false targets,
preserved local and noncall controls and rebuild-equivalent edits
per supported case. Keep ambiguous project boundaries unresolved.

### PY-WAL-READ · diagnostic tooling · cold SQLite reads

On macOS ARM64 with Python SQLite 3.54.0, an initial URI mode=ro
inspection of a closed WAL database without sidecars returned
SQLITE_CANTOPEN. Two unrelated plain SQLite controls reproduced
the failure after copying their checkpointed database alone. Native
status and Node 24 read-only SQLite access succeeded on fresh indexes.
This is not evidence that SDK-OPEN regressed. Never infer missing
relationships from an open failure or bypass live consistency checks.
For this audit only, normal SQLite connections read disposable test
indexes. Retain the failed probes and require successful cold read-only
access before relying on this Python configuration for live diagnostics.
Local controls: `.build/fsharp132/{readonly,rocheck,single}.sh`.

### NET-RECEIVER · #29 · unresolved .NET instance targets

On macOS ARM64, index [Cart and Rates](../tests/fixtures/dotnet) for
one language, then replace Cart with Hidden. Compare the direct and
virtual calls with the [Roslyn trace](../benchmarks/DEPTH.md#c-and-vb-module-calls).
Format 134 missed all eight static targets. The first 135 worker
recovered them but treated four escaped identifiers as static
receivers. The corrected 135 worker preserves the eight static
calls and removes those four false positives. It still omits seven
interface destinations and one concrete instance destination. The
resolver currently records shadowing but not the binding's type.

Keep open: preserve all static and capture controls, bind the seven
contracts separately from concrete implementations, and recover the
one Provider call without inventing dispatch. Require matching clean
and incremental results across parameter and local type changes.
Separate project membership, overloads and conditional compilation
remain unverified. Empty caller sets are not evidence of disuse.

### NET-RAZOR · #31 · embedded reader regression in rejected worker

On macOS ARM64, the first 135 worker failed both embedded cases in
`test_dotnet_razor_embedded_methods_keep_component_ownership` with
`bad ref`. Private standalone C# tags leaked into the Razor decoder,
dropping six relationships in the depth comparison. The corrected
worker emits these tags only for standalone source files. Both
component methods and all six depth exports match format 134.
Retain this regression check on future walker changes. This does
not establish full Razor parity.

### SWIFT-TUPLE · #29 · numeric tuple positions look like named callers

On ARM64 macOS in formats 134 and 135, index [slots.swift](../benchmarks/fixtures/upstream135/slots.swift)
and inspect the call references on lines 5 and 6. Swift 6.4.4 identifies
tuple element expressions 0 and 1. Bloodgraph also records `.0` and
`(operations().1)` as named calls. These did not become resolved edges,
but pollute unresolved-call evidence. Suppress numeric tuple positions
at extraction, including parenthesized positions, without dropping the
two operations calls, two input calls or ordinary chained methods. Require
sync and rebuild agreement. Compare upstream c86583da0a separately.

**Format 139:** [Compiler and graph check](../benchmarks/DEPTH.md#swift-tuple-invocations)
distinguishes tuple invocations from named calls. The four bad references
in the extended regression are gone. Matching a runtime function value
to a declaration is still outside this fix.

### CPP-LINKAGE-ALIAS · #31 · lost or misclassified C++ aliases

On the same versions and host, index [aliases.cpp](../benchmarks/fixtures/upstream135/aliases.cpp).
Apple Clang 21 recognizes Ticket and Counter as aliases. Bloodgraph
loses Ticket and calls Counter a variable. Normal remains a type alias.
The unbraced language-linkage form is the distinguishing input.
Both files above index without diagnostics. Check the preparse path
against upstream 49c638510b. Require three aliases at their original
positions, no false variable, unchanged function extraction, and
negative cases for macros, strings, comments and lookalike names.
Verify incremental edits against rebuilds. Local evidence for both
findings: `.build/dotnet135/compat.log` and `compat/`.

**Format 140:** The [three original aliases and seven extended aliases](../benchmarks/DEPTH.md#cpp-linkage-aliases)
now match Clang. A tree-based retry avoids changing macros and examples
inside strings. The original cases pass, not general C++ coverage.

### CPP-DECLARATIONS · #31 · declarations absent from symbol search

On macOS ARM64, index the [extended fixture](../tests/fixtures/linkage-aliases/aliases.cpp).
Clang 21 identifies a prototype on line 7 and a pointer variable on line
11. Neither 139, 140 nor the two pins emit either as a symbol. Name-only
search can miss both. The declaration path, not alias recovery, needs
investigation. Check whether each omission is intentional. Test pointers
with and without raw strings, plus prototypes alone and paired with
definitions. Require accurate source locations and no duplicate runtime
targets across sync and rebuild before claiming coverage. Evidence:
[paired rows](../benchmarks/cpp-linkage-v140.jsonl). No fix claimed.

A second Clang control confirmed a broader problem. In 139 and 140,
none of eight file-scope variables appeared, including a scalar, a bare
pointer, initialized pointers, a function pointer and a multi-declarator.
The C++ variable path visits only direct identifier children, unlike C.
Follow declarator fields without traversing initializer expressions.
Never bind calls to a variable solely because it has the same name.
Keep prototypes separate from definitions. Local control:
`.build/aliases140/decl/forms.cpp`, compiler dump and `decl.log`.

**Format 141:** The [eight file variables](../benchmarks/DEPTH.md#cpp-file-variables)
and the pointer on line 11 of the alias fixture now appear. Prototypes
still lack independent searchable declarations. Do not equate that
gap with failure to find the definition when both are present.

### OBJCPP-CALLS · #29 · missing qualified and pointer calls

On ARM64 macOS in 140 and 141, index the development pin's
[Objective-C++ fixture](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/__tests__/fixtures/kernel-parity/objcpp-shapes.mm).
Check outgoing calls from lines 61 and 155 to `shapes::detail::twice`
on 26. Both pins find them, Bloodgraph does not. At 143, the receiver
is the Engine pointer declared on 134. Neither pin attributes the call
to the correct method. Format 141 fixes construction ownership at 138
but still lacks the call to `increment` on 34. Impact results can omit
these three callers. A split-language ownership repair alone is not
enough. Check qualified reference extraction and receiver binding
separately. Require all three exact destinations, no calls from
`numbers`, and sync/rebuild agreement through provider renames.
[Site review](../benchmarks/DEPTH.md#why-agreement-fell). Evidence:
`.build/variables141/owners/` and `peer.log`. Open.

**Format 141 reduction:** Index [calc.cpp](../benchmarks/fixtures/qualified141/calc.cpp)
and [calc.mm](../benchmarks/fixtures/qualified141/calc.mm) in separate
empty projects. Apple Clang 21 resolves the two qualified calls on
10–11 to line 3 and the pointer call on 12 to line 7 in both.
In the .mm file, line 21 also targets line 7. Format 141 stores the
correct reference names and owners yet produces **0/3 and 0/4** edges.
Both pins resolve 3/3 and 3/4 respectively. This is a binding gap,
not a failure to find the call syntax. Require all seven across the
two builds, no cross-file string matches and no guessed overloads.
Preserve the distinction between declared pointer type and dynamic
dispatch. Local Clang dumps, reference rows and pin results:
`.build/variables141/qualified/`, `qualified.log`, `qualified_peers.log`.

**Format 142:** [All seven sites](../benchmarks/DEPTH.md#cpp-qualified-calls)
now match Clang without extras. Both pinned builds resolve six. In the
large fixture the calls at 61, 143 and 155 have the expected owners and
destinations. The reduced controls exercise provider edits, conflicts,
shadowing, class versus instance methods, arity and clean rebuilds.
Locally fixed for this scope only. General C++ dispatch remains open.

### JAVA-LOCAL-OWNER · #29 · package dispatch skips the caller's file

Reproduced on format 142, macOS ARM64. Index this as `shop/Tax.java`:

```java
package shop;
record Rate(int percent) { int adjusted() { return percent + 3; } }
class Tax { int charge(Rate r) { return r.percent() + r.adjusted(); } }
```

With `javac --release 17 -proc:none`, `javap -c shop.Tax` shows calls
to both Rate methods. Both CodeGraph pins find both edges. Bloodgraph
reports zero calls and no incomplete file. Replacing the record with a
plain final class defining the same two methods also gives 0/2. Adding
an unrelated record changes neither result. This can hide actual callers
from impact analysis.

The package join skips matches in the caller's file. The class variant
has both site and member facts. The record variant has the method and
implicit accessor symbols but no package member facts. Require 2/2 on
each variant, correct field versus accessor identity, no duplicate local
edges, no guessed receivers and sync/rebuild agreement across conflicts,
moves and repairs. Preserve Go and cross-file controls. Evidence:
`.build/records143/{probe,peer}.log` and the retained bytecode listings.

**Format 143:** All three cases passed 2/2, including both newline
conventions on upgrade. Provider edits, conflicts and moves passed in
`tests/test_typed_dispatch.py`. [Bytecode evidence](../benchmarks/DEPTH.md#java-record-calls).
Resolved for these fixtures. Generic and local types remain separate.

### JAVA-RECORD-ACCESSOR · #29 · missing implicit methods

The first format 143 worker on macOS ARM64 linked 4/6 calls in
[Example.java](../benchmarks/fixtures/java143/Example.java). A one-argument
overload suppressed the zero-argument accessor. A spread component was
skipped entirely. Both callers were missing from navigation. Require
all six bytecode targets, no extras and no backing fields as callees.
[ADR 174](adr/174.md) restored 6/6. The same-line Unicode test checks
explicit accessors, overloads and edits. Generic returns remain unproved.

### JAVA-OVERLOAD-CONTROL · #29 · valid sibling call excluded

On macOS ARM64 the first format 143 run failed test_java_overloads
on Other.wrap(int). The old expectation treated a valid sibling call
like an unresolved overload. Compiling a reduction without the invalid
unknown argument confirmed the call at line 7 targets line 9. The test
now requires this exact target and both prior overloads while rejecting
the unknown call. All 29 typed tests passed. This does not qualify
general overload selection.

### CPP-HEADER-ABI · #29 · C++ facts rejected in .h files

The first macOS ARM64 format 142 worker lost 43 declarations and 56
shared containment edges in the pinned `cpp-macro-methods.h`. Its parser
selected C++ from the contents, but the decoder used the C suffix
default and rejected private evidence rows. A header can disappear from
navigation after an otherwise successful change. The second worker uses
the actual parser language. Reproduce with the [typed header test](../tests/test_typed_dispatch.py)
and both depth matrices. Require the 43 declarations, unchanged diagnostics
and sync/rebuild agreement across C++ → C → C++ edits. All passed locally.
Evidence: `.build/qualified142/{header,depth,fixed}/`. Unrecognized header
dialects and macro expansion are not covered.

### SOL-PARTIAL · #29 · malformed provider still trusted

On macOS ARM64, the first 136 worker reported zero incomplete files
after replacing a library method body with `return ( ;`. The pinned
walker warned only if it recovered no symbols. That left a cross-file
call that looked valid. The worker now reports partial results and
excludes both damaged callers and providers from this join. Require
the [contract test](../tests/test_contracts.py) to preserve symbols,
withdraw the edge on either error, restore it on repair and match
rebuilds. Grammar gaps may also trigger a warning on valid syntax.

### SOL-RESULT · #29 · named result shadows an imported library

On the same host, both early 136 workers assigned `Cart::result` to
`Rates::fee` instead of `IFees::fee` in [Cart.sol](../tests/fixtures/solidity/shop/Cart.sol).
This misdirected callers despite a passing breadth panel. The walker
counted input parameters but ignored named returns. Bind both kinds
in the body without changing input arity. Require all seven
[compiler identities](../benchmarks/solidity-oracle.json) including
both interface declarations at their call sites. Branch-dependent
receiver flow and runtime implementations are outside this check.

### R-ORDER · #29 · later assignment steals an earlier script call

On macOS ARM64, 35a5689 and the first 137 worker bound both calls in
`abs(-2); abs <- function(x) x; abs(-3)` to the new function. Only
the second can use it. The generic local join lacked script ordering.
The decoder now keeps the earlier reference out of that join. Require
one correct edge for both line layouts and after removing the early
call. The [contract](../tests/test_contracts.py) also checks rebuilds.
General delayed evaluation and conditional assignments remain open.

### R-PARTIAL · #29 · damaged provider silently loses incoming calls

On the same host, append `bad <- function(` to the [provider](../tests/fixtures/r/lib/billing.R).
The second 137 worker correctly withdrew three calls but showed zero
incomplete files because the parser recovered symbols. Warn on partial
R trees. Require one damaged file, both unaffected calls, all five
calls after repair and rebuild-equivalent graphs. A parser warning
cannot diagnose every runtime error. See the [replay](../benchmarks/DEPTH.md#r-source-environments).

### SWIFT-STATIC · #29 · static call missing even with a known target

Format 137 on macOS ARM64, Swift 6.4.4. In the [two-target manifest](../benchmarks/swift_targets.py)
put `struct Basket { static func sum() -> Int { 12 } }` and
`struct Discount { func sum() -> Int { 1 } }` in Core/Prices.swift.
Give Other its own Basket. In Core/Client.swift compare
`func run() -> Int { Basket.sum() }`, an unapplied `Basket.sum`
and `func local(_ Basket: Discount) -> Int { Basket.sum() }`.
The typed AST selects Core's static method, a value read and
Discount's instance method respectively. Bloodgraph retained only
the last call. Both invocations have the same raw reference text;
the SwiftPM join accepts parameter facts, not static ones.

Require both exact calls, no call for the read, no leakage from Other,
and clean equivalence on edits, manifest removal and restoration.
Add a separate static role and check type shadowing. Do not credit
this as fixing the source-only review case without module evidence.
Local reproduction with explicit returns: `.build/r137/swift.sh`,
`swift.log` and `swift/ast`.

**Format 138:** The [SwiftPM controls](../benchmarks/DEPTH.md#swift-static-receivers)
now pass, including the negative read, shadowed parameters and manifest
changes. Both missed calls in the unchanged review are still open:
the indexers there receive neither the manifest nor a compiler file list.

### SWIFT-ARITH · #29 · missing right operand

On macOS ARM64, the first 138 worker found only one call in
`Basket.sum() + Basket.sum()`. The grammar attached the final suffix
to the whole sum. The second worker used the right operand as the
site. Require both occurrences on line 4 and the correct lines for
both operands in [mixed](../tests/fixtures/swift-static/Sources/Core/Client.swift).
The third worker retains all 13 calls and no edge for the method
value. Other operators and chained expressions remain unqualified.

### SWIFT-DUAL · #29 · one method name has two receiver roles

On the same host, index [the dual fixture](../tests/fixtures/swift-dual)
with 3eff9a0 or the second 138 worker. Both found 0/4 because one
qualified-name slot cannot distinguish a static and instance method
on the same type. Swift 6.4.4 selects the declarations on lines 2
and 3 separately. Require all four destinations, including two on
one line, and correct retraction on role changes. The third worker
passes with [separate slots](adr/169.md). Ambiguous same-role overloads
remain unresolved.

### JAVA-PARAMETERIZED-RECEIVER · #29 · generic parameter calls

Open on format 143, macOS ARM64. Declare a package-local
`record Pair<A,B>(A first,B second) { A left(){return first;} }`.
In a sibling class call left() and first() on a Pair<String,Integer>
parameter and second() on Pair<?,?>. Java 17 bytecode shows three
virtual invocations. The index has all three member facts, zero sites,
zero calls and zero incomplete files. Caller and impact queries can miss
all three. The parameter filter accepts only type_identifier.

Check the nominal owner and its generic arity without pretending to
infer substituted argument or result types. Require 3/3 with no extras,
wrong arity, arrays, shadowing and imports excluded, and clean rebuild
agreement on provider edits. Evidence: `.build/records143/generic/`.

**Format 144:** [3/3 exact, no extras](../benchmarks/DEPTH.md#java-parameterized-receivers).
The method site now carries the declared owner's type argument count.
Provider changes, conflicting arities, imports, arrays, shadowing and
four format upgrades passed. Resolved for simple nominal receivers.
Bounds, method type substitution and runtime overrides remain unverified.

### JAVA-LOCAL-TYPE · #29 · invisible block-local record methods

Format 144 on macOS ARM64 indexed all methods in [Locals.java](../benchmarks/fixtures/java145/Locals.java)
but missed five calls, including a repeated call. Local declarations
did not participate in the package join. Format 145 resolves all five
at the declaration's scope. Four format upgrades matched clean builds.
The earlier package-scope test omitted a valid Other.load confirmed
with javap. It now requires both parameter and local calls to Other,
never the unrelated static namesake. No runtime target is implied.

### JAVA-ENCLOSING-TYPE · #29 · qualified construction selected a namesake

The first macOS ARM64 145 candidate treated host.new Item() as new Item()
in [Nested.java](../benchmarks/fixtures/java145/Nested.java). The index
pointed to the package type, unlike the compiler's Outer$Item. Require
the typed outer parameter and no unqualified fallback. The corrected
worker passed 6/6 without extras, including field and shadow controls.
Qualified construction from an arbitrary expression remains unsupported.

### JAVA-SWITCH-OWNER · #29 · colon group skipped in lexical lookup

The second 145 candidate on macOS ARM64 selected line 2 rather than
line 7 in [Choice.java](../benchmarks/fixtures/java145/Choice.java).
A colon label is not a new block. Using the enclosing switch for scope
restored the compiler target. Braced and unbraced calls, removal and
restoration passed with rebuild equivalence. Evidence for the three
cases: [bytecode and comparisons](../benchmarks/DEPTH.md#java-local-and-nested-types).

### README-MOTION · launch animation stopped after one pass

On the format 144 README, the animation ran for 4.6 seconds. Late
frames in WebKit 26.4 and Firefox 150.0.2 matched, and the chart was
static. Format 145 uses looping SVG highlights with still alternatives.
Frame checks after five seconds showed motion in both engines and no
change with reduced motion. The explorer passed all six comparisons at
two widths per engine. Actual Safari settings and GitHub image caching
may differ. Local evidence: `.build/local145/web/`.

Two hidden macOS WKWebView probes returned identical snapshots.
With the test view visible, the graph and chart each had four distinct
frames at 1.0, 2.4, 6.1 and 7.3 seconds. A preview also caught a lost
graph stroke style. Both the moving and still versions now carry explicit
stroke and fill attributes, checked by the asset tests.

### README-STALE-CHART · public page loaded the previous SVG

After the first 145 homepage push, a fresh WebKit session fetching the
branch URL got the old 2,035-byte static chart. All nine samples matched,
while another request returned the new 2,760-byte SVG. The server sent
a five-minute cache lifetime. Pin the homepage picture sources to the
verified development SHA and check the actual public response and frames.
The [renderer](../scripts/readme_home.py) updates both still and moving
URLs. Relative paths in a development checkout stay usable offline.

### JAVA-STATIC-FIELD · calls through a constant disappeared (#29)

Format 145 on macOS ARM64 found 0/3 calls in
[Constants.java](../benchmarks/fixtures/java146/Constants.java).
The method receiver was a field access, while the Java resolver
accepted only identifiers. This could hide callers of both methods and
record accessors. Format 146 checks the declared field type and owner.
Run [the compiler comparison](../benchmarks/DEPTH.md#java-static-field-receivers)
and `tests/test_typed_dispatch.py -k test_java_static_self_field`.
The reduced case passes: 3/3 calls, no extras, including both calls to
size. The shadow, array, duplicate and private-field controls matched
clean rebuilds. Keep cross-file fields, inheritance and longer chains
open. Neither an empty result nor an interface declaration proves a call.

### SDK-PAGE · repeated broad queries and memory cost (#35)

On macOS ARM64, b143027 repeated the ordered SQLite join on every
warm 64-result query. [Reproduce the two orders](../benchmarks/SDK.md#format-146-ranked-pages).
Revision 2 retains one bounded page and passes identity, mutation,
oversize, commit and close checks. Repeated 64-result p50 dropped
from 100–101 to 19–20 µs. Warm retained JS heap increased by about
24 KiB per reader on the 32-reader sample. Alternating queries did
not improve consistently. Eight-result p99 rose 0.750 µs in one order.
Keep peak memory, rotating-query costs and tail latency open. Require
both pins, equivalent responses and the existing per-metric gates
before claiming superiority. Do not remove ownership checks.

### README-REPLAY · a format number can refer to multiple SDKs

On format 146 the homepage renderer suggested the first format branch
to reproduce a later revision. That branch keeps the original SDK.
The renderer now gives the exact commit for a fresh clone. The homepage
test checks that the checkout command and evidence links agree.

### SDK-ROTATE · broad pages evict each other (#35)

Revision 2 (e52c61a, macOS ARM64) performed a third SQLite join on
A/B/A even when both sets fit. [Rotate the two rankings](../benchmarks/SDK.md#format-146-shared-page-budget).
Revision 3 passes the SQL-count, caller mutation, committed-change and
combined row/string eviction tests in `tests/sdk_ranking.cjs`. Paired
intervals favor 8 and 20 results. Two 64-result pages still miss.
Do not raise the budget without measuring retained and peak memory.

### SDK-ID · direct reads remain slower than both pins (#35)

Use [the ID and validation probes](../benchmarks/SDK.md#direct-comparison-with-both-pins).
On macOS ARM64 the format 146 revision 3 reader loses all 12 ID cells.
The 16.747 µs empty-batch probe shows that even without loading a node,
validation costs dominate a peer cache hit. Next investigate reducing
adapter crossings and repeated metadata allocation. Keep all ancestor,
identity, sidecar, owner, format and generation checks and rerun lifecycle
and concurrent-reader controls. Require all percentiles and CPU to meet
the existing targets, not just faster name search.

### SDK-MACOS · opt-in identity checks (#35)

Revision 3's repeated ancestor walk costs more at deeper roots.
[Revision 4](../benchmarks/SDK.md#format-146-macos-identity) reduces
hot ID latency with a kernel check. The original directory-open
experiment was slower at seven ancestors. The initial local addon
builds also differed by signing identifier. Two fixed-name rebuilds
matched. Positive access, ancestor and leaf symlink refusal, identity
mismatch and restoration passed locally. The first reader harness
stripped the opt-in flag when forking. Do not count that as native
coverage. The updated kit checks activation in every child.

All 12 direct ID cells remain red. Require equivalent results, original
checks, controlled-load replication, cross-platform fallback and
independent build verification. Do not ship the experimental binary.
