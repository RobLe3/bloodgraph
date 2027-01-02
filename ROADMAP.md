# Roadmap

At every milestone, follow the [documentation checks](GOAL.md#keep-documentation-current). Update the README and affected guides with the implementation, not just before release.

## M1 — Benchmarkable TypeScript, Rust and Blood port

Every row needs executable evidence. A failed comparison is still a result; an unimplemented path is not a pass.

| ID | Deliverable | Verification |
|---|---|---|
| BG-001 | Public repository | Clean public clone and initial commit |
| BG-002 | Domain and architecture contracts | Review context map, decisions and invariants |
| BG-003 | Reference environments | Run release and pinned development builds |
| BG-004 | Blood build | Produce native executable from clean checkout |
| BG-005 | Workspace discovery | Compare paths, skips, ignores and worktrees |
| BG-006 | SQLite integration | Exercise WAL, FTS5, rollback and restart |
| BG-007 | Native kernel | Extract without Node installed |
| BG-008 | Extraction ABI | Validate version, sizes, bounds and symbols |
| BG-009 | TypeScript family | Index real TS, JS, TSX and JSX sources |
| BG-010 | Source coordinates | Compare Unicode, CRLF and same-line symbols |
| BG-011 | Graph persistence | Reopen and traverse committed edges |
| BG-012 | Module resolution | Resolve named imports, exports and aliases |
| BG-013 | Receiver resolution | Distinguish same-name methods on typed receivers |
| BG-014 | Traversal | Test callers, callees, impact and paths including cycles |
| BG-015 | Retrieval | Check exact, lexical and structural ranking |
| BG-016 | Context | Verify actual source and locations, budgets and omissions |
| BG-017 | Change processing | Compare edit, rename and deletion with clean rebuilds |
| BG-018 | CLI | Run an end-to-end command sequence |
| BG-019 | Native MCP | Drive a real stdio client through multiple calls |
| BG-020 | CodeGraph profile | Compare handshake, tools, schemas and errors |
| BG-021 | Benchmark runner | Pin three corpora and score 120 questions |
| BG-022 | Comparative report | Publish quality, timing, freshness and resource results |
| BG-023 | Reproduction | Repeat build and benchmark outside development checkout |
| BG-024 | Rust intelligence | Test crate imports, coordinates, call graphs and incremental edits |
| BG-025 | Blood intelligence | Self-index, check namespace boundaries and compare with compiler fixtures |

## Production priorities

The [format 146 replay](benchmarks/EDITS.md#format-146-recovery-and-load-replay)
meets #27 locally. Post evidence only after approval. Keep #41 separate.
Profile [parser scheduling and graph storage](benchmarks/VEINS.md) without
dropping semantic evidence. Isolate the Pascal recovery failure under #32.


**First: [language quality and breadth](GOAL.md#language-quality-before-optimization).** Work from confirmed missing and incorrect relationships. Keep independent positive and negative controls for each fix. Review the [language ledger](benchmarks/DEPTH.md) against both pins and verify Blood separately. After this gate passes, profile equivalent workloads and reduce computation and memory. The performance tasks below remain required, not the current work order.

Preserve [Java sibling and record calls](benchmarks/DEPTH.md#java-record-calls). Keep [Java generic arity checks](benchmarks/DEPTH.md#java-parameterized-receivers) through provider edits. Protect [local and nested Java owners](benchmarks/DEPTH.md#java-local-and-nested-types), including shadowing and switch cases. Protect [static field calls](benchmarks/DEPTH.md#java-static-field-receivers). Of eight reference-only Java calls per pin, two are reference defects. Investigate the other six, including lambdas and anonymous classes.

Protect [qualified C++ calls](benchmarks/DEPTH.md#cpp-qualified-calls) and Objective-C++ method ownership. Extend receiver coverage only with compiler evidence. Preserve [C++ linkage aliases](benchmarks/DEPTH.md#cpp-linkage-aliases) and distinguish declarations from definitions. Keep [Swift tuple positions](benchmarks/DEPTH.md#swift-tuple-invocations) separate from named calls. Preserve the [12 recovered Swift relationships](benchmarks/DEPTH.md#swift-values-and-stored-receivers) and negative controls. Check the five remaining ambiguous Swift relationships, selector recovery, preview expansion and the unparsed property suffix. Protect the [Dart library controls](benchmarks/DEPTH.md#dart-library-calls) and [function values](benchmarks/DEPTH.md#dart-function-values), retain [typedef scope](benchmarks/DEPTH.md#dart-typedef-scope) and protect [class-qualified calls](benchmarks/DEPTH.md#dart-class-member-calls). Preserve [static reads](benchmarks/DEPTH.md#dart-static-reads). Protect [imported Dart receiver types](benchmarks/DEPTH.md#dart-imported-receivers) and investigate 67 unexplained Dart differences per pin before broadening package resolution. Protect [ordered Pascal imports](benchmarks/DEPTH.md#pascal-unit-visibility) and preserve [class and helper ownership](benchmarks/DEPTH.md#pascal-forward-classes-and-helpers) and [inherited calls](benchmarks/DEPTH.md#pascal-inherited-calls) while investigating the remaining 48 unexplained Pascal differences per pin, especially method receivers, overloads and conditional declarations. Preserve the [Terraform scope controls](benchmarks/DEPTH.md#terraform-module-addresses) and [explicit provider tests](benchmarks/DEPTH.md#terraform-provider-selections). Flag invalid alias labels and check implicit provider selection separately. Preserve [output ownership after syntax errors](benchmarks/DEPTH.md#terraform-sibling-recovery). Defer performance work until language behavior is verified.

Protect [Perl package calls](benchmarks/DEPTH.md#perl-package-calls) and conflicting paths. Protect [Clojure aliases and binding scope](benchmarks/DEPTH.md#clojure-namespace-calls). Preserve [CFScript query boundaries](benchmarks/FRAMEWORKS.md#cfscript-query-boundaries) through sync and rebuild. Protect [Zig module imports](benchmarks/DEPTH.md#zig-module-calls). Preserve [Fortran module calls](benchmarks/DEPTH.md#fortran-module-calls). Protect [Elixir module calls](benchmarks/DEPTH.md#elixir-module-calls). Protect [Julia import conflicts](benchmarks/DEPTH.md#julia-module-calls). Preserve [Haskell imports and shadowing](benchmarks/DEPTH.md#haskell-module-calls). Both layouts meet the [breadth floors](GOAL.md#engineering-priorities-after-the-format-108-review) at 40/40 symbol sets and 39/40 complete projects. Preserve [F# module visibility](benchmarks/DEPTH.md#fsharp-module-calls). Protect [Erlang exports](benchmarks/DEPTH.md#erlang-module-calls). Protect [Pascal argument counts](benchmarks/DEPTH.md#pascal-empty-argument-lists). Protect [C# and VB.NET static targets](benchmarks/DEPTH.md#c-and-vb-module-calls) while extending instance resolution. Preserve [Solidity library and interface identities](benchmarks/DEPTH.md#solidity-named-imports). Protect [R source environment bindings](benchmarks/DEPTH.md#r-source-environments). Preserve the [SwiftPM receiver controls](benchmarks/DEPTH.md#swift-static-receivers). The [two missing Swift calls](benchmarks/breadth-v137.csv) have no source-only membership proof. Check explicit compiler input lists separately from SwiftPM. Do not infer a module from directory proximity. Keep these counts separate from CodeGraph parity.

Protect [edit stability](benchmarks/DEPTH.md#unrelated-edits) and preserve [imported destinations](docs/BLOCKERS.md#package-import--29--four-imported-calls-missing) before pursuing SDK speed. Retain [C/C++ headers](benchmarks/DEPTH.md#header-visibility). Protect [PHP namespace imports](benchmarks/DEPTH.md#php-function-imports). Preserve [Objective-C class messages](benchmarks/DEPTH.md#objective-c-class-messages). Preserve [OCaml compilation units](benchmarks/DEPTH.md#ocaml-compilation-units). Preserve [Tcl command visibility](benchmarks/DEPTH.md#tcl-script-visibility). Protect [Bash sources](benchmarks/DEPTH.md#bash-script-visibility). Protect [Lua and Luau table keys](benchmarks/DEPTH.md#lua-and-luau-tables). Protect [JVM instance targets](docs/BLOCKERS.md#jvm-instance--29--scoped-receiver-destinations-still-missing) without reviving shadowed objects. Protect [all 12 assignment targets](benchmarks/QUICKCHECK.md) and investigate the 17 newly visible unresolved import sites without guessing conditional targets. Preserve [saved Python imports](benchmarks/PYTHON.md#saved-python-imports). Check the remaining cross-file misses against compiler evidence and extend missing symbol coverage.

Preserve [Pascal statement ownership](benchmarks/DEPTH.md#pascal-implicit-statements) and reject [incompatible calls](docs/BLOCKERS.md#pascal-arity--29--incompatible-direct-call) even when both pins accept them. Protect [default arguments and overloads](benchmarks/DEPTH.md#pascal-explicit-calls). Next: [unrelated edit losses](docs/BLOCKERS.md#edit-guards--29--unrelated-edits-hide-six-calls), then header visibility and imported destinations.

Extend [Rust field resolution](benchmarks/DEPTH.md#rust-field-dispatch) to imported types and borrowed results with compiler-backed controls. Verify default and overridden methods independently. Never promote an unresolved generic bound to a concrete call.

Resolve the four [remaining Ruby differences](benchmarks/DEPTH.md#ruby-class-resolution) per pin. Test method values separately from calls, and verify receiver identity before inferring any result chain. Extend [Ruby block scope](docs/adr/088.md) verification to numbered parameters, local assignments and nested definitions. Keep the 9/9 block and 18/18 append controls distinct from the language-depth ledger.

[Pending source changes](docs/adr/083.md) now have a read-only scan. Compare strict health, recovery advice, inaccessible paths, worktree discovery and Shopify owner restoration separately. A clean file count is not a readiness check.

Preserve the [format 60 maximum-load failure](benchmarks/EDITS.md#keep-clean-lexical-calls-in-place) as regression evidence. Separate collective misses from single-reader tails. The [format-61 trace](benchmarks/EDITS.md#format-61-maximum-load-profile) puts receiver resolution and module bindings first. The [empty-export guard](benchmarks/EDITS.md#empty-exported-instance-set) removes one setup cost. After [value-only leaf refresh](benchmarks/EDITS.md#value-only-leaf-binding), check the fallback cost when import or receiver facts change. Require full overlap throughout each edit.

**January improvement kit:** Protect [107 BG-only JS/TS pairs](benchmarks/AGENT-REVIEW.md#improvement-kit). Check the remaining conditional Python import and the [19 remaining three-peer JS/TS misses](benchmarks/AGENT-REVIEW.md#result-field-recovery-on-format-86). Both layouts now match the pinned references. Extend [C/C++ linkage](docs/adr/113.md) to verified header and build boundaries before claiming broader parity.

**Python first:** [format 69](benchmarks/PYTHON.md) recovered the January imported-call cases. [Format 70](benchmarks/PYTHON.md#value-references-and-syntax-recovery) recovered the four non-call references and exposed damaged trees. After [single-root namespace packages](benchmarks/PYTHON.md#single-root-namespace-packages), and [scope checks](benchmarks/PYTHON.md#python-scope-ownership), verify [star masks, global rebinding and cross-file visibility](benchmarks/AGENT-REVIEW.md) before extending search roots. Use the [two-layout matrix](benchmarks/AGENT-REVIEW.md#rust-child-modules) to preserve Rust block aliases and close the remaining Java, Go, Ruby and C/C++ cases. Profile the [Python cold cost](benchmarks/AGENT-REVIEW.md#cold-index-diagnostic) separately. Keep [empty-result decision checks](benchmarks/PYTHON.md#empty-caller-diagnostics), #41 tails and warm SDK losses open.

Both [breadth targets](benchmarks/QUICKCHECK.md) passed on format 147. Prioritize [mixed JVM calls and annotations](docs/BLOCKERS.md#jvm-interop). Extend [C++ constructor evidence](benchmarks/DEPTH.md#cpp-constructor-bodies) to include headers and conversions without inferring calls from names alone. Retain the [shared SDK page budget](benchmarks/SDK.md#format-146-shared-page-budget). The [optional macOS check](benchmarks/SDK.md#format-146-macos-identity) reduces the gap but all 12 direct-ID metrics remain red. Do not trade reader ownership or language coverage for speed. Investigate the remaining [SDK lookup and tail losses](benchmarks/SDK.md#format-85-macos-path-checks). [SDK traversal](benchmarks/SDK.md#format-70-sdk-paths): reduce short-path overhead without relaxing identity or snapshot validation. Test graph shapes separately. Dense wins do not close SDK-WARM. [Batch reads](benchmarks/SDK.md#format-71-page-reuse) still trail both pins. Check disjoint pages, per-reader memory and identity costs before expanding retention.

Follow [the issue queue](https://github.com/RobLe3/bloodgraph/issues/26#issuecomment-8248048725). Revalidate [#27](https://github.com/RobLe3/bloodgraph/issues/27) on the candidate and resolve [#29](https://github.com/RobLe3/bloodgraph/issues/29) by endpoint identity before proposing [#28](https://github.com/RobLe3/bloodgraph/issues/28). The [public CLI trial](docs/DAILY.md) is not a switch. Issues #30–#37 track production requirements. Review [#38 default callbacks](https://github.com/RobLe3/bloodgraph/issues/38) separately from direct calls. After [asserted receivers](benchmarks/RECEIVERS.md#asserted-selections-and-factory-results-on-format-68), investigate unresolved factory origins, especially chained hosts and multiple calls per line. Keep CommonJS and ambiguous exports separate. Add [Shopify theme JSON discovery and status](docs/PARITY.md#shopify-status-drift) under #40. For [#41](benchmarks/EDITS.md#linked-edit-order-check-on-v57), trace eight-reader Excalidraw deletions and Microsoft TS additions separately. For [Dart constructions](benchmarks/DEPTH.md#dart-construction-sites-on-format-64), verify typed lookup and caller behavior before expanding to prefixed imports. For #27, profile [shared resolution and verification](benchmarks/EDITS.md#shared-writer-trace-on-6b0e9c1) before changing lock behavior.

Review [local production drafts](docs/BLOCKERS.md) alongside the remote queue. The [binding publication check](benchmarks/EDITS.md#binding-publication-on-format-58) reduced WAL writes, not the freshness requirement. After [lexical invalidation](docs/adr/080.md), investigate remaining scans and eight-reader verification costs. Require repeatable maximum-load and staggered results plus the full standard matrix before relying on earlier scores.

For [nested receiver resolution](docs/adr/082.md), distinguish compiler-supported method bodies from field or constant bindings. Check the remaining 37 cases, deeper chains and Commander separately. Recheck the 1,540 named-import controls and the full source-only delta whenever module resolution changes.

Use [short paired diagnostics](benchmarks/LANGUAGE-KIT.md) to select narrow experiments. Compare persistent SDK ranking with process-per-query ranking, then isolate the cost of switching refresh paths. Do not remove the whole-project guard on the strength of a synthetic ring. Keep #27 and #29 ahead of a live pilot.

The [SDK scan](benchmarks/SDK.md#matched-scan-at-5debc6a) leaves two tail-latency losses. Check the bridge, snapshot and scheduling costs separately before considering a new IPC boundary.

For [#29 workspace calls](benchmarks/WORKSPACES.md#format-58-replay), extend the [matched signature audit](benchmarks/WORKSPACES.md#matched-metadata-and-target-audit) to the remaining 454 additions and measure mapped edits separately from the source-only baseline. Do not extend package resolution by guessing names.

Protect [dense neighbor traversal](benchmarks/SDK.md#format-146-dense-neighbors). Close short-chain and direct-caller losses separately. Do not score different first edges as equivalent responses.

Profile [context startup and worker time](benchmarks/CONTEXT.md) before further renderer changes. Recheck [open issues](docs/BLOCKERS.md#closure-review) against their full acceptance criteria.

## After M1

- M2: improve TypeScript recall, dynamic resolution and warm performance on a 400-question corpus with a 100-question holdout.
- M3: verify snapshot import, concurrent operation, cooperative session handoff and rollback.
- M4: add Ruby and widen the Rust and Blood corpora. Separate vendor and application results.
- M5: check [Swift selector recovery and ambiguous class names](benchmarks/DEPTH.md#swift-extension-ownership), extend [Swift target evidence](benchmarks/DEPTH.md#swift-package-receivers) to [targets with dependencies](docs/adr/139.md) and non-SwiftPM builds and resolve [Rust trait competition](benchmarks/DEPTH.md#rust-child-receivers) without assuming a workspace is a module. Review [Rust macro values and damaged receivers](benchmarks/DEPTH.md#rust-site-review-v56) and validate local resolution costs on large crates. Profile the [cold-cost regression](benchmarks/COLD.md#two-repository-cold-replay-at-1938c37) without dropping relationships. Extend [nested CFML queries](benchmarks/FRAMEWORKS.md#nested-cfml-sql-expressions-v55) to damaged sibling batches. Expand language, framework and embedded-document coverage; extend Blood service and effect resolution. Extend [TypeScript scope checks](benchmarks/RECEIVERS.md#scope-and-field-evidence-v50) to multiple assignments, overloads, nested patterns and wrapper calls. Test [plain loop shadowing and iterable element types](docs/adr/070.md) separately from nested bindings. Extend [inline parameter checks](benchmarks/RECEIVERS.md#inline-parameters-and-imported-constants-v53) to nested scopes. Recheck [flat destructured results](benchmarks/RECEIVERS.md#destructured-results-v52) across module edits. Preserve the [single guarded fallback](benchmarks/RECEIVERS.md#guarded-reassignment-v51). Test [Ruby append recovery](benchmarks/DEPTH.md#ruby-quoted-appends) in larger repositories and expand independent dispatch controls. Repeat [dense edits during compilation and indexing](benchmarks/EDITS.md#dense-publication-and-controlled-load) and compare the [different load overlaps](benchmarks/EDITS.md#controlled-load-on-81b3830). Qualify sustained readers, interruption recovery and peak resources separately.
- M6: SDK, viewer, editor integrations, cross-platform distribution and release assessment. [Promote the qualified stable version to main](GOAL.md#promote-the-verified-stable-version-to-main) and verify the default checkout after approval.
