<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/bloodgraph-still.svg">
  <img src="docs/assets/bloodgraph.svg" alt="Bloodgraph — Local code intelligence for AI coding agents" width="100%">
</picture>

**What calls this function? Which tests could a change affect? How does one symbol reach another?** Bloodgraph builds a local SQLite index of your source tree. You can query it from a terminal or let a coding agent explore it over MCP. Neither the CLI nor the MCP server needs Node at runtime.

Thank you to [Colby Mchenry](https://github.com/colbymchenry) for creating [CodeGraph](https://github.com/colbymchenry/codegraph) and sharing it under the MIT license. CodeGraph laid the foundation for Bloodgraph, and we still use its native kernel to parse source code.

[Build and test](#build-and-test) · [Query a workspace](#query-a-workspace) · [Connect an agent](#use-alongside-codegraph) · [Features](#development-highlights) · [Support matrix](#support-matrix) · [Languages](#language-coverage) · [Benchmarks](#benchmarks) · [Progress](PROGRESS.md)

> **Experimental. Keep CodeGraph installed.** Try Bloodgraph in a disposable copy. An empty caller list means the index found no callers, not that a function is unused. Check the source before removing code.

**Source preview: `0.1.0-alpha.2`** · [Build requirements](#build-and-test) · [What still needs work](#what-works-now-and-what-comes-later)

Clone the default branch for this source preview. For a fixed copy of this version, use [checkpoints/format-148-r2](https://github.com/RobLe3/bloodgraph/tree/checkpoints/format-148-r2). For newer experimental changes, use [checkpoints/latest](https://github.com/RobLe3/bloodgraph/tree/checkpoints/latest). Record `git rev-parse HEAD` when reporting results.

```sh
git clone https://github.com/RobLe3/bloodgraph.git bloodgraph-preview
cd bloodgraph-preview
make preview
./dist/bloodgraph --version
```

## Development highlights

![Call paths, impact analysis and local MCP. The source preview adds buffered indexing, simple Scala-to-Kotlin calls and literal C++ constructor resolution.](docs/assets/features.svg)

Follow a call from a symbol to its definition, see which tests it might affect, or give your agent a local [task context](#task-context). The latest changes resolve [Java record accessors](benchmarks/DEPTH.md#java-record-calls), [parameterized receivers](benchmarks/DEPTH.md#java-parameterized-receivers) and [qualified C++ and Objective-C++ calls](benchmarks/DEPTH.md#cpp-qualified-calls) in specific compiler-checked cases. They identify declarations, not the method that ran at runtime.

**Faster indexing:** On macOS ARM64, the latest worker cut median indexing time by **17% on CodeGraph, 21% on Excalidraw and 9% on TypeScript** compared with the same code without parser buffering. All 48 builds matched their paired graphs. Peak memory rose 1.3% on Excalidraw. [Measurements and limitations](benchmarks/VEINS.md#bounded-parser-window).

### What works now and what comes later

Use the source preview to explore a disposable repository, follow callers, inspect changes and try local MCP queries. Run `make preview` to build both binaries and check indexing, traversal and an edit in temporary projects. This does not install Bloodgraph, register a client or migrate an index.

**Try it safely:** Use a fresh index in a disposable copy. Keep both binaries together. To roll back, return to your original checkout, binaries and index. Do not open the preview index with an older worker. [Compatibility and rollback](docs/SUPPORT.md#verify-migration-on-the-rebuilt-pair).

**Before v1.0:** improve slow SDK ID lookups and indexing memory, resolve known graph differences, finish CLI and editor compatibility, and verify recovery, migration and clean installs on all supported platforms. Until then, keep CodeGraph available. [Open issues and local findings](docs/BLOCKERS.md) · [Support matrix](docs/SUPPORT.md) · [Daily-use limits](docs/DAILY.md).

### Recent changes

**C++ constructors:** For local calls such as `Scale(4)` and `Scale(4.5)`, the index can now point to the matching constructor body rather than the class. Format 147 recovered [19/19 review sites and 11/11 separate Clang controls](benchmarks/DEPTH.md#cpp-constructor-bodies), up from zero. These checks cover simple same-file cases, not general C++ overload resolution.

**Mixed languages:** The [JVM control](benchmarks/DEPTH.md#jvm-interop-control) now finds 4/4 relationships, including a Scala call through a Kotlin singleton and a Java annotation on a Kotlin class. This covers simple declarations in one package and directory, not arbitrary build configurations. The earlier [JS/TS check](benchmarks/DEPTH.md#mixed-language-site-review) found 4/4 imports without linking four unbound names.

**Version status:** The CLI, worker and optional Node SDK share the preview version. The index format tracks compatibility, not release maturity. This is a source build, not a stable release or an installer. [Preview milestone](GOAL.md#next-milestone-a-fast-cloneable-preview).

**Java update:** Calls such as `Unit.ONE.size()` now resolve when the static field has the same declared type as its owner in the same file. [Java bytecode confirmed 3/3 calls](benchmarks/DEPTH.md#java-static-field-receivers), up from 0/3. Both CodeGraph builds found all three but also counted an abstract declaration as a call. Bloodgraph retained [all 27 earlier Java calls](benchmarks/DEPTH.md#java-local-and-nested-types). These are small fixtures, not a general Java score.

**SDK speed (portable, format 146 revision 3):** Alternating two 24-result searches took **17 µs** at the median, versus **137–138 µs** for CodeGraph. Looking up one cached ID was much slower: **20 µs** versus **0.125 µs**. These [warm SDK tests](benchmarks/SDK.md#direct-comparison-with-both-pins) used one reader and 55 TypeScript functions on macOS ARM64. They exclude startup. The [shared page budget](benchmarks/SDK.md#format-146-shared-page-budget) improved smaller alternating searches without raising the 64-row limit.

**Optional macOS SDK check:** On Apple Silicon, the [experimental workspace helper](sdk/node/README.md#optional-macos-workspace-check) reduced median ID latency from 17.5 to 10.7 µs in one order and 20.5 to 12.1 µs in reverse. [Direct ID reads still trail CodeGraph](benchmarks/SDK.md#format-146-macos-identity). This local build is off by default. It does not change the CLI or MCP server.

**SDK traversal (format 146 revision 5):** On a [dense three-hop graph](benchmarks/SDK.md#format-146-dense-neighbors), callers and callees took **0.38–0.41 ms** at the median, down from **1.24–1.32 ms** in revision 4. Both returned the same 49 neighbors in the same order. Short chains and direct callers still took longer than CodeGraph.

**Task context (format 146 revision 6):** The Blood CLI now builds only the requested output format. [JSON formatting used less CPU in three isolated examples](benchmarks/CONTEXT.md). All 320 measured CLI responses matched the prior bytes, but end-to-end times were mixed.

**Freshness (format 146 revision 6):** The [macOS ARM64 replay](benchmarks/EDITS.md#format-146-recovery-and-load-replay) passed 270/270 standard edits and two 30/30 maximum-load runs. The slowest edit took 1.91 seconds. Eight connected readers recovered after each of three interrupted writers in a separate test. This is not a daily-use guarantee.

**Indexing:** In a [four-round Linux review](benchmarks/VEINS.md), Veins indexed the three projects 3.43× faster than Bloodgraph 146 r2. Total CPU time was similar. Bloodgraph used less peak memory but more disk space. The selected call counts were close on these inputs, not across all languages.

## Support matrix

![Quickcheck: 39 of 40 projects passed. Swift returned one of three calls. Source builds tested on macOS ARM64 and Linux x64. No distribution is qualified.](docs/assets/support.svg)

The [alpha.2 Quickcheck](benchmarks/PREVIEW.md) found all expected symbols in **40/40** projects and **118/120** exact calls in each layout. Swift missed two calls. Each cell covers three small examples, not an entire language. See the [per-language rows](benchmarks/breadth-v137.csv) and [platform requirements](docs/SUPPORT.md). No platform has passed release qualification.

## Build and test

Tested on macOS ARM64 with [Blood 0.0.28](https://github.com/anomalyco/blood/tree/v0.0.28), Rust/Cargo 1.101, Clang, Python 3.12 and Node with npm (20 for prior builds, 24 for this preview and the optional SDK). Install Git, tar and Make. From this checkout:

```sh
make preview
bg="$PWD/dist/bloodgraph"
(
  demo=$(mktemp -d) && cd "$demo" || exit 1
  printf '%s\n' 'function render() {}' 'export function preview() { render() }' > demo.ts
  "$bg" index
  "$bg" callers render
  "$bg" path preview render
)
```

`make preview` checks the version across five source files, verifies the built CLI reports `0.1.0-alpha.2` and runs short CLI checks. Contributors can use `make test` for the full suite. The example creates a temporary project and leaves your working index alone. Expect one indexed file, one call, no incomplete files and a path from `preview` on line 2 to `render` on line 1.

The first build fetches pinned inputs into `.build/`, using `../codegraph` or `CODEGRAPH_SRC` if available. The Blood grammar generator uses npx at build time. Keep both `dist/` binaries together. Neither needs Node at runtime. See NOTICE for the kernel, OCaml, Tcl and Bash grammar licenses. No binaries are distributed. A successful test run exits zero and leaves `dist/bloodgraph` and `dist/bloodgraph-worker`. These are development builds. The [local reproducibility check](scripts/repro.py) builds two clean exports of a committed revision, not the working tree. To test a rebuilt pair against earlier and same-format binaries, follow the [migration and graph replay](docs/SUPPORT.md#verify-migration-on-the-rebuilt-pair).

Before profiling a local worker, run `make worker` and `python3 -B scripts/kernel.py --check`. The [input stamp](benchmarks/VEINS.md#rejected-runs-and-build-guard) can catch a stale build cache. Compare actual graphs too.

Use [disposable trials](docs/STORAGE.md) for benchmark scratch files. `make storage` previews reclaimable Cargo outputs without deleting them. Keep raw measurements and failure evidence separate from build trees.

See [production blockers](docs/BLOCKERS.md) before relying on the graph. The current reader and incremental writer checks are development diagnostics, not release or migration approval.

## Query a workspace

Use `bloodgraph -h` to list commands and `bloodgraph help sync` or `bloodgraph sync --help` for one command. Help works without an index.

Run the executable from the project root. To reuse the example above, change into the temporary directory containing `demo.ts` and set `bg` to the actual absolute executable path. Add `.bloodgraph/` to your local excludes before indexing. Use trusted workspaces; the index contains symbol names, signatures, paths and source hashes. Bloodgraph does not install hooks or change client registrations.

```sh
bg=/absolute/path/to/dist/bloodgraph
"$bg" index                      # rebuild the local SQLite graph
"$bg" status                     # inspect counts and incomplete files
"$bg" status --changes --json    # compare the index with files on disk
"$bg" files                      # first 1,000 paths with diagnostics
"$bg" query render --json        # names and locations
"$bg" node render                # exact name, qualified name or ID
"$bg" callers render             # also callees, impact (three hops)
"$bg" sync                       # after edits, moves or deletions
```

Plain `status` reads the last committed counts. Use [`status --changes`](docs/PARITY.md#pending-changes-and-access-failures) for a read-only scan. Check `pendingChanges` (added, modified and removed) and `resolutionChanged` (effective workspace mappings or framework roots). If access fails, restore access and retry. A failed sync leaves the previous graph in place; do not treat it as current.

Run `sync` explicitly. Use `sync --quiet` or `sync -q` for silent operation and check the exit status. Graph queries reflect the last committed index. `node` and `explore` verify content hashes before returning source. The scanner skips hidden and ignored files, nested Git roots, build directories and symlinks. Index linked worktrees separately. Files over 4 MiB are reported as incomplete. Positions use one-based lines and zero-based UTF-16 columns. Source results use exclusive end positions.

Experimental [workspace imports](benchmarks/WORKSPACES.md#format-58-replay) cover scoped pnpm dependencies with an explicit TypeScript source export. Run `sync` after changing workspace metadata, even if no source file changed. Missing manifests, alternative layouts and export conditions can leave valid calls unresolved.

For nested TypeScript calls like `this.app.scene.select()`, the [receiver check](benchmarks/WORKSPACES.md#nested-receiver-audit-on-format-60) follows two declared instance fields. An unknown receiver is not a reason to choose a same-named import. A declared method is not proof of runtime dispatch.

Close [SDK readers](sdk/node/README.md) before moving a workspace or replacing its index. Reopen them on the intended project afterward.

This checkout writes a Bloodgraph index (format 148). To try it without migrating, index a separate copy of the source. Otherwise, keep the old binary pair and a consistent SQLite backup of the companion index before running `sync`. An upgrade rebuilds facts in a transaction. Format 59 and later must have the original workspace owner record. If it is missing, restore a consistent backup in the original root or index a fresh copy. Do not edit the owner record. Older binaries cannot read the upgraded index. Roll back by restoring the matching pair and backup, not by opening a CodeGraph database. See the [migration rehearsal](docs/SUPPORT.md#local-relocation-rehearsal).

**Workspace mismatch:** do not reuse a copied index in a different project. Restore it to the original root or start with a clean source copy and build a new index there. Close old readers before migration. [Ownership and compatibility](docs/adr/079.md) are local checks, not authentication.

### If the index is incomplete

Check `bloodgraph status` and `bloodgraph files` in the indexed root. Correct the source if possible, run `bloodgraph sync`, then check the incomplete count again. Automatic fresh reads refuse incomplete results. A warning can coexist with partially recovered declarations. The [syntax recovery tests](benchmarks/DEPTH.md#syntax-recovery-at-96ce6f2) describe which edits cleared warnings and what they restored.

For a simple Delphi `.dpk` containing `package Bundle; contains ExampleUnit; end.`, use `bloodgraph node Bundle` to see the module and its source. General search omits modules. This [experimental reader](docs/adr/060.md) does not follow package dependencies or support directives, comments or explicit unit paths.

### Try the pinned public sample

With the M1 inputs prepared, run `python3 -B benchmarks/try_codegraph.py callers isSourceFile` from this checkout. The [isolated CLI trial](docs/DAILY.md) uses a temporary copy and home. It does not follow edits. Keep CodeGraph primary: the [format-59 maximum-load run](benchmarks/EDITS.md#maximum-load-on-format-59) missed 12 of 30 deadlines with eight readers. The [format-60 standard run](benchmarks/EDITS.md#standard-replay-on-format-60) passed 270/270 edits without that load. See the [production blockers](https://github.com/RobLe3/bloodgraph/issues/26#issuecomment-8248048725).

## Use alongside CodeGraph

For clients that launch elsewhere, `bloodgraph agent-config codex` prints a [project-bound entry](docs/SUPPORT.md#project-bound-mcp-launch) for review. Also accepts `vscode`, `cursor` or `claude`. It does not configure a client. The generated `serve --mcp --path ABSOLUTE_ROOT` requires an existing companion index and uses native tool names.

Start `bloodgraph serve --mcp` in the indexed root for fourteen read-only `bloodgraph_*` tools. Use `--compat codegraph` on a **separate connection** for CodeGraph names and the 2024-11-05 tools handshake. Only `codegraph_explore` is listed by default. Select more with `CODEGRAPH_MCP_TOOLS=explore,search,callers`. Use the basic query/symbol arguments, this root’s `projectPath` and an optional integer `maxFiles` (1–20) on explore. By default each session owns a read-only worker. Run `sync` after edits; restart the server if you replace its index file. Do not register duplicate tool names on the same client.

Native `bloodgraph_callers` and `bloodgraph_callees` accept `{"symbol":"run","file":"worker.ts","line":17,"directOnly":true,"limit":20,"offset":0}`. The optional one-based declaration start line requires a file. Without these filters, same-name declarations are combined. `directOnly` excludes relationships marked as callback-only **before** paging. A mixed direct and callback relationship still counts. Unmarked edges may be inferred, not proven dispatch. The native page defaults to 100 neighbors, compatibility to 20.

A bare call through a [defaulted callback parameter](benchmarks/RECEIVERS.md#defaulted-callbacks-v57) is not evidence that the default ran. Such calls can be missing from direct callers and impact results. The [Shopify status review](docs/PARITY.md#shopify-status-drift) also found that theme JSON can be skipped without a diagnostic.

CLI and MCP caller and callee lists keep direct calls before callback-only links. Within each group, external neighbors come before links among the selected definitions. Calls inferred from [inline object parameters](docs/adr/069.md) rank after otherwise equal neighbors. Use the MCP offset to continue a full page.

Both MCP profiles show a declaration calling itself as a `Self-call:` note on the first page, without using a neighbor slot. Up to eight declarations are shown; narrow by file if the list is truncated. A call to a different definition with the same name is a normal neighbor. The CLI still lists distinct neighbors only.

For small workspaces, append `--fresh` after the other MCP flags to allow **writes to the existing native Bloodgraph index**. On a tool request it scans all eligible paths and hashes their contents. If needed it syncs. If a peer commits first, a waiting reader [retries on the new snapshot](docs/adr/051.md) rather than waiting for its own turn to write. It checks the files against the same read transaction before and after computing an answer and discards the answer if the second check fails. Retry after writes finish. It refuses incomplete results and will not automatically migrate a stale CodeGraph import. Fix diagnostics or run an explicit sync. This is not a watcher or an atomic snapshot of concurrent filesystem writes. Both scans add latency even on unchanged projects. Edits between scans or after a file's last check can go undetected.

Each worker may retain up to 8 MiB of verified source text (256 entries maximum) in memory until eviction or disconnect. A source request still reads the file and checks all bytes against the version verified for its indexed hash. No timestamps or cached replies stand in for the check.

Leave existing sessions on CodeGraph. Bloodgraph neither reads their private history nor takes over their sockets. To stop using it, close its connection. Test coexistence with `python3 tests/coexist.py` and CodeGraph 1.6.7 on PATH.

[v1.0.0 goal](GOAL.md) · [Release tracker](https://github.com/RobLe3/bloodgraph/issues/26) · [Roadmap](ROADMAP.md) · [Architecture](docs/architecture.md) · [Progress](PROGRESS.md)

## Benchmarks

### Source preview · Linux x64

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/preview-still.svg">
  <img src="docs/assets/preview.svg" alt="Bloodgraph 148 r2 vs 147 r2. Median indexing time fell by 4.4–16.9%, CPU rose by 1.3–12.4% and peak RSS rose by 2.4–6.5%." width="100%">
</picture>

The [independent alpha.2 review](benchmarks/PREVIEW.md) compared **two Bloodgraph revisions** on 1,233 files. The project names identify the source inputs. Indexing finished sooner at the median but used more CPU and memory. This is separate from the [macOS parser experiment](benchmarks/VEINS.md#bounded-parser-window).

<details>
<summary>Compare the four pairs per snapshot</summary>

| Source | Elapsed | CPU time | Peak RSS | Faster pairs |
|---|---:|---:|---:|---:|
| CodeGraph | -5.7% | +12.4% | +2.4% | 2/4 |
| Excalidraw | -16.9% | +6.4% | +6.5% | 3/4 |
| TypeScript | -4.4% | +1.3% | +2.5% | 2/4 |

Change in medians from 147 r2 to 148 r2. Lower is better. Open `preview.html` in the [benchmark kit](benchmarks/Bloodgraph-Benchmark.zip) for absolute figures by metric.

</details>

### Historical launch comparison

The [launch post](https://lnkd.in/p/e9Q3pbCq) reported these early Linux results on **1,233 JavaScript and TypeScript files**. Each column has its own scale, starting at zero. Lower is better.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/launch-still.svg">
  <img src="docs/assets/launch.svg" alt="Historical Linux comparison of indexing time, memory and median MCP search latency. Exact measurements follow." width="100%">
</picture>

**Explore the chart:** expand a comparison below, or [download the benchmark kit](benchmarks/Bloodgraph-Benchmark.zip), [verify the checksum](benchmarks/portable/README.md#verify-the-download-and-choose-a-candidate), extract it and open `launch.html`. The offline chart lets you switch metrics, change the reference and replay the bars. To skip motion, use the [static chart](docs/assets/launch-still.svg).

<details>
<summary>Compare with CodeGraph</summary>

| Metric | Bloodgraph | CodeGraph | Reduction |
|---|---:|---:|---:|
| Index time | 11.02 s | 198.77 s | 94.5% |
| Memory | 150 MiB | 1,791 MiB | 91.6% |
| Median MCP search | 0.378 ms | 1.837 ms | 79.4% |

</details>

<details>
<summary>Compare with Codebase Memory</summary>

| Metric | Bloodgraph | CBM | Reduction |
|---|---:|---:|---:|
| Index time | 11.02 s | 26.43 s | 58.3% |
| Memory | 150 MiB | 338 MiB | 55.6% |
| Median MCP search | 0.378 ms | 1.929 ms | 80.4% |

</details>

<details>
<summary>Launch measurements in plain text</summary>

| Tool | Index time | Memory | Median MCP search |
|---|---:|---:|---:|
| Bloodgraph | 11.02 s | 150 MiB | 0.378 ms |
| Codebase Memory (CBM) | 26.43 s | 338 MiB | 1.929 ms |
| CodeGraph | 198.77 s | 1,791 MiB | 1.837 ms |

</details>

These are historical figures, not a result for the current build. Indexing fewer relationships can make a tool look faster. The [independent review](docs/REVIEW-2027-01-01.md) found differences in call counts. Compare graph coverage before comparing speed. An MCP search also measures a different operation from an SDK lookup.

**External reviewers:** download the [benchmark ZIP](benchmarks/Bloodgraph-Benchmark.zip) and [SHA-256 file](benchmarks/Bloodgraph-Benchmark.zip.sha256) from the same commit. The [run guide](benchmarks/portable/README.md) starts with an offline correctness check and explains how to measure both pinned CodeGraph builds. Use its `constructors` command with Clang for the independent C++ check. The ZIP contains the test tools, not the product binaries.

The [macOS SDK checks](benchmarks/SDK.md#format-85-macos-path-checks) improved local lookup medians, but both CodeGraph pins still win warm ID reads. The [SDK path comparison](benchmarks/SDK.md#format-70-sdk-paths) found faster wide traversals but slower short paths than both CodeGraph pins. It does not measure CLI or MCP traversal.

The [optional SDK](sdk/node/README.md) batches broad search results and supports `getNodesByIds` in one verified snapshot. [Reusing endpoint rows after repeat requests](benchmarks/SDK.md#format-71-disjoint-endpoints) sped up repeated batches, but warm ID lookups remain slower than CodeGraph. [Warm page tests](benchmarks/SDK.md#format-64-page-hydration) compare two Bloodgraph readers, not CodeGraph.

The [short language benchmark](benchmarks/LANGUAGE-KIT.md) checks why an unrelated file can change TypeScript refresh behavior and compares search by interface. It does not establish a general speed advantage.

## Language coverage

Start with the [language audit](benchmarks/DEPTH.md) for cross-file calls and the [40-project Quickcheck](benchmarks/QUICKCHECK.md) for symbol and call coverage. A parser can find every file and still miss calls. Open a language group below for supported cases and known gaps.

<details>
<summary>TypeScript, TSX, JavaScript and JSX</summary>

TypeScript navigation now distinguishes [catch bindings](benchmarks/RECEIVERS.md#catch-bindings) from outer variables. [Namespace parameters](benchmarks/RECEIVERS.md#namespace-parameter-types) can resolve to a class or interface in their own declaration block. Functions can also use [explicitly typed module caches](benchmarks/RECEIVERS.md#module-cache-annotations). A call such as `this.fetch().catalog.lookup()` can follow a [declared instance field](benchmarks/RECEIVERS.md#instance-fields-on-factory-results) on the returned class. Dynamic receivers and ambiguous patterns can still leave calls unresolved.

[Format 68](benchmarks/RECEIVERS.md#asserted-selections-and-factory-results-on-format-68) follows TypeScript assertions on fields and indexed values, plus non-null assertions on direct factory results. It recovered 12 Microsoft TypeScript answers in development. A declared method is not a trace of what executed.

[Format 66](benchmarks/RECEIVERS.md#local-pattern-scopes-on-format-66) stops linking calls through destructured locals, lexical iteration variables and caught values to unrelated global functions. [Format 67](benchmarks/RECEIVERS.md#destructured-namespace-functions-on-format-67) resolves direct and renamed functions picked from runtime namespace imports in local const patterns. This does not cover dynamic require calls.

[Format 65](benchmarks/RECEIVERS.md#destructured-parameters-on-format-65) distinguishes destructured TypeScript and JavaScript parameters from unrelated globals. It does not infer a runtime argument from a default or property name.

[Format 63](benchmarks/RECEIVERS.md#plain-parameters-on-format-63) distinguishes simple TypeScript and JavaScript parameter calls from unrelated global functions. It does not infer which callback an invocation supplied.

[Format 61](benchmarks/RECEIVERS.md#local-factories-on-shared-lines-format-61) distinguishes a local factory from a separate method call on the same line in a narrow TypeScript case. It does not generally resolve ambiguous calls.

See the [language audit](benchmarks/DEPTH.md), [TypeScript call checks](benchmarks/RECEIVERS.md) and [edit workloads](benchmarks/EDITS.md) for what has actually been measured. Recognizing a file does not establish that its calls resolve correctly. The [TypeScript scope checks](benchmarks/RECEIVERS.md#scope-and-field-evidence-v50) cover captured constants, field chains and simple awaited factories. [Guarded reassignment](benchmarks/RECEIVERS.md#guarded-reassignment-v51) covers one checked fallback to the same nominal type. The [destructuring check](benchmarks/RECEIVERS.md#destructured-results-v52) follows simple constant bindings through a named interface. [Inline parameter types](benchmarks/RECEIVERS.md#inline-parameters-and-imported-constants-v53) and exported instances use different evidence. The [nested binding checks](benchmarks/RECEIVERS.md#nested-bindings-and-inherited-instances-v54) cover inherited instance methods and literal indexed field types. A field definition is not proof of runtime dispatch. A [cold comparison](benchmarks/COLD.md#two-repository-cold-replay-at-1938c37) covers two repositories, with different call counts and a small slowdown against our previous build. The [dense update check](benchmarks/EDITS.md#dense-publication-and-controlled-load) measures eight live readers during compilation and indexing. Format 68 passed 270/270 standard edits but [missed 10 of 30 loaded deadlines](benchmarks/EDITS.md#maximum-load-failed-on-format-68) with two compiler builds, two indexing jobs and eight readers. The [format 146 replay](benchmarks/EDITS.md#format-146-recovery-and-load-replay) passed both full-load runs and the separate staggered check. Keep CodeGraph primary until daily use is qualified.

</details>

<details>
<summary>Python, Ruby and PHP</summary>

**Python navigation is experimental.** [The January replay](benchmarks/PYTHON.md) recovered all 500 explicit imports and 1,000 local calls. A [saved import](benchmarks/PYTHON.md#python-rebindings) can retain its original target after an unconditional local reassignment. Conditional and dynamic writes can leave calls unresolved. Local callback values are [references, not calls](benchmarks/PYTHON.md#value-references-and-syntax-recovery). Malformed Python can produce a partial graph with warnings; fresh mode refuses incomplete updates. Explicit imports can traverse [namespace packages under the workspace root](benchmarks/PYTHON.md#single-root-namespace-packages). [Scope checks](benchmarks/PYTHON.md#python-scope-ownership) cover comprehensions and nonlocal writes. [The larger CPython replay](benchmarks/AGENT-REVIEW.md) found [1,021 of 1,022 imported pairs](benchmarks/AGENT-REVIEW.md#python-targets) on 683 verified files, not all callers. Star imports do not establish positive bindings. Mutable targets, additional search roots, dynamic dispatch and callback references remain incomplete.

For Python, `bloodgraph status --json` reports [unresolved import calls](benchmarks/PYTHON.md#empty-caller-diagnostics) in `callCoverage.unresolvedPythonImportCalls`. This is a workspace count. Zero unresolved imports or incomplete files does not mean every call resolved. Before deleting or moving a symbol, inspect its imports, references and runtime registration independently.

Ruby can follow [some same-file class relationships](benchmarks/DEPTH.md#ruby-class-resolution), including scoped superclasses and simple singleton calls. A call to `Worker.build` does not identify the target of a subsequent `.run`. Dynamic constant lookup and runtime method changes are not fully modeled.

[Format 62](benchmarks/DEPTH.md#ruby-block-controls-on-format-62) stops treating explicit Ruby block parameter reads as method calls. See [SDK measurements by format](benchmarks/SDK.md) before comparing readers.

[PHP function imports](benchmarks/DEPTH.md#php-function-imports) can follow an explicit `use function` alias to a file loaded with `require_once __DIR__ . '/fees.php'`. This does not resolve Composer autoloading or dynamic includes.

</details>

<details>
<summary>Rust, C++, Objective-C, Swift and Zig</summary>

Rust can follow [typed fields and owned method results](benchmarks/DEPTH.md#rust-field-dispatch) within a file, including some concrete trait defaults. It distinguishes [same-file record variant construction](docs/adr/118.md) from pattern matching in plain, unambiguous declarations. It handles [some explicit file modules](docs/adr/107.md), including direct block aliases and [some typed child-module calls](docs/adr/136.md), but not arbitrary module paths or nested imports. [Go and Java package calls](docs/adr/108.md) cover simple sibling functions, static methods and [selected parameter calls](docs/adr/135.md), not general build or classpath resolution. Ruby can follow [literal relative loads](docs/adr/112.md) to simple singleton methods. Bloodgraph extracts [selected file-scope C++ variables](benchmarks/DEPTH.md#cpp-file-variables), including function pointers. A pointer name alone does not establish a call target. Bloodgraph recognizes [selected unbraced C++ aliases](benchmarks/DEPTH.md#cpp-linkage-aliases) under literal language linkage. C and C++ can link simple sibling functions through visible prototypes. [Selected zero-argument calls](benchmarks/DEPTH.md#header-visibility) also work with one quoted sibling header or a named C++ namespace. Macros, header guards and general include paths remain unsupported by this route. The [cross-file controls](benchmarks/AGENT-REVIEW.md#external-linkage) match both CodeGraph pins on these fixtures, not on all projects.

[Qualified C++ calls](benchmarks/DEPTH.md#cpp-qualified-calls) can resolve a namespace function or a public method on a typed pointer in the same file. In Objective-C++, a method can also call through a declared instance variable. This identifies the declaration, not a runtime override.

[Objective-C class messages](benchmarks/DEPTH.md#objective-c-class-messages) can link to a sibling implementation when both files import the same quoted header. The selector includes every colon. This does not cover framework search paths or runtime method replacement.

Swift support is experimental. Bloodgraph resolves [some implicit calls](benchmarks/DEPTH.md#swift-instance-calls) inside simple structs and final classes. It distinguishes [function values from calls](benchmarks/DEPTH.md#swift-values-and-stored-receivers) and can follow some stored receivers inside computed properties. With a simple literal SwiftPM manifest, [some parameter calls](benchmarks/DEPTH.md#swift-package-receivers) and [zero-argument static calls](benchmarks/DEPTH.md#swift-static-receivers) resolve across files within a declared target. Bloodgraph does not execute the manifest or infer that unrelated files share a module. A [Swift extension](docs/adr/138.md) no longer counts as a second type for direct local references. Matching names in [independent sibling targets](benchmarks/DEPTH.md#swift-sibling-targets) no longer hide selected local references and calls. Calls through [numeric tuple positions](benchmarks/DEPTH.md#swift-tuple-invocations) retain the position, not a guessed destination. General overloads, property chains and closure dispatch remain incomplete. An empty caller list is not proof of non-use.

[Experimental Zig](benchmarks/DEPTH.md#zig-module-calls) follows direct top-level calls, literal `.zig` imports and simple public aliases. It checks visibility and argument counts. It does not evaluate build scripts, resolve arbitrary packages or require Zig at runtime.

</details>

<details>
<summary>Java, Go, Kotlin, Scala, C#, VB.NET and F#</summary>

[Java and Go package calls](benchmarks/DEPTH.md#unrelated-edits) can survive unrelated explicit imports. Simple Rust lint lists no longer hide child modules. Selected [zero-argument imports](benchmarks/DEPTH.md#package-imports) resolve with a simple Go module and explicit alias or a public Java static method under a conventional package path. Other imported calls can still be missing. Verify empty caller lists independently. Java also resolves [selected calls between top-level types](benchmarks/DEPTH.md#java-record-calls) in one file, including implicit record accessors. This does not identify runtime overrides.

[Experimental Kotlin and Scala](benchmarks/DEPTH.md#kotlin-and-scala-objects) link explicit package objects and simple imported aliases. A parameter or local binding can hide an object of the same name. [Declared instance calls](benchmarks/DEPTH.md#declared-jvm-receivers) can follow explicit parameter types, immutable copies and selected fields. Runtime overrides remain incomplete.

[Experimental C# and VB.NET](benchmarks/DEPTH.md#c-and-vb-module-calls) follow simple qualified calls to public static or module methods in sibling files. Bloodgraph does not evaluate MSBuild. Instance calls can still be missing, even when all files indexed successfully.

[Experimental F#](benchmarks/DEPTH.md#fsharp-module-calls) follows direct calls in named `.fs` modules, including simple abbreviations, opened modules and pipelines. It assumes the indexed modules belong to one compilation with providers first. It does not evaluate project files or execute scripts.

</details>

<details>
<summary>Dart, Pascal, Fortran, Julia, OCaml and Haskell</summary>

Dart support is experimental. Bloodgraph handles [some local constructions](benchmarks/DEPTH.md#dart-construction-sites-on-format-64) and [relative imports and re-exports](benchmarks/DEPTH.md#dart-library-calls) for simple top-level calls. A [function passed as a value](benchmarks/DEPTH.md#dart-function-values) can now have a reference without a call. This covers simple same-file uses, not package dependencies or conditional imports. In a [Dart typedef](benchmarks/DEPTH.md#dart-typedef-scope), a prefixed class can resolve through a relative import instead of a local namesake. [Named constructors and static calls](benchmarks/DEPTH.md#dart-class-member-calls) can link to their declarations in the same file. Reading a [static Dart getter](benchmarks/DEPTH.md#dart-static-reads) can now show a call. Taking a static method as a value records a reference instead. An [imported Dart parameter type](benchmarks/DEPTH.md#dart-imported-receivers) can identify a declared method, not runtime overrides. Calls through instance fields or getters can still be missing.

[Pascal unit support](benchmarks/DEPTH.md#pascal-unit-visibility) is experimental. Bloodgraph follows some same-directory `uses` clauses, including qualified calls and calls without parentheses. It can [distinguish a forward class from its definition](benchmarks/DEPTH.md#pascal-forward-classes-and-helpers) and follow simple class and record helpers. It also resolves [some inherited calls](benchmarks/DEPTH.md#pascal-inherited-calls) with no arguments or a single Integer. For [bare statements](benchmarks/DEPTH.md#pascal-implicit-statements), a nested procedure can take precedence over a same-named method. [Argument checks](benchmarks/DEPTH.md#pascal-explicit-calls) cover selected direct routines, not general type checking. Arbitrary unit search paths, conditional builds and general overload resolution remain unsupported.

[Pascal unit calls](benchmarks/DEPTH.md#pascal-empty-argument-lists) include empty parentheses and an ObjFPC mode directive directly after the unit header. Conditional declarations and includes can still leave calls unresolved.

[Experimental Fortran](benchmarks/DEPTH.md#fortran-module-calls) follows direct calls to module procedures in free-form source. It recognizes simple `use` imports, renames and private procedures. It does not read compiled modules or evaluate preprocessors. Generic and type-bound calls can be missing.

[Experimental Julia](benchmarks/DEPTH.md#julia-module-calls) follows direct calls through literal relative includes, simple module qualifiers and selected relative imports. It distinguishes imported names from local bindings and skips ambiguous methods. It does not evaluate Julia source, load packages or infer full multiple dispatch.

[Experimental OCaml](benchmarks/DEPTH.md#ocaml-compilation-units) follows direct applications of top-level functions and simple module aliases within one directory. A sibling `.mli` restricts visible names. It does not interpret Dune settings or infer arbitrary opens. No OCaml installation is needed for indexing.

[Experimental Haskell](benchmarks/DEPTH.md#haskell-module-calls) follows direct applications in `.hs` files through module declarations, qualified imports, aliases and explicit import or export lists. It distinguishes a partially applied function from a call with all declared arguments. It does not evaluate Haskell or load a Cabal project.

</details>

<details>
<summary>Bash, Tcl, Perl, Lua, Luau, R and CFScript</summary>

[Experimental Bash](benchmarks/DEPTH.md#bash-script-visibility) indexes `.sh` and `.bash` functions. It follows literal paths such as `source ./lib.sh` under the project-root assumption. It never runs project scripts or searches PATH. Dynamic commands and load order can leave callers unresolved.

[Experimental Tcl](benchmarks/DEPTH.md#tcl-script-visibility) follows literal procedure calls and explicit sources relative to the project root. It does not execute scripts, resolve arbitrary dynamic commands or require Tcl at runtime. Variable reads do not count as calls.

[Experimental Perl](benchmarks/DEPTH.md#perl-package-calls) indexes `.pm` and `.pl` as Perl. It follows named calls through literal module loads under the project root or `lib/`, without running Perl. Dynamic imports, custom search paths and object dispatch can leave callers unresolved. Check results before refactoring.

[Experimental Lua and Luau](benchmarks/DEPTH.md#lua-and-luau-tables) follow calls through simple returned tables. Lua assumes a project-root module such as `require("rates")`. Luau supports a sibling such as `require("./rates")`. Custom loaders and runtime changes can invalidate these assumptions.

[Experimental R](benchmarks/DEPTH.md#r-source-environments) follows simple calls such as `rates$tax(x)` after `rates <- new.env()` and `sys.source("tax.R", envir = rates)`. This assumes a workspace-root launch and a function-only provider. Bloodgraph does not run your R files. Dynamic loads and parameter receivers can still leave callers missing.

[CFScript query detection](benchmarks/FRAMEWORKS.md#cfscript-query-boundaries) distinguishes bare SQL queries from member and dynamic calls across Unicode separators. These checks cover static references, not runtime SQL behavior.

</details>

<details>
<summary>Clojure, Erlang, Elixir, Solidity and Terraform</summary>

[Experimental Clojure](benchmarks/DEPTH.md#clojure-namespace-calls) follows direct calls in `.clj` files, including simple namespace aliases and explicit referred names. It assumes classpath roots at the project root or `src/`. It does not expand macros, load a JVM or execute project code.

[Experimental Erlang](benchmarks/DEPTH.md#erlang-module-calls) follows literal module calls and explicit imports to exported functions of the right arity. Duplicate modules, dynamic calls and preprocessor forms can leave callers missing.

[Experimental Elixir](benchmarks/DEPTH.md#elixir-module-calls) follows direct module calls, simple aliases, explicit imports and pipelines in `.ex` and `.exs` files. It distinguishes capturing a function from calling it. It does not execute Mix, expand macros or resolve dynamic module receivers.

[Experimental Solidity](benchmarks/DEPTH.md#solidity-named-imports) follows named relative imports such as `import {Rates as Charges} from "../lib/Rates.sol";`. A call on a typed interface parameter points to its declaration, not a deployed implementation. Remappings and same-arity overloads can leave callers missing.

[Terraform references](benchmarks/DEPTH.md#terraform-module-addresses) are experimental. Bloodgraph follows inputs, locals, resources, data sources and module addresses within a directory. It follows [explicit provider selections](benchmarks/DEPTH.md#terraform-provider-selections) when a single configuration matches. It can [recover a following output](benchmarks/DEPTH.md#terraform-sibling-recovery) after a stray bracket. Treat warnings as partial results. It does not evaluate configuration or infer a child module's output implementation.

</details>

## How it works

Blood runs the CLI, MCP server, result ranking, context formatting and shortest-path search. A Rust worker handles parsing, SQLite and initial call resolution. It uses [CodeGraph's native kernel](https://github.com/colbymchenry/codegraph/tree/84428f9836c126e8fff812c0e4bb592d0bc3f13f/codegraph-kernel) with [two newer CFML readers](benchmarks/FRAMEWORKS.md#nested-cfml-sql-expressions-v55), a [Ruby quoted-append repair](benchmarks/DEPTH.md#ruby-quoted-appends) and [Blood's Tree-sitter grammar](https://github.com/anomalyco/blood/tree/v0.0.28/editors/tree-sitter).

M1–M4 passed on earlier builds. The [replacement checks](docs/PARITY.md) and [platform qualification](docs/SUPPORT.md) are incomplete. [Current progress](PROGRESS.md) lists the tested revisions and remaining release gates.

## Follow the milestone

Run `python3 scripts/progress.py` for a live GitHub issue summary and recorded development scores. The latest exact-answer count and the check for lost identities are separate. Add `--watch` to print inline terminal bars every 15 minutes until Ctrl+C. The [paired edit report](benchmarks/EDITS.md#linked-edit-order-check-on-v57) compares two Bloodgraph builds, not CodeGraph. The monitor lists outstanding P0 and P1 sub-issues of [#26](https://github.com/RobLe3/bloodgraph/issues/26). Only issues closed as completed count. The six milestone checkboxes and the original M1 backlog remain separate. Site preservation counts groups with no lost exact identifiers or new competing targets, independently of total scores. Development scores, method targets, graph comparisons and edit workloads come from recorded evidence.

The [format 146 replay](benchmarks/EDITS.md#format-146-recovery-and-load-replay) met every edit deadline. All nine standard p95s rose against an earlier unpaired sample. That comparison cannot establish the cause.

The [warm SDK diagnostic](benchmarks/SDK.md#warm-sdk-diagnostic-on-15466d2) beat both pinned medians on four synthetic workloads. None reached the 2× target. This does not establish a general advantage for real projects.

The [empty-export guard](benchmarks/EDITS.md#empty-exported-instance-set) reduced explicit sync time on Microsoft TypeScript. This is a comparison with an earlier Bloodgraph build, not a loaded freshness pass or a win over CodeGraph.

The monitor separates the nine-cell edit matrix, earlier development stress matrix and individual load trials. For [maximum load](benchmarks/EDITS.md#format-146-recovery-and-load-replay), read three numbers: deadlines met, edits fully covered by two builds and two indexing jobs, and edits meeting both conditions. All three must reach 30/30. A timely answer without full overlap is not a pass. Instrumented runs diagnose delays; they do not qualify release binaries.

Graph bars count languages with identical declaration and relationship sets on the fixtures, not full language support. Refreshing the monitor does not rerun benchmarks. These figures do not measure engineering hours or CodeGraph parity. See the [M1 replay](benchmarks/REPLAY.md). The command does not start development work or install a background service.

## Inspect Blood contracts

Use `bloodgraph needs example.total` to list explicit service requirements and `bloodgraph implementations example.Counter.count` to find implementing layer operations. Use `bloodgraph fails example.measured` for explicitly declared failure types. `bloodgraph providers example.main` shows directly named layers in provide blocks; for a service it shows the named default. These are declarations, not observed runtime choices. The corresponding native MCP tools take a `symbol` argument. The compatibility catalog does not advertise them.

The index distinguishes a call to a service from its possible implementations. A layer or trait implementation is not evidence that a call used it. Generic calls with explicit arguments can link to their declarations. Arbitrary receiver inference, cross-package imports and generic specialization are not established.

## Inspect Next.js routes

Run `bloodgraph handlers 'GET /api/reports/:id'` or `bloodgraph navigates Home`. The two native MCP tools take a `symbol` argument. For repeated names use the ID returned by `query --json`. A project needs an indexed Next config or a readable package manifest that declares Next. No JavaScript runs. After edits use `sync` or the explicit fresh mode. See [the tested patterns and gaps](benchmarks/FRAMEWORKS.md).

## Inspect Rust implementations

Use `bloodgraph implementations Paint` for implementing types and `bloodgraph implementations Paint::paint` for corresponding methods. The prototype handles ordinary `src/` modules, simple grouped and renamed imports, and direct calls on concrete parameter types. For a simple `let x = Ink;`, it follows a uniquely identified unit struct after the binding. For a method used through a single inline trait bound, try `bloodgraph needs render`. The bound does not determine the concrete callee. [Same-file Rust checks](benchmarks/DEPTH.md#rust-site-review-v56) also cover directly named struct literals, functions passed as values and one immediate method after a zero-argument factory returning `Self`. A trait implementation link is not a call. Nested bindings, complex bounds and ambiguous receivers can remain unresolved. It does not evaluate Cargo features, expand macros or implement the Rust type checker.

[CodeGraph replacement checklist](docs/PARITY.md) · [Upstream inventory](docs/codegraph-inventory.json)

[Experimental snapshot import](docs/SNAPSHOTS.md) requires a cooperating producer, the same source tree and no existing Bloodgraph storage. It never restores a live session from the index.

## Optional compatibility tools

Set `CODEGRAPH_MCP_TOOLS=explore,search,callers,callees,impact,node,files,status` on the separate compatibility connection to expose the eight tested names. See [scoped source reads](docs/SNAPSHOTS.md#resume-a-task-without-moving-a-connection). Search and direct neighbors accept limits of 1–100. Impact supports depths 1–5. File listings support path and glob filters, tree depth 1–20, flat, grouped and package views. The package view checks for a named `package.json` or `composer.json` in the workspace at request time. Listings stop at 1,000 matches or the text budget.

Both read-only profiles use the four CodeGraph behavioral hints. A session with `--fresh` can write the companion index and advertises `readOnlyHint: false`. These tools do not promise identical output, ranking or client behavior. In particular, a recognized search filter does not imply support for its framework. Cross-project queries remain disabled. Run `python3 tests/continuity.py --node /path/to/node24` to check the selected input fields and exercise a host-managed task change in temporary projects.

## Experimental parser coverage

The v12 scanner also indexes additional languages and embedded documents using the pinned kernel. See [the 202-file comparison](benchmarks/LANGUAGES.md) before relying on an extension. These routes can increase index scope, change snapshot compatibility and produce recovery diagnostics. Symbol extraction is not full code intelligence. Use `status` and `files` to check your workspace.

## Trace file imports

These examples assume an indexed project that contains `src/utils.ts` and the executable at `dist/bloodgraph`. Substitute your own paths. An importing `src/utils.test.ts` should appear in `affectedTests`. The pipeline reads unstaged changes to tracked files.

```sh
dist/bloodgraph cycles --json
dist/bloodgraph affected src/utils.ts --depth 5 --json
git diff --name-only | dist/bloodgraph affected --stdin --quiet
```

Run from the indexed root. `cycles` groups mutually dependent files and exits 1 if it finds a group. `affected` follows reverse imports to likely test files. It stops at tests and uses five hops by default. These commands use the last committed graph and may miss unresolved imports, aliases and generated dependencies. Use relative paths. Custom filters, cross-tier links and arbitrary roots are not supported. The prototype refuses file graphs above 100,000 nodes or 500,000 links.

### Task context

Run `dist/bloodgraph context explain updateView --format json --max-nodes 8` or use Markdown (default). Add `--no-code` for structure only. The scope is the current indexed root (`--path .`); arbitrary roots are not supported. Choose 1–100 nodes, default 20.

Bloodgraph searches for up to three entry points, follows one hop of calls in both directions and reports omissions. It includes up to five complete declaration spans of at most 1,500 UTF-16 units each. A requested source read fails if the file no longer matches the index. Structure-only queries use the last sync. If the response would exceed 64 KiB, Bloodgraph keeps a smaller set of nodes from the same snapshot and removes dangling edges and unrelated source blocks. It reports omissions and refuses the request if even one entry point will not fit. This is not CodeGraph's full ranking, metadata or graph expansion.

### Offline call viewer

From an indexed root, run `dist/bloodgraph ui updateView --html > /path/to/new-private-file.html` and open the file in a browser. Use a new, private destination outside the project. Even without source the file contains the query, paths and symbol names. Add `--include-code` to embed up to five verified declarations. The file stays unchanged when the project changes.

Press `/` to filter by symbol or file, Enter to jump, Escape to clear. Select a caller or callee to change focus. The snapshot contains one hop around up to three matches, not every edge of every neighbor. Use `--max-nodes 1…100` to control the size. The alias `web` has the same behavior. No web server, live refresh or saved trails.

### TypeScript method calls

For `import type { Transport as Net } from "./api"`, a parameter typed as `Net.Queue` can link `queue.send()` to the exported class method. The type import alone does not make `Net.Queue.open()` a valid runtime call. A default export such as `class Queue { ... }; export default Queue` supplies the default type, not a named export. For a field typed as `Cache<string, string | null>`, Bloodgraph looks for methods on `Cache`. It does not choose between `Cache<string> | Other`. A constant initialized by a typed factory can retain its target inside a simple loop or inline callback. A nested function can also call methods on a constant created with `new` in an enclosing top-level function. The constructor name is resolved where the object was created.

For `const out = build().output(); out.append()`, [one intermediate method](docs/adr/062.md) can resolve when the factory and method each declare an unambiguous class result. A getter is not the same as a method. Reassignment and captured factory results in separately indexed functions can still leave calls unresolved.

These are static links. They do not identify which implementation ran.

### Callback attribution

In JS and TS, `function[callback]` means the edge comes from a call inside an anonymous function argument. The enclosing symbol remains searchable. JSON graph rows use `via_callback`, and context edges use `callback_calls`. If both a direct and a callback path reach a result, the direct path takes precedence. Impact and shortest paths still include callbacks. This is lexical evidence, not proof the callback runs. It does not cover every wrapper, event or dynamic dispatch pattern. Imported graphs lack this additional attribution until rebuilt.

### Optional Node embedding

**Concurrent opens:** The Node reader now waits briefly for SQLite locks. The [one-file test](benchmarks/SDK.md) passed with 1, 8 and 32 readers on macOS ARM64. A persistent lock still raises an error, never an empty result. [Missing search and traversal tables](benchmarks/SDK.md#format-60-reader-projections) also fail the reader check.

[SDK search](benchmarks/SDK.md) now avoids a CLI launch for simple single matches. The first ambiguous search still invokes Blood.

The [Node reader](sdk/node/README.md) opens a Bloodgraph index for exact lookup, ranked search, verified source and graph traversal. It does not replace the full CodeGraph SDK. See the [proposed support matrix](docs/SUPPORT.md) before considering migration.
