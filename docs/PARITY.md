# CodeGraph replacement checklist

**Not ready for cutover.** A working lookup, a matching command name and a faster partial index are three different results. Bloodgraph must preserve useful behavior and answer quality at equal scope before any speed advantage counts.

## References and change review

Use the [1.6.7 release](https://github.com/colbymchenry/codegraph/releases/tag/v1.6.7), [pinned development tree](https://github.com/colbymchenry/codegraph/tree/84428f9836c126e8fff812c0e4bb592d0bc3f13f) and [README](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/README.md) separately. The [inventory](codegraph-inventory.json) is a static discovery aid. It lists 35 README language rows, 18 agent entries, 26 CLI registrations, eight MCP tool definitions and 120 possible SDK methods. These counts are not guarantees of support. Internal language IDs include sublanguages and an unknown sentinel.

Before closing **each milestone**, after upstream drift and before proposing a release:

1. Run `python3 scripts/parity.py --online --strict` with Git, GitHub CLI and both reference commits in `../codegraph`. Use `--repo PATH` for a different clone. Without `--online` the check is local only. It reads committed objects, not local edits. No checkout, fetch, upstream execution or installation.
2. Review changed README sections, changelog, source, tests, exports, flags and platform workflows. Inspect the full diff if the comparison is truncated, diverged or missing. A failed lookup is not a clean check. Add fixtures and a tracked gap for new behavior before updating the review revision.
3. Re-run affected contracts against isolated builds. Keep previous pins and results. Do not compare different revisions as if they were the same engine. Record the exact revision and evidence in PROGRESS and [#26](https://github.com/RobLe3/bloodgraph/issues/26). A clean drift exit says nothing about runtime parity.

**2026-12-30:** development adds `isIndexedNodeSourceCurrent` and has 1,112 test files matching `__tests__/**/*.test.ts` versus 1,015 at release. The [next three upstream changes](https://github.com/colbymchenry/codegraph/compare/84428f9836c126e8fff812c0e4bb592d0bc3f13f...7b6bf85c1a6d8ab182596ab236201ac8e9c7448e) change CFML extraction and tests without changing the README. Track adjacent tag expressions, HTML void elements and hash literals in enclosing methods. CFML has an experimental parser from the earlier pin, not these fixes. No benchmark pin changed.

The [fourth change](https://github.com/colbymchenry/codegraph/commit/a31b01cca455e6f0c6ef4d13130f14cff363e368) alters a Rust test and changelog, not the resolver or README. It measures the same search distance at each size instead of comparing different partial blocks. Our 500/2,000/8,000/32,000-line fixture checks correct method locations at the last full block and partial tail. It does not measure the upstream helper or establish equal scaling.

Add `--candidate` to the drift command to compare the trusted local build’s help with upstream CLI registrations. Currently 17 names overlap and nine are missing. Run `python3 benchmarks/fixtures.py --all` for executable [extension coverage](../benchmarks/LANGUAGES.md). Run `python3 tests/continuity.py --node /path/to/node24` for the eight MCP input profiles. Neither a name match nor a matching schema earns a behavioral pass.

## What must be demonstrated

| Dimension | Evidence today | Required before replacement |
|---|---|---|
| Discovery, storage and recovery | SQLite, FTS, incremental transactions, scoped roots and rollback tests | Compare complete manifests, generated and ignored files, aliases, extension overrides, vendor policy, corruption and index replacement. Explain every coverage difference. |
| Languages | [Fixture report](../benchmarks/PILOT.md) for TS, TSX, JS, JSX, Rust and Ruby. Blood adds compiler checks. | Qualify every upstream language row, extension and embedded mode independently. Include partial upstream behavior and malformed inputs. Blood cannot compensate for a missing upstream language. |
| Resolution and graph | Calls, direct implementations, three-hop impact and a shortest path | Compare positive and negative edges, scoping, imports, inheritance, overloads, dispatch, callbacks, references, cycles and affected tests. Audit paths and impact depth, not just node counts. |
| Frameworks and cross-language flows | [JS/TS 4/4](../benchmarks/DEPTH.md#mixed-language-site-review); [JVM 4/4](../benchmarks/DEPTH.md#jvm-interop-control). Not qualified | Exercise route discovery, router navigation, templates, mobile bridges, Tauri and synthesis passes from the pinned source. Include updates and removals. |
| Context and retrieval | [Location benchmark](../benchmarks/M1.md), bounded source and omissions | Match task context, exploration, overloads, line ranges, file reads, ordering, navigation trails, ambiguity and truncation. Verify byte fidelity and useful answer size. |
| Freshness and concurrency | Explicit sync, source hash checks, one/eight client lookup replay | Test automatic watching, pending-change notices, connect-time catch-up, lock contention, root changes, daemon recovery and stale-read denial. Explicit sync alone fails automatic freshness. |
| CLI and configuration | Prototype subset, not argument-compatible | Replay every registered command, help, JSON formats, flags, filters, errors, exits, project settings and lifecycle operations in disposable roots. Include hidden commands and interactive paths. |
| MCP and session continuity | [Profile and coexistence](../PROGRESS.md#mcp-profile-and-warm-reads) | Verify optional catalogs, full schemas, responses, cancellations, authorized multi-project access, snapshots, cooperative handoff, reconnect and rollback. Keep cross-root denial unless explicitly authorized. |
| Library, viewer and agents | [Read-only Node subset](../sdk/node/README.md), including [batch endpoint reads](../sdk/node/README.md#read-many-nodes); offline call viewer only, no installation suite | Exercise library entry points, asynchronous and synchronous calls, events, UI, agent config and hooks. Verify install and removal without damaging other registrations. |
| Distribution, privacy and operations | Local macOS ARM64 build; no Node required at runtime | Verify Windows, Linux and macOS x64/ARM64, resource limits, local data handling, telemetry choices, dependencies, licenses, provenance, update and rollback. Do not introduce tracking merely for parity. |
| Quality and cost | Narrow positive results with call and scope gaps | Apply [paired gates](../benchmarks/README.md) per engine, project, language, task and load. Include accuracy, recall, precision, source, coverage, cold/warm tails, edits, CPU, RSS, disk and equivalent bytes. Use Veins and CBM as historical targets separately; no direct win without matched runs. |

Every row stays open until executable checks and matched results support it. Any proposed difference needs an explicit owner decision, not a silent reduction in scope. Publication still requires separate approval.

## Interrupted initialization

[Upstream 3f966944](https://github.com/colbymchenry/codegraph/commit/3f96694477b95b18306e263cb5f72c589fd7cb20) adds recovery advice to setup for a partial database. The README and release did not change. Source and tests distinguish an active rebuild, writers, locks and leftover journals from an idle index. This review did not run the new upstream revision.

Bloodgraph does not manage CodeGraph setup. The owner-supplied export now rejects a copied schema missing core tables before creating the destination. Run `python3 tests/test_snapshot.py` for interrupted initialization in WAL and DELETE modes. It checks the main file, any WAL or journal, the synthetic lock and continued use of the owner connection, not SQLite shared-memory bytes. Run `tests/bridge.py` for complete producers. Native initialization and recovery guidance, including live writers and interrupted rebuilds, remain separate CLI gaps.

## Short sync contention

[Upstream e8a53e98](https://github.com/colbymchenry/codegraph/commit/e8a53e983f1ac99bf9bbddb0783964531ae010e7) changes CLI sync, not the README or latest release. Source and tests distinguish an existing file lock from other errors, retry refused acquisition for up to one second and check for a full rebuild on each attempt. This review did not execute that newer commit.

Bloodgraph uses its own SQLite writer transaction, not CodeGraph's lock or daemon. A brief writer can finish first. A persistent conflict returns a failure rather than retrying an entire sync. The worker rechecks the index version inside the transaction so it cannot silently rewrite a newer schema committed during the wait. Unlike CodeGraph, Bloodgraph does not yet distinguish another sync from a full rebuild in the CLI.

Run `python3 tests/sync_contention.py --node "$NODE24"` on the pinned setup. All three builds silently applied two edits with `--quiet` and `-q` in disposable roots. Only Bloodgraph ran the short and persistent SQLite writer, version change and connected reader controls. This does not test competing CodeGraph writers or authorize running hooks on existing installations.

## Prefixed CFML tags

[Upstream e01c7d75](https://github.com/colbymchenry/codegraph/commit/e01c7d756a8eed3a493ffc5c6b19b067d43e34bd) changes the two Rust readers, TypeScript extractor, tests and changelog, not the README or latest release. It masks nested delimiters for one attempted parse and validates the whole tag, closing name and expressions before accepting it. It reads call locations from the original text. Unconfirmed substitutions must not hide malformed tags.

The [component control](../benchmarks/cfml_scope.py) reproduced six cases in v25 where the nested tag lost method scope. Run it with `--node "$NODE24"` in the pinned setup. Measure declaration ranges and the owner, line, name and multiplicity of calls to undeclared functions. Call columns, all damaged forms and actual invocation targets remain separate gaps. Neither reference moves to the newer commit.

## Viewer boundary

Both pinned CLIs refused `ui --help` by default. With `CODEGRAPH_UI=1` both showed the experimental server options, including read-only mode. See the [viewer gate](https://github.com/colbymchenry/codegraph/blob/84428f98/src/bin/viewer-gate.ts). These were help checks, not interactive tests of CodeGraph.

Bloodgraph exports a local, bounded graph instead. `python3 tests/viewer.py --chrome /path/to/chrome` tests a new, isolated browser profile. It renders the exact export, then checks navigation and filtering in a copy with one additional test script. The CLI test also checks opt-in source, embedded markup, truncation and stale-source rejection. Live project browsing, outline, path search, map, saved trails and refresh are still gaps.

## Busy Windows writer records

[Upstream 87016908](https://github.com/colbymchenry/codegraph/commit/87016908217c7c52d86bb51ff2531a7e564ff7d6) changes MCP startup, writer coordination, tests and the changelog, not the README or latest release. Direct startup and rebuild can retry transient sharing failures on a dead writer record. They wait outside the guard and must recheck the record and database identity. Synchronous one-shot claims do not acquire this wait.

Bloodgraph uses SQLite transactions, not CodeGraph PID records. [Contention tests](../tests/sync_contention.py) exercise a short writer and a timeout. They do not prove Windows recovery or behavior during database replacement. Test dead, busy, replaced and removed companion databases on a Windows runner before qualification. Never inspect, claim or remove a live CodeGraph writer record. The reference pins remain unchanged.

## Slow daemon handshakes

[Upstream 8713ef8c](https://github.com/colbymchenry/codegraph/commit/8713ef8c35dee9206284527b3137ea08b658885d) distinguishes an unverified endpoint from a stale one. A delayed hello is not grounds to prune a daemon. The registry also checks the inspected record before removing it, including its start time. The upstream tests include a delayed reply during unlock. README, latest release and benchmark pins are unchanged.

This is a source review, not a run of that revision. Bloodgraph does not manage CodeGraph daemons. Preserve the registry, socket and PID record even on timeout. The pinned session tests check coexistence, not daemon-management parity.

## Command help without a workspace

Run `python3 tests/cli_help.py --node "$NODE24"` in the reference setup. The two pins and Bloodgraph accepted seven forms: global `-h`, `sync --help`, `help sync`, `index -h`, `serve --mcp --help`, `query --help` and `context --help`. Each command identified the expected program or topic and left the temporary project empty. This does not imply matching flags, descriptions or command behavior.

A separate Bloodgraph-only check copies the CLI without its worker, removes PATH entries and requests help for every advertised command. Unknown topics and extra arguments to `help` return exit code 2. Help dispatch happens before opening an index, starting a server or generating a client entry. This does not close the nine missing CodeGraph commands.

## Calls between definitions with the same name

Run `python3 benchmarks/call_neighbors.py --node "$NODE24"` in the reference setup. Each engine indexes a new temporary TypeScript project. The probe checks neighbor locations, counting duplicate rows and excluding headings. It fails on **any** difference. It does not check grouping, explanatory text or general dynamic dispatch.

| Build | Scoped and aggregate calls | Recursive calls |
|---|---:|---:|
| Both pins, each | 6/6 | 2/2 |
| a8d5528 | 4/6 | 0/2 |
| 29ec796 distinct endpoints | 6/6 | 0/2 |

The index contained the call from `save()` to `Writer.save()`. The query removed every endpoint whose name matched the search, even if the caller and target had different IDs. Filtering by file hid the bug. Keep distinct endpoints. Within direct and callback tiers, page external neighbors before links among the selected definitions. File and line scope apply to the starting declarations, not the endpoints.

[Development replays](../benchmarks/SEMANTIC.md#preserving-development-answers) exposed two failed designs. Returning every self-edge as a neighbor reduced 284/300 to 278/300 and 294/300 to 285/300. The compiler deliberately excludes a declaration calling itself. The pins show these calls. Excluding only self-edges recovered all but one previously exact answer: a delegation in Excalidraw displaced another caller from the first page. Paging external neighbors first restored both samples without deleting the delegation. The external-neighbor development metric does not qualify self-calls.

### MCP recursion evidence

[ADR 054](adr/054.md) separates recursive declarations from paged neighbors in both MCP profiles. The expanded probe counts the self-call annotations, not just ordinary list rows. It includes a function that calls itself and another function, with a separate external caller. All three builds returned 6/6 scoped and aggregate endpoints and 4/4 recursion answers. Before the new annotation 29ec796 failed all four recursion answers. This checks endpoint locations, not identical formatting or grouping by definition. `make test-sessions` now runs the probe.

[Native profile checks](../tests/graph_profile.py) cover two recursive sites in one declaration, a one-neighbor page, offset, declaration lines, callback-only self-calls, the eight-declaration cap and narrowing after truncation. CLI and fan-in behavior stay unchanged.

## Reused writer identifiers

[Upstream b3f49981](https://github.com/colbymchenry/codegraph/commit/b3f49981d876a19d07a18a92eaabac74368c3b1a) changes writer and rebuild ownership checks on macOS and Linux. A different process start time establishes reuse only in a comparable boot and, on Linux, matching process and time namespaces. Unavailable or incomparable evidence preserves the live record. The recovery tests cover ownership changing during a retry and daemon handover. The README and release did not change. This is a source review, not a run of that revision.

Bloodgraph does not manage those leases. [Sync tests](../tests/sync_contention.py) verify that a real change reaches the separate Bloodgraph index without changing either of two synthetic CodeGraph records. This does not qualify daemon handover, PID reuse or recovery on Linux. Keep these owner transitions on the coexistence checklist. Both benchmark pins stay fixed.

## Rebuild handover after PID reuse

The online check flagged [2df8817f](https://github.com/colbymchenry/codegraph/commit/2df8817f3329869bf2ef4a0ec1687f0a39ddc402), one change after b3f49981. Reviewed the lifecycle and writer-lock source, regression tests and changelog. When a rebuild is active, the fallback MCP path now checks lock ownership, not just equality of process IDs, before resuming updates. Tests distinguish a matching or legacy record from an outdated or unsupported birth identity. No README or release change. The reviewed head moved, neither comparison pin did. This was not a runtime test of upstream HEAD.

Bloodgraph has no authority to adopt a CodeGraph writer. The [automatic worker check](../tests/sync_contention.py) uses a temporary project and synthetic fallback record bearing the worker's actual PID. It tests a missing birth field and an unsupported marker beside a synthetic rebuild record. Require a correct live query and updated Bloodgraph index, and unchanged bytes, modification times and file identities for both foreign records. This is an isolation test, not a simulation of a live daemon taking over a rebuild.

## Waiting for a starting writer

The strict online check stopped on [979cf8ea](https://github.com/colbymchenry/codegraph/commit/979cf8eaeabf3bc38691d207d707ba65a54ee28b). The new direct-writer wait periodically checks whether the owner of an unready record has gone away. Retrying acquisition shares the original deadline. The upstream tests include a replaced record, last-lease release, legacy writers and timeout. This was source and test review, not execution of upstream HEAD. The latest release was still v1.6.7 and the README was unchanged. Only the reviewed head moved. Neither comparison pin changed.

Bloodgraph does not acquire or retire those records. The [foreign-record control](../tests/sync_contention.py) now includes two unready records in addition to two legacy-shaped ones. Each synthetic record carries the actual test worker PID. The worker must commit its own change, return the matching name and preserve both CodeGraph files' bytes, modification times and file identities. This tests isolation, not takeover or the upstream retry deadline.

## Fallback ownership, Ruby appends and partial setup

[Eleven changes after 979cf8ea](https://github.com/colbymchenry/codegraph/compare/979cf8eaeabf3bc38691d207d707ba65a54ee28b...f74bc59ff0cbcc43795b6a874129cc82cff35a7c) changed the changelog, source and tests, not the README or latest release. This is a source review through f74bc59f, not a runtime test of that revision. Neither benchmark pin moved.

- The fallback watcher now checks writer identity rather than relying on PID liveness. Bloodgraph must never retire another tool's records, even with a matching PID. [Disposable worker checks](../tests/sync_contention.py) include ready, unready and legacy records. They require a positive edit result and unchanged foreign files. This is not a test of CodeGraph daemon takeover.
- Both Ruby extractors now distinguish quoted appends to a local from a heredoc. Verify declarations and calls after the append, real heredoc bodies, parse limits and damaged input separately. This fix is not part of either reference pin. [Bloodgraph v49](../benchmarks/DEPTH.md#ruby-quoted-appends) also handles method bodies lost to a root parser error.
- Setup and removal now distinguish completed edits, cleanup failures and files already absent. Retry guidance for removal no longer depends on directory names. Bloodgraph's configuration previews do not manage registrations. Before claiming installer parity, test partial failure, accurate reporting and recovery in isolated homes, including a failed cleanup after an earlier successful edit.

[Follow-up d6a098c0](https://github.com/colbymchenry/codegraph/commit/d6a098c026eb6baeca2fad904bb3899ff7e32a66) extends progress reporting to fatal uninstall errors. The shared write tracker and installer tests now account for changes across targets in execution order. This extends the isolated removal checklist, not Bloodgraph's authority to edit other clients. Source review only; README, release and both pins unchanged.

[Follow-up c6012067](https://github.com/colbymchenry/codegraph/commit/c6012067789dc43701eaf419b9a75c4f983eefa1) sets the uninstall failure status without forcing immediate termination. The new installer test delays both output streams and checks for a completed removal on stdout, a subsequent failure on stderr and preserved rules. Test both streams through a slow reader before claiming equivalent failure reporting. Reviewed source, test and changelog, not a runtime test of this revision. README, latest release and comparison pins unchanged. Bloodgraph still does not remove client registrations.

[Follow-up 14b05d6f](https://github.com/colbymchenry/codegraph/commit/14b05d6f5d09f4bf5ae718335f927f74d1509258) changes CFScript and TypeScript extraction of nested CFML query expressions. The patch tracks argument groups within hash operands, limits speculative masking to the current query and uses original text for source positions. Tests cover matching quotes, comment hashes, nested operands, broken siblings and subsequent methods. Review of the diff and tests is not execution of upstream HEAD. Add a separate regression for call order, exact locations and recovery before claiming equivalence. README and latest release (1.6.7) unchanged; neither comparison pin nor the two vendored reader revisions changed.

## Shopify status drift

[Upstream ec8fba76](https://github.com/colbymchenry/codegraph/commit/ec8fba76b7c730fa83d6e7b07b20f08b5510258a) changed full-scan status, tests and changelog, not the README or latest release. When the theme marker cannot be read, already tracked Liquid JSON may remain eligible for comparison. Confirmed deletions still count. Its tests cover permission loss, simulated I/O errors, exclusions and overrides. This is a source review, not a runtime pass against that commit. Both comparison pins are unchanged.

A disposable four-file Bloodgraph fixture with a readable marker indexed `layout/theme.liquid` and `sections/banner.liquid`, but neither `templates/index.json` nor `sections/header-group.json`. Zero diagnostics did not mean complete discovery. [#40](https://github.com/RobLe3/bloodgraph/issues/40) covers classification, section links and subsequent recovery. Do not treat general Liquid support as Shopify theme parity.

## Pending changes and access failures

[Three status changes through ea08dfb8](https://github.com/colbymchenry/codegraph/compare/ec8fba76b7c730fa83d6e7b07b20f08b5510258a...ea08dfb8d8966c53a82c7e8befbe4fc3726799ed) changed extraction, tests and the changelog, not the README or current release. The upstream source distinguishes inaccessible paths from removals in Git and non-Git scans. It checks files Git still lists after a deletion. This is a source review of main, not a runtime test of main. The benchmark pins have not moved.

[Disposable Git control](../benchmarks/status-v60.csv): compare `bloodgraph status --changes --json` with `codegraph status --json` using [the status fixture](../benchmarks/status_changes.py) with the same isolated launcher, `--node "$NODE24" --oracle "$DEV" --bin-dir "$BIN"`. All three engines reported zero at first and then one addition, one modification and two removals. One parent directory became a file. Git's staged entries stayed unchanged. This small control passed on both older pins. It does not reproduce every upstream case or test permission denial on those builds.

Bloodgraph defaults to a summary of the last committed index. Its opt-in scan uses current discovery rules, not Git's staging area. A directory listing or source read error fails the scan instead of reporting a false removal. [Access failure checks](adr/083.md) cover sync and rebuild separately. Bloodgraph aborts rather than providing a partial list from other readable directories. It does not yet match upstream strict health checks, worktree discovery, recovery advice or the entire status schema.

[Upstream 05955c37](https://github.com/colbymchenry/codegraph/commit/05955c3720f637365523eb6ab8feea14354bd63f) skips missing Git entries after an unstaged deletion when no indexed row remains. Its tests include restoring a Shopify template owner. Bloodgraph's [Git control](../tests/test_contracts.py) checks that the next sync does no work, restoring a source adds it once, and staging remains intact. Shopify ownership and dependent restoration remain open under #40. This review covers the upstream patch and tests, not execution of that revision.

### Upstream drift on 2027-01-01

[05955c37 through d520f747](https://github.com/colbymchenry/codegraph/compare/05955c3720f637365523eb6ab8feea14354bd63f...d520f7477feb93f0cde7f31b8b03c757576f67e8) changed 61 files in 29 commits, including source, tests and changelog, but not the README. The latest release still pointed to the pinned v1.6.7. Neither benchmark revision changed. The strict check correctly flags unreviewed drift. Check rebuild handover and interrupted cleanup, status and Shopify ownership, exploration and the new Ruby, CFML, C/C++, Objective-C++ and Swift cases. Do not advance the review pointer based on the inventory.

The local TypeScript #39 recheck used a fresh 40-importer project. TypeScript 5.9.3 resolved direct and captured calls to the default parameter and the outside call to the global declaration. Removing the parameter exposed the global at all three sites. Restoring a typed default hid it again at the first two. The format-61 declaration-only worker agreed on all nine observations, including after rebuild. This does not resolve other shadowing cases.

## Python navigation

[Format 69](../benchmarks/PYTHON.md) matched both pins on the January imported-call fixture. The CLI, native MCP and optional SDK report callers, callees and impact in a disposable project. A Python coverage warning distinguishes extraction from resolution. Non-call references, dynamic dispatch and malformed tree diagnostics remain incomplete. This does not qualify destructive refactoring or a cutover.

[Format 70](../benchmarks/PYTHON.md#value-references-and-syntax-recovery) recovered the four missing local value references and added Python syntax warnings. Both pins were silent on the three damaged inputs. Preserve these warnings rather than matching silence.

[Format 71](../benchmarks/PYTHON.md#single-root-namespace-packages) adds
explicit imports through a single workspace namespace portion. CLI, MCP
and SDK controls cover provider removal and restoration. No assumption
of parity for multi-root imports or dynamic loaders.

[Format 72](../benchmarks/PYTHON.md#python-scope-ownership) distinguishes
comprehension targets, explicit global reads and nonlocal writes. These
are local correctness controls, not a peer precision comparison.

The [January handoff](../benchmarks/AGENT-REVIEW.md) adds a separate
two-layout gate. Format 73 found 6/18 external relationships in both
layouts. The 35 basic controls do not establish cross-file parity.

[Format 74](../benchmarks/AGENT-REVIEW.md#star-packages) improved explicit
Python child imports, not arbitrary star imports. The external probe score
remains 6/18. The two missing local pager relationships remain open.

[Format 75](../benchmarks/PYTHON.md#empty-caller-diagnostics) reports
unlinked Python import calls through native status and the SDK. It does
not certify a specific empty caller list. MCP client behavior during
real work is still unqualified.

[Format 76](../benchmarks/AGENT-REVIEW.md#rust-child-modules) reaches
8/18 external targets on each handoff layout. Both pinned CodeGraph
builds reached 18/18. All three kept 9/9 local targets. Rust local import
aliases and the other five external probe families remain open.

Format 77 preserves [both Rust probe layouts](../benchmarks/AGENT-REVIEW.md#rust-child-modules)
and resolves direct function-block aliases. This does not cover nested
imports, glob expansion or general Cargo configuration.

[Format 78](../benchmarks/AGENT-REVIEW.md#package-calls) resolves Go and
Java in both layouts: 12/18 external vs 18/18 on both pins, 9/9 local each.
C, C++ and Ruby still miss six external targets per layout.

[Format 79](../benchmarks/AGENT-REVIEW.md#lazy-python-packages) improves
the Python subset to 1,013/1,022 imported pairs. It does not establish
parity with CBM's reported 1,024/1,024 on the complete corpus.

[Format 80](../benchmarks/AGENT-REVIEW.md#python-targets) reaches 1,021
of 1,022 imported pairs on the matched CPython subset. The remaining
conditional provider is unresolved. The 684-file comparison stays open.

[TypeScript exception handlers](../benchmarks/RECEIVERS.md#catch-bindings)
recovered six development sites in format 81. This is separate from the
18 language probes, the depth ledger and independent qualification.

[Format 82](../benchmarks/AGENT-REVIEW.md#ruby-relative-loads) recovers the
Ruby singleton calls in both layouts. The remaining four external targets
per layout are C and C++. Static same-name decoys must stay unlinked.

[Format 83](../benchmarks/AGENT-REVIEW.md#external-linkage) matches both
pins on 18/18 external and 9/9 local targets per layout. Static namesakes
are not selected. This covers simple sibling definitions, not headers,
linker configuration or general C++ overload resolution.

[Format 84](../benchmarks/RECEIVERS.md#namespace-parameter-types) recovers
eight Microsoft TypeScript site answers, with 155 non-exact development
answers remaining across the three repositories. The separate kit still
has [25 three-peer misses](../benchmarks/AGENT-REVIEW.md#namespace-recovery-on-format-84).

[Format 85](../benchmarks/RECEIVERS.md#module-cache-annotations) resolves
six more Microsoft TypeScript sites. Development deficits are 110 there,
28 in CodeGraph TypeScript and 11 in Excalidraw TypeScript. These are
site counts, not the [21 remaining three-peer pairs](../benchmarks/AGENT-REVIEW.md#module-cache-recovery-on-format-85).

[Format 86](../benchmarks/RECEIVERS.md#instance-fields-on-factory-results)
adds six TypeScript edges, including four outer calls on lines with a
nested factory call. The [kit](../benchmarks/AGENT-REVIEW.md#result-field-recovery-on-format-86)
still has 19 shared competitor pairs missing. No new parity gate passed.

The [language-quality milestone](../GOAL.md#language-quality-for-v1)
remains open for v1.0. [Performance and a source preview](../GOAL.md#next-milestone-a-fast-cloneable-preview) come next. [Format 87](../benchmarks/DEPTH.md#rust-and-ruby-review)
improves a Rust compiler control, not the 35-family parity count. Even
an exact graph match needs independent semantic verification.

[Format 88](../benchmarks/DEPTH.md#ruby-class-resolution) recovered
three Ruby relationships against each pin. The original and renamed
module probes matched both pins on 27/27 cases per layout. Those probes
do not establish equivalent framework behavior or dynamic dispatch.

[Format 89](../benchmarks/DEPTH.md#rust-field-dispatch) matched 12/12
rustc call occurrences in a typed field comparison. Both pins matched
10/12 with two extra calls. The result does not qualify generic, imported
or runtime dispatch, and does not change the 35-family depth matrix.

[Swift format 90](../benchmarks/DEPTH.md#swift-instance-calls) matches
six compiler-checked direct calls without inventing a callback target.
Seven more pairs now agree with each pin. Twelve known omissions per
pin remain, including five references to functions used as values.

[Format 91](../benchmarks/DEPTH.md#swift-values-and-stored-receivers)
recovered those 12 Swift relationships per pin with matching use sites.
Both references omitted three stored-field reads that Bloodgraph records.
Seven Swift differences remain uncertain and preview expansion is not
supported. This is not a general Swift project or framework qualification.

[Format 92](../benchmarks/DEPTH.md#dart-library-calls) recovered 11/11
Dart cross-library call occurrences without extras. Both pins found
4/11 with eight extras. This narrow control does not cover package
resolution or receiver dispatch. The separate 211-file comparison
had 132 unexplained Dart differences per pin at format 92.

[Pascal units, format 93](../benchmarks/DEPTH.md#pascal-unit-visibility):
16/16 compiler calls in each of three layouts versus 11/16 for each
reference. Precedence, private declarations and explicit qualification
are covered for the selected forms. The wider audit still has 54
unexplained Pascal relationships per pin, a missing inheritance edge
and an unsupported package case.

[Format 94](../benchmarks/DEPTH.md#pascal-forward-classes-and-helpers)
matches both references on a simple forward declaration and two helper
controls, including a callback shadow. The Pascal inventory still has
52 unexplained differences and one unsupported case per reference.

[Format 95](../benchmarks/DEPTH.md#pascal-inherited-calls) matches both
pins on six direct Pascal ancestor calls. Four more pairs agree on the
larger corpus. There are still 48 unexplained Pascal differences and
one unsupported package relationship per pin.

[Format 96](../benchmarks/DEPTH.md#terraform-module-addresses)
matches HCL on 12 module-address occurrences. Both pins add four
loop-local false links. This does not establish Terraform or OpenTofu
parity. Nine Terraform differences per pin remained unexplained at format 96.

[Format 97](../benchmarks/DEPTH.md#terraform-sibling-recovery) agrees
with HCL rather than the pins' resource self-reference. Eight provider
differences per pin remained unexplained at format 97. Recovery is deliberately narrow.

[Format 98](../benchmarks/DEPTH.md#terraform-provider-selections) now
matches both pins on five explicit provider selections. Review explained
the remaining eight Terraform differences per pin, all on invalid or
conflicting inputs. No graph changed in that corpus. Implicit selection,
complex expressions and real module trees still need verification.

[Format 99](../benchmarks/DEPTH.md#dart-function-values) matched eight
Dart function values and five calls with no extras. Each pin recorded
five values, three extra references and all five calls. The earlier
11 cross-library calls still match. There were 110 unexplained Dart
differences per pin. Method values and part files remain open.

[Format 100](../benchmarks/DEPTH.md#dart-typedef-scope) recovered six
local and four prefixed Dart class references. Both pins pointed all
four prefixed uses to the wrong file. The 211-file comparison still
had 104 unexplained Dart differences per pin. Package configuration
and broader type inference are not qualified.

[Format 101](../benchmarks/DEPTH.md#dart-class-member-calls) resolved
12 same-file Dart calls and 12 class references with no extra targets.
Both pins found 11 calls and 10 references with two extras of each kind.
There were 83 unexplained Dart differences per pin. Shared endpoints
can also hide missing reads of static fields.

[Format 102](../benchmarks/DEPTH.md#dart-static-reads) matched all
three calls and 15 references with no extra targets. Both pins matched
three calls and nine references with three extras. The [receiver review](../benchmarks/DEPTH.md#dart-unbound-receivers) leaves
67 unexplained Dart differences per pin. A call on an imported parameter type
was still missing on format 102. Static getters are distinct
from field reads. This is not general property or setter support.

[Format 103](../benchmarks/DEPTH.md#dart-imported-receivers) matched
both typed Dart calls and rejected both incompatible forms. Both pins
linked all four. This covers simple explicit parameters of top-level
functions and directly declared instance methods, not arbitrary dispatch.

[Format 104](../benchmarks/DEPTH.md#package-parameter-calls) reached
6/10 cross-file typed calls versus 10/10 for each pin. Go, Java and
Dart passed these two cases each. Rust and Swift missed both.

[Format 105](../benchmarks/DEPTH.md#rust-child-receivers) added the
two Rust calls (8/10 overall). The original Swift inputs do not supply
a module boundary; do not credit a metadata-enriched run as an answer
to the source-only comparison.

[Format 106](../benchmarks/DEPTH.md#swift-package-receivers) recovered
7/7 Swift calls with explicit target metadata and no extras. Each pin
matched 4/7 and added three wrong targets. Do not pool this fixture
with the source-only control or infer full SwiftPM support.

[Format 107](../benchmarks/DEPTH.md#swift-extension-ownership) restored
four isolated Swift references, not four corpus answers. Duplicate
classes and damaged selector expressions remain open.

[Format 108](../benchmarks/DEPTH.md#swift-sibling-targets) matched both
pins on six Swift target-local sites and preserved 7/7 parameter calls
with an unrelated extension. Neither result closes the source-only gaps.

[Format 109](../benchmarks/DEPTH.md#pascal-implicit-statements) matched
both pins on two five-call Pascal programs and recovered five corpus
pairs. Shared errors, including the suspect Area2 call, are not evidence
of correctness.

[Format 110](../benchmarks/DEPTH.md#pascal-explicit-calls) checks a subset of
Pascal signatures. Both pins also select an indirect callback as a direct
call in the compiler fixture. Agreement alone is not the acceptance test.

[111 package controls](../benchmarks/DEPTH.md#unrelated-edits) match both
pins after unrelated edits but not on imported Java and Go destinations.

[112](../benchmarks/DEPTH.md#package-imports) matches both pins on the
eight selected package calls. Only 14/40 complete review projects pass
in each layout. These are separate controls.

[113 header cases](../benchmarks/DEPTH.md#header-visibility) match both
pins on 24 selected calls. This does not cover conditional compilation
or arbitrary include paths.

[114 Python scope cases](../benchmarks/PYTHON.md#saved-python-imports):
12/12 with no extra calls versus 9/12 and one incorrect target per pin.
This comparison covers saved imports, not arbitrary assignment flow.

[115 PHP imports](../benchmarks/DEPTH.md#php-function-imports): 3/3 in
each layout. Both pins select the wrong file for one duplicate name.
Use the compiler destination rather than reproducing that choice.

[116 Objective-C class messages](../benchmarks/DEPTH.md#objective-c-class-messages)
match both pins on 3/3 calls per layout. The rule requires a shared
quoted header. An instance message cannot establish a class-method call.

[117 OCaml compilation units](../benchmarks/DEPTH.md#ocaml-compilation-units)
are an extension. Both pins skipped these files. Compiler evidence, not
agreement with an empty graph, determines correctness here.

[118 Tcl scripts](../benchmarks/DEPTH.md#tcl-script-visibility) are an
extension. Neither pin discovered the review files. The check covers
literal Tcl commands and sources, not runtime execution.

[119 Bash function calls](../benchmarks/DEPTH.md#bash-script-visibility)
are an extension. Both pins skipped the fixtures. Bare PATH-dependent
sources and dynamically generated commands are not resolved.

### Python saved imports

[Format 120](../benchmarks/PYTHON.md#python-rebindings) passed the
CLI, MCP and live SDK provider removal and restoration controls in
regular and namespace packages. SDK traversal includes references.
In the saved-before-reassignment case, a later function value remains
a reference even while the imported call target is missing. Compare
edge kinds, not just neighbor names. Empty results do not prove non-use.

### Lua module calls

The [Lua and Luau comparison](../benchmarks/DEPTH.md#lua-and-luau-tables)
tests destinations, duplicate names and noncalls, not general loader
parity. Only the indexed project tree informs resolution. Check the
runtime configuration independently before modifying or removing a
module.

### JVM package objects

[Format 122](../benchmarks/DEPTH.md#kotlin-and-scala-objects) matches
both pins on the small object projects. Independent scope tests still
miss instance calls. The combined tree tests language isolation, not
interop. The upstream [README](https://github.com/colbymchenry/codegraph/blob/52c3867c25f946e4a569f7cb5ed9ca15e669a0b1/README.md)
also describes framework routes and bridges; those are outside this
comparison. The latest release checked was 1.6.7. Upstream
[52c3867](https://github.com/colbymchenry/codegraph/commit/52c3867c25f946e4a569f7cb5ed9ca15e669a0b1)
changes Swift comment handling. Reviewed the source, changelog and
tests, not that revision's runtime. Neither pin changed.

[Format 123](../benchmarks/DEPTH.md#declared-jvm-receivers) recovered
the three previously missing instance calls in each scope fixture.
These tests verify a declared method, not runtime overrides, language
bridges or an entire build system.

[Perl, format 124](../benchmarks/DEPTH.md#perl-package-calls): 3/3 expected
calls and a clear noncall in each layout. Both pinned references discovered
zero files. This is additional experimental coverage, not a speed win.

[Clojure, format 125](../benchmarks/DEPTH.md#clojure-namespace-calls):
3/3 calls per layout with no extras. Neither reference discovered the
files. This is additional experimental coverage, not parity proof.

[Zig, format 126](../benchmarks/DEPTH.md#zig-module-calls) gained 3/3
reviewer calls and 9/9 separate compiler sites without extras. Both
reference builds skipped the reviewer files. This is extra coverage.

Upstream follow-up: the [README](https://github.com/colbymchenry/codegraph/blob/524e696864607f4dd7d467eae33ab7050bb9bbac/README.md)
still lists CFML. The [changelog, source and tests](https://github.com/colbymchenry/codegraph/commit/524e696864607f4dd7d467eae33ab7050bb9bbac)
now distinguish Unicode spaces before a query name. See
[CFML-SPACE](BLOCKERS.md#cfml-space--29--extra-query-reference).
This was a static upstream check and a local Bloodgraph reproduction,
not a new upstream runtime result. The latest release checked was
1.6.7. Neither comparison pin changed. The intervening Ruby heredoc
and Swift multiline comment changes need separate checks.

[Format 127](../benchmarks/FRAMEWORKS.md#cfscript-query-boundaries) fixed
the local CFML-SPACE reproduction and retained all seven prefixed names.
This comparison uses the original pins, not the changing upstream head.

[Format 128](../benchmarks/DEPTH.md#fortran-module-calls) linked all
three Fortran calls in both layouts with no extra targets. Neither
CodeGraph pin discovered these files. This is additional coverage,
not a speed comparison or progress on the 35-family discrepancy ledger.

[Elixir, format 129](../benchmarks/DEPTH.md#elixir-module-calls)
linked 3/3 calls without extras in each layout. Both CodeGraph pins
indexed zero files here. This is a separate breadth result, not a
timing win or proof of complete language support.

[Julia, format 130](../benchmarks/DEPTH.md#julia-module-calls) linked
3/3 expected calls per layout without extras. Both CodeGraph pins
indexed zero files in this control. Treat this as new coverage, not
a speed comparison or a change to the 35-language ledger.

[Haskell, format 131](../benchmarks/DEPTH.md#haskell-module-calls)
linked 3/3 expected calls per layout without extras. Both CodeGraph
pins indexed zero Haskell files. The [breadth floors](../benchmarks/QUICKCHECK.md)
now pass, separately from CodeGraph language depth and speed.

[F# in format 132](../benchmarks/DEPTH.md#fsharp-module-calls) matched
all three direct calls per layout without extras. Both CodeGraph pins
indexed zero files in that project. The [40-project panel](../benchmarks/QUICKCHECK.md)
now has every expected definition. Fourteen external calls remain
missing. Neither result settles the separate CodeGraph depth review.

[Erlang in format 133](../benchmarks/DEPTH.md#erlang-module-calls)
matches both pins on three direct calls per layout. This is a recovery
from one, not a lead or a general OTP dispatch result.

[ObjFPC units in format 134](../benchmarks/DEPTH.md#pascal-empty-argument-lists)
matched three direct calls per layout against one for each CodeGraph
pin. This comparison does not cover compiler search paths or includes.

[C# and VB.NET in format 135](../benchmarks/DEPTH.md#c-and-vb-module-calls)
match both pins at 3/3 panel calls per language and layout. The
additional compiler fixtures still miss seven interface targets and
one concrete instance target across the two languages.

The separate upstream check from 3999e757dc to
[49c638510b](https://github.com/colbymchenry/codegraph/commit/49c638510b1a8e42d0546fe7290b0af828f174c2)
found two new changes: Swift tuple positions and unbraced C++ aliases.
The latest release was still v1.6.7. The README lists C# and VB.NET;
neither new change touches their standalone walkers. We reviewed the
diff and tests and ran independent compiler examples on Bloodgraph
134 and 135, not the new upstream executable. Both issues remain
[open locally](BLOCKERS.md#swift-tuple--29--numeric-tuple-positions-look-like-named-callers).
The benchmark pins have not changed.

[Solidity in format 136](../benchmarks/DEPTH.md#solidity-named-imports)
matches both pins at 3/3 in each review layout. This is not language
parity. The broader depth comparison still has 13 reference-only
call pairs and one Bloodgraph-only pair per pin. The new warnings
identify partial trees without changing those counts.

[Explicit R environments in format 137](../benchmarks/DEPTH.md#r-source-environments)
resolve 3/3 direct review calls per layout versus 1/3 for each
CodeGraph pin. This does not resolve the broader R graph differences
or prove which environment a caller will supply at runtime.

[Swift in format 138](../benchmarks/DEPTH.md#swift-static-receivers)
matches 13/13 and 4/4 compiler-backed package sites. Both CodeGraph
pins led on the two unchanged source-only layouts: 3/3 versus 1/3.
Both package variants match at 3/3. Neither module assumptions nor
the selected receiver roles establish general Swift parity.

[Swift tuple calls in format 139](../benchmarks/DEPTH.md#swift-tuple-invocations)
preserve the four direct calls found by both pins while removing two
spurious named references. This addresses the local Swift finding
above, not the C++ gap. The newer upstream Swift change was inspected
separately, not scored as a third reference.

[Format 140](../benchmarks/DEPTH.md#cpp-linkage-aliases) recognizes all
seven Clang-checked C++ aliases versus three on each pin. This addresses
the selected unbraced case, not general C++ coverage or an advantage
over newer upstream builds. No comparison pin changed.

[Format 141](../benchmarks/DEPTH.md#cpp-file-variables) found the
eight Clang-confirmed file variables missed by both pins. All four
engines resolved the direct call to the definition. This is a
declaration coverage improvement, not a call-recall increase.
