# Release goal: Bloodgraph v1.0.0

Build, test and optimize Bloodgraph until it is a reliable local replacement for CodeGraph. Work through all six milestones. **Do not stop at a runnable port, a successful benchmark or a release candidate.** Track evidence in [release issue #26](https://github.com/RobLe3/bloodgraph/issues/26). This goal defines the work; it does not start a background process.

## Next milestone: a fast, cloneable preview

Prioritize measured everyday performance now. Reuse earlier language
work; do not repeat deep audits by language. Run focused regressions
when a change affects a resolver, plus the normal build and smoke checks.
Compare identical inputs, graph rows, diagnostics and responses before
crediting any speed, CPU or memory improvement. Keep slow cases visible.

Use the [measured parser improvement](benchmarks/VEINS.md#bounded-parser-window)
for **0.1.0-alpha.2**, the interim source candidate for `main`.
Run `python3 -B scripts/release_version.py --preview 0.1.0-alpha.2`
and `make preview` on a clean checkout. The prerelease check must
reject mixed versions and cannot satisfy the stable gate.
A fresh default-branch clone must build from documented prerequisites,
index a disposable example, return the correct caller, follow an edit
and reopen without CodeGraph installed. Verify the SDK and MCP examples
separately. Document measured gains, limitations, supported environments
and rollback. Review the exact candidate and branch reconciliation with
the owner before promotion. This is a source preview, not v1.0, a tag,
an installer or authorization to switch clients.

## Language quality for v1

For v1.0, retain the [language review](benchmarks/DEPTH.md) and compiler
evidence. Preserve confirmed relationships by identity. Missing and
unsupported behavior remains on the release backlog, not a prerequisite
to starting performance work. A benchmark win cannot excuse lost
relationships, incorrect results or stale reads.

## How to continue

Read [PROGRESS.md](PROGRESS.md) and [ROADMAP.md](ROADMAP.md). Pick the next unverified requirement with satisfied dependencies. Reproduce the gap, implement the smallest useful fix, run `make test` and the relevant comparison, then record the tested commit, remaining differences and next action. Review changes and scan for secrets before each public checkpoint. Keep private reports, local indexes and user data out of Git.

Use Blood for the application core and documented native adapters where justified. The installed runtime must work without Node, forwarding to CodeGraph, hard-coded answers or simulated results. Preserve independent reference builds. When blocked, continue independent work. If nothing can proceed, record the blocker, evidence and exact decision or input needed to resume.

During active work, post inline progress bars every 15 minutes. Separate verified milestones from development accuracy and individual workload completion. Record the revision, checks and regressions in PROGRESS.md and #26. Recheck upstream documentation, source and behavior regularly. A timer or a completed benchmark does not close a gate.

## Engineering priorities after the format 108 review

Compiler and runtime evidence outrank competitor output. Preserve correctness,
compatibility and reliability while optimizing equivalent graphs. On the [reviewer's
40 projects](benchmarks/DEPTH.md#linux-review-of-format-108), require
at least 39/40 with all expected symbols and 29/40 complete projects
(CBM breadth). Preserve the [OCaml compiler controls](benchmarks/DEPTH.md#ocaml-compilation-units), including both layouts and the noncall. Retain the [Tcl command and variable distinction](benchmarks/DEPTH.md#tcl-script-visibility) through provider edits. Preserve [Bash source visibility](benchmarks/DEPTH.md#bash-script-visibility). Protect [Lua and Luau table calls](benchmarks/DEPTH.md#lua-and-luau-tables) in both layouts, including value reads and conflict recovery. Protect [Kotlin and Scala object calls](benchmarks/DEPTH.md#kotlin-and-scala-objects) and preserve [6/6 declared destinations](benchmarks/DEPTH.md#declared-jvm-receivers) per language alone and together with no extras. Preserve [Perl package calls](benchmarks/DEPTH.md#perl-package-calls), including duplicate calls and lexical shadowing. Retain [Clojure package and lexical visibility](benchmarks/DEPTH.md#clojure-namespace-calls). Preserve [Zig module visibility](benchmarks/DEPTH.md#zig-module-calls), including private changes and forwarding. Preserve [CFScript query boundaries](benchmarks/FRAMEWORKS.md#cfscript-query-boundaries) through sync and rebuild. Protect [Fortran module procedures](benchmarks/DEPTH.md#fortran-module-calls), including private visibility and nested shadowing. Protect [Elixir calls](benchmarks/DEPTH.md#elixir-module-calls), including pipelines, arity and capture negatives. Protect [Julia name resolution](benchmarks/DEPTH.md#julia-module-calls) before method selection. Protect [Haskell name resolution](benchmarks/DEPTH.md#haskell-module-calls) and partial-application controls. Protect [F# module aliases and pipelines](benchmarks/DEPTH.md#fsharp-module-calls). Protect [Erlang arity and module identity](benchmarks/DEPTH.md#erlang-module-calls). Protect [ObjFPC unit visibility and empty calls](benchmarks/DEPTH.md#pascal-empty-argument-lists). Protect [C# and VB.NET static targets](benchmarks/DEPTH.md#c-and-vb-module-calls), escaped receiver shadows and embedded Razor methods. Protect [Solidity import aliases and named results](benchmarks/DEPTH.md#solidity-named-imports), including partial-tree recovery. Preserve [R source environments](benchmarks/DEPTH.md#r-source-environments), script order, shadowing and repair. Keep [Swift static and instance calls](benchmarks/DEPTH.md#swift-static-receivers) distinct, including calls with the same spelling and line. Protect [tuple invocations](benchmarks/DEPTH.md#swift-tuple-invocations) and the calls inside them. Protect [C++ linkage aliases](benchmarks/DEPTH.md#cpp-linkage-aliases) without changing function edges. Protect [file variables and Objective-C++ ownership](benchmarks/DEPTH.md#cpp-file-variables). Preserve the [qualified C++ sites](benchmarks/DEPTH.md#cpp-qualified-calls), including caller identity after the Objective-C++ merge. Preserve the [Java sibling and record controls](benchmarks/DEPTH.md#java-record-calls) with no extra calls. Protect [parameterized receivers](benchmarks/DEPTH.md#java-parameterized-receivers) across arity changes. Preserve [Java local and nested destinations](benchmarks/DEPTH.md#java-local-and-nested-types) by identity. Keep [static field calls](benchmarks/DEPTH.md#java-static-field-receivers) separate from interface declarations. Run the [Quickcheck guard](benchmarks/QUICKCHECK.md) on built candidates and both layouts before retaining a checkpoint. Exceed CBM on semantic quality. Compare speed, CPU
and storage to Veins and compatibility and SDK latency to both
CodeGraph pins. Preserve Bloodgraph's JS/TS identities and memory
advantages. Historical scores guide triage, not release claims.
Keep the stricter release thresholds and reproduce every claimed gain. Check [repeated and rotating SDK searches](benchmarks/SDK.md#format-146-shared-page-budget) separately, including retained memory. Keep [optional SDK checks](benchmarks/SDK.md#format-146-macos-identity) distinct from portable reader qualification.

Preserve ordered [caller and callee walks](benchmarks/SDK.md#format-146-dense-neighbors) across commits. Measure repeated and disjoint frontiers separately.

Check [context bytes and timing](benchmarks/CONTEXT.md) separately for both formats, with and without source. A renderer improvement is not a CLI win.

## Make each verified format available for benchmarking

After each verified development format, push the **tested commit** to both
`checkpoints/format-N` (fixed) and `checkpoints/latest` (fast-forward only).
This is the owner's standing instruction for this checkout, not a release.
Keep earlier format branches fixed. For a later verified revision of the
same format, use a new suffix such as `format-N-r2` and advance `latest`.

Before pushing, check the destination, previous checkpoint ancestry, diff,
workflow triggers and open pull requests. Stop if a push could run Actions.
Run the portable controls in [.github/workflows/controls.yml](.github/workflows/controls.yml)
locally on a disposable Git archive, plus redacted Gitleaks scans of that tree
and all new commits. Keep the results locally. Never push a failed candidate.

Use one atomic push with explicit refs, no force and no automatic tags.
Verify both full SHAs with `git ls-remote --heads origin` and report the
format, commit and branch. If blocked, record the last verified remote SHA
and local gap. Do not update `main`, issues, tags, releases or client settings
or run hosted CI under this instruction.

## Promote the verified stable version to main

At the stable milestone, update `main` to the latest reviewed stable
version, not to whichever development checkpoint is newest. Until the owner
approves a specific interim or stable candidate, keep implementation
changes on checkpoint branches. Homepage updates are documentation only.
For an approved preview, identify the prerelease consistently in source,
CLI, SDK and README. Do not run the stable gate against a prerelease as
if it were a stable version.

For v1.0.0, run `python3 -B scripts/release_version.py --stable 1.0.0`
with Python 3.11+ on the exact candidate and again on the resulting
`main` checkout. Require agreement across the Blood package, CLI source,
worker manifest, lockfile and Node SDK. Verify `dist/bloodgraph --version`
prints exactly `1.0.0` on each built and installed artifact. Use the actual
approved X.Y.Z for any earlier stable milestone. Neither an index format
increment nor matching metadata alone authorizes promotion.

Before release approval, compare the remote main tip with the candidate.
Preserve homepage and other branch-only changes. If histories diverge,
prepare the reconciliation locally **before** final qualification, remove
the older-source notice and verify the resulting exact commit. Include
the expected old and new main SHAs and workflow triggers in the approval
request. Never force-push or trigger Actions without authorization.
Stop and recheck if either tip moves. After promotion verify remote main,
the reviewed tree, the default-branch README and an isolated fresh clone.
The separate published-install checks still apply before closing #26.

## Production issue tracking

While remote changes are restricted, keep [local issue drafts](docs/BLOCKERS.md) and evidence instead. Do not update GitHub, trigger hosted CI or publish without explicit owner approval.

Use the [queue under #26](https://github.com/RobLe3/bloodgraph/issues/26#issuecomment-8248048725). For each new blocker, search existing reports, update a matching issue or open a separate [production gap](.github/ISSUE_TEMPLATE/production-gap.md). Attach each new production blocker directly to #26 as a GitHub sub-issue. Use a `P0 ·` or `P1 ·` title so the [monitor](scripts/progress.py) can group it. Keep links to related defects and evidence on the issue. Keep unresolved regressions open even after another trial passes. The [public sample and proposed pilot](docs/DAILY.md) have different authorization and acceptance criteria.

## Keep documentation current

Update the [README](README.md) and affected CLI, SDK, compatibility, migration and troubleshooting guides in the same checkpoint as a behavior change. Show the commands a user can run, the expected result, prerequisites, known limits and any index upgrade or rollback steps. Check examples in disposable workspaces and verify local links. Keep historical results tied to their tested revisions. Link new evidence in [PROGRESS.md](PROGRESS.md) and issue #26 rather than presenting earlier runs as candidate results.

When language support or performance improves, update the README and
its matching figures in the verified checkpoint. For speed claims give
the baseline, metric, workload and matched coverage. Keep the historical
launch numbers separate. Refresh the public README with the same evidence
under the owner's documentation-only instruction. Keep the guide for the
actual source on main. Never promote code, trigger Actions or change other
files on main as part of a README update.

## Release gates

1. **M1 — Reproducible port.** Complete all [M1 checks](ROADMAP.md). Rebuild from a clean checkout and run the three-repository, 120-question comparison against both pinned CodeGraph references. Report losses as well as wins.
2. **M2 — Correctness under load.** Test the 400-question corpus with a protected 100-question holdout. Verify graph resolution, source fidelity, bounded context, warm MCP performance and one- and eight-client workloads. Require 30/30 small edits visible within two seconds, no silent stale answers and rebuild-equivalent graphs after moves or deletions.
3. **M3 — Session continuity.** Verify compatibility schemas, read-only snapshot import into separate storage, simultaneous operation, authorized cooperative handoff, reconnects and rollback. Test same-root success and cross-root denial. Never take over live sockets or infer retained context from an index. Re-serve source when continuity cannot be proven.
4. **M4 — Language qualification.** Score TypeScript, TSX, JavaScript, JSX, Rust, Blood and Ruby individually. Separate application and vendor code. Verify Rust modules, traits and methods, and Blood namespaces, generics, services, effects and layers against independent fixtures and compiler evidence.
5. **M5 — Competitive performance.** Validate framework and embedded-source support. Apply the [benchmark protocol](benchmarks/README.md) against CodeGraph on matched hardware and workloads. Use the supplied Veins and Codebase Memory results as historical targets for independently scored tasks. Exact reproduction of those two tools is not required. Report coverage and shortfalls; do not claim a head-to-head win from different workloads. Halve elapsed time, CPU and remaining errors against the strongest eligible reference per metric. Reduce memory, storage and equivalent output size by 30%. Match perfect scores. Missing evidence, unequal freshness and pooled wins cannot satisfy a gate.
6. **M6 — Release candidate.** Test the CLI, MCP, SDK, viewer and editor integrations. Publish the proposed support matrix for review. Verify clean installation, upgrades, uninstallation and rollback on each claimed platform. Reproduce the candidate from pinned sources. Prepare checksums, dependency and license notices, migration instructions, release notes, known limitations and a test report. Resolve all release-blocking defects.

## Finish line

Present the exact candidate revision and evidence for owner approval. Do not waive a failed gate, tag or publish a release, replace an installation or change client registrations without explicit approval. If approved for release, publish only the reviewed artifacts, verify their checksums and smoke-test a fresh installation. Close the tracker only after that verification. Otherwise record **awaiting approval**, not **released**.

## Upstream review

Before closing each milestone, run the [CodeGraph drift and parity review](docs/PARITY.md). Review upstream README and source changes independently, retain the pinned comparisons and track any new replacement gaps in issue #26. A clean inventory check cannot close a behavior or performance gate.

## M5 receiver acceptance and pilot order

On the frozen [method and bound-function control](benchmarks/RECEIVERS.md), require at least 2,925/3,066 Microsoft TS, 5,002/5,040 CodeGraph TS, 3,105/3,116 Excalidraw TS, 1,091/1,121 Excalidraw TSX and 187/188 Commander JS exact. Preserve every previous correct answer by identity, including 1,121/1,121 TSX and 188/188 vendor JS. Require [eight loss-free groups](benchmarks/preservation-v86.csv) without new competing targets. Audit changes outside the controls and verify new unseen samples. Keep [parameter identity](benchmarks/RECEIVERS.md#defaulted-callbacks-v57) separate from runtime dispatch. These floors supplement the competitive gates; they never replace them.

Run [both receiver checks](benchmarks/RECEIVERS.md#typed-locals-and-captured-parameters-v43) against the preceding verified pair. Use `call_delta.py --preservation` for exact site identity, then inspect the full delta without that flag. A net gain does not offset a lost answer. Use the [expression audit](benchmarks/RECEIVERS.md#asserted-selections-and-factory-results-on-format-68) for multi-call lines without promoting those lines to single-call matches. Verify both positive and negative [static versus instance calls](benchmarks/RECEIVERS.md#inline-parameters-and-imported-constants-v53) after sync. For [indexed fields and inherited instances](benchmarks/RECEIVERS.md#nested-bindings-and-inherited-instances-v54), keep secondary arrow-binding diagnostics separate from the primary signature audit. Check [destructuring](benchmarks/RECEIVERS.md#destructured-results-v52) against both site and development-query identities. Recheck [guarded alternatives](benchmarks/RECEIVERS.md#guarded-reassignment-v51) when changing factory or field resolution. Keep [field origins](benchmarks/RECEIVERS.md#scope-and-field-evidence-v50) separate from selected signatures and verified runtime behavior. Investigate removals and ambiguous additions outside the selected controls as well.

Compare both single-pass [development replays](benchmarks/SEMANTIC.md#preserving-development-answers) by question identity. Check scoped and unscoped neighbors and recursion separately. A total can conceal a lost answer.

Prioritize a macOS ARM64 side-by-side pilot. Verify freshness, coexistence, recovery and rollback before any proposed cutover. Then complete cross-platform validation. No installation switch, client change, release or tag without explicit owner approval.

Keep [Rust contract navigation and runtime calls](benchmarks/DEPTH.md#rust-site-review-v56) separate in every new endpoint review. Retain the full inventory when classifying unsupported syntax.

Compare cold costs against both pins. When a historical comparison suggests a slowdown, [alternate the two recorded binary pairs](benchmarks/COLD.md#did-cold-cost-change-since-96ce6f2) before attributing it to a change. Check each graph's call inventory separately. Keep [nested CFML query tests](benchmarks/FRAMEWORKS.md#nested-cfml-sql-expressions-v55) distinct from call resolution and full malformed-source recovery.

On the [live edit matrix](benchmarks/EDITS.md), require 30/30 correct edits in strictly less than two seconds **in every workload**, continued use of all clients and nine matching rebuilds. Repeat the [concurrent-load control](benchmarks/EDITS.md#dense-publication-and-controlled-load) separately. Require a live build and index process throughout every timed edit. Preserve failed runs. Keep single-cell load replays separate from full matrices in the progress monitor. Compare elapsed time and CPU with alternating build order for contested paths. A faster explicit sync cannot stand in for freshness on a live connection.

## Language depth evidence

Require [the review controls](benchmarks/AGENT-REVIEW.md): 1,024/1,024 imported CPython pairs on all 684 exact files, local identities preserved, 18/18 external and 9/9 local targets in both layouts without extras. Track partial replays separately.

Verify [unresolved import counts](benchmarks/PYTHON.md#empty-caller-diagnostics) and their rollback separately from extraction status. Neither a zero count nor an empty caller list permits automatic removal.

Preserve [Python rebinding identities](benchmarks/PYTHON.md#python-rebindings): 12/12 calls, four clear noncalls and no extras in each of initial, swapped, clean and restored states.

Keep both [Python controls](benchmarks/PYTHON.md) separate. Require 500/500 imported and 1,500/1,500 total calls on each, no extras, the eight review variations, eight local imports and eight same-file positives. Verify negative bindings, caller/callee/impact and traversal, live recovery and sync/rebuild equivalence. No empty result or diagnostic count establishes non-use. Preserve the [four recovered references per pin and damaged-source checks](benchmarks/PYTHON.md#value-references-and-syntax-recovery) separately from the invocation gate. Retain the [single-root namespace controls](benchmarks/PYTHON.md#single-root-namespace-packages), including ordinary-file precedence, under the same caller and rebuild checks. Test any additional search roots separately. Preserve [scope ownership](benchmarks/PYTHON.md#python-scope-ownership) by caller and destination, including negative cases after rebinding.

Keep language-specific parser checks such as the [Ripper comparison](benchmarks/DEPTH.md#ruby-quoted-appends) separate from runtime dispatch and independent qualification. Use the [README-driven language audit](benchmarks/DEPTH.md) alongside the seven M4 controls. Treat discovery, declaration recovery, directed links, framework behavior, edits and performance as separate questions. Document each difference against both pins. A single correct example or two empty graphs cannot establish language parity. Recheck repaired cases on new independent projects before release qualification.

Check occurrence counts and caller ownership before crediting a shared endpoint. The [Dart site audit](benchmarks/DEPTH.md#dart-construction-sites-on-format-64) shows how a missing or duplicated construction can hide behind a matching endpoint. Preserve the [Dart library controls](benchmarks/DEPTH.md#dart-library-calls), including private, hidden, ambiguous and shadowed names. Check [Pascal unit precedence and privacy](benchmarks/DEPTH.md#pascal-unit-visibility) separately from runtime method dispatch. Resolve language quality and breadth before prioritizing lower compute and memory costs. All performance thresholds still apply.

Retain all 35/35 simple language controls and 18/18 directed dispatch controls, plus separate Blood coverage. Require zero unexplained graph differences. For every language, verify representative application and vendor projects, cross-file resolution, edits and recovery on malformed input. Keep historical controls separate from new independent evaluation.

## Budgeted diagnostics

Use the [language kit](benchmarks/LANGUAGE-KIT.md) to localize a specific cost or wrong answer. Run a small matched control and treatment first. Avoid multi-day sweeps. Record omissions and leave any gate that needs more evidence open. Keep the candidate frozen during baseline collection. No publication, hosted CI or remote issue changes during this local diagnostic.

For [workspace imports](benchmarks/WORKSPACES.md#format-58-replay), require equal metadata on both sides of any comparison. Preserve the frozen source-only results separately. Check remapping, removal and fresh rebuilds as well as added and lost endpoints.

Preserve compiler-supported [workspace additions](benchmarks/WORKSPACES.md#nested-receiver-audit-on-format-60) by file, line, destination and multiplicity. Distinguish a callable binding from a selected method body and an actual runtime receiver. Never substitute one for the other in the score.

## Optimization checks

Rescore raw load records against the tested pair and launcher with [stress_review.py](benchmarks/stress_review.py). Verify recovery with connected readers after interrupted writes, independently of the load replay.

Keep [maximum-load](benchmarks/EDITS.md#maximum-load-on-format-59) and staggered reproductions separate. Require two concurrent builds and two indexing jobs throughout each maximum-load edit. A child exiting mid-edit invalidates that coverage, not the deadline evidence.

Keep diagnostics separate from qualification. [Phase traces](benchmarks/EDITS.md#format-61-maximum-load-profile) identify where time went, but the uninstrumented binary intended for use must pass every workload. [Upgrade controls](docs/SUPPORT.md#rehearsing-a-failed-migration-and-same-format-fallback) must include both rejection of a damaged owner record and successful recovery with the original identity.

For changes intended to preserve the graph, run [row equivalence](benchmarks/graph_equivalence.py) against the preceding verified pair, including the language matrix. Compare stored rows with multiplicity, not only graph sizes. Check [allocation](benchmarks/storage_cost.py), timing, answers and live edits separately. A smaller fresh file does not establish a smaller upgraded index. If a small effect changes direction, reverse which build starts the alternating trials and retain both series. [Reaudit linked edit pairs](benchmarks/EDITS.md#linked-edit-order-check-on-v57) before attributing a regression to a specific change.

Use [foreign target perturbations](benchmarks/DEPTH.md#all-26-cross-language-calls-v46) to investigate reference-only links. A disappearing link identifies name sensitivity, not which engine is correct. Keep actual mixed-language contracts separate from unrelated name collisions.
