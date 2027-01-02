<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="https://github.com/RobLe3/bloodgraph/raw/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/assets/bloodgraph-still.svg">
  <img src="https://github.com/RobLe3/bloodgraph/raw/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/assets/bloodgraph.svg" alt="Bloodgraph — Local code intelligence for AI coding agents" width="100%">
</picture>

**What calls this function? Which tests could a change affect? How does one symbol reach another?** Bloodgraph builds a local SQLite index of your source tree. You can query it from a terminal or let a coding agent explore it over MCP. Neither the CLI nor the MCP server needs Node at runtime.

[Latest build](https://github.com/RobLe3/bloodgraph/tree/checkpoints/latest) · [Features](#development-highlights) · [Support matrix](#support-matrix) · [Benchmarks](#benchmarks) · [Language guide](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/README.md#language-coverage) · [Progress](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/PROGRESS.md)

> **Experimental. Keep CodeGraph installed.** The source on `main` is an older snapshot. The features and test results below describe [development format 148](https://github.com/RobLe3/bloodgraph/tree/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e). An empty caller list does not prove that a symbol is unused.

## Try the latest build

**Source preview: `0.1.0-alpha.2`** · Not a stable release. Use the checkpoint branch below, not the older default checkout.

Use a fresh directory, a disposable workspace and the [build prerequisites](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/README.md#build-and-test). Keep the launcher and worker from the same build. Neither should open a CodeGraph index.

```sh
git clone --branch checkpoints/latest --single-branch https://github.com/RobLe3/bloodgraph.git bloodgraph-latest
cd bloodgraph-latest
git rev-parse HEAD
make preview
./dist/bloodgraph --version
```

Record the full commit for comparisons. To reproduce this exact format 148 revision, run `git switch --detach bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e` in the fresh clone before building. The first checkpoint of a format can have an older SDK. See the [CLI examples](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/README.md#query-a-workspace), [MCP setup](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/README.md#use-alongside-codegraph) and [Node SDK](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/sdk/node/README.md).

## Development highlights

![Call paths, impact analysis and local MCP. Recent changes cover Java records and parameterized receivers, qualified C++ calls and Objective-C++ pointer calls.](docs/assets/features.svg)

Follow a call from a symbol to its definition, see which tests it might affect, or give your agent a local [task context](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/README.md#task-context). The latest changes resolve [Java record accessors](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/DEPTH.md#java-record-calls), [parameterized receivers](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/DEPTH.md#java-parameterized-receivers) and [qualified C++ and Objective-C++ calls](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/DEPTH.md#cpp-qualified-calls) in specific compiler-checked cases. They identify declarations, not the method that ran at runtime.

**Faster indexing:** On macOS ARM64, the latest worker cut median indexing time by **17% on CodeGraph, 21% on Excalidraw and 9% on TypeScript** compared with the same code without parser buffering. All 48 builds matched their paired graphs. Peak memory rose 1.3% on Excalidraw. [Measurements and limitations](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/VEINS.md#bounded-parser-window).

### What works now and what comes later

Use the source preview to explore a disposable repository, follow callers, inspect changes and try local MCP queries. Run `make preview` to build both binaries and check indexing, traversal and an edit in temporary projects. This does not install Bloodgraph, register a client or migrate an index.

**Try it safely:** Use a fresh index in a disposable copy. Keep both binaries together. To roll back, return to your original checkout, binaries and index. Do not open the preview index with an older worker. [Compatibility and rollback](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/SUPPORT.md#verify-migration-on-the-rebuilt-pair).

**Before v1.0:** improve slow SDK ID lookups and indexing memory, resolve known graph differences, finish CLI and editor compatibility, and verify recovery, migration and clean installs on all supported platforms. Until then, keep CodeGraph available. [Open issues and local findings](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/BLOCKERS.md) · [Support matrix](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/SUPPORT.md) · [Daily-use limits](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/DAILY.md).

### Recent changes

**C++ constructors:** For local calls such as `Scale(4)` and `Scale(4.5)`, the index can now point to the matching constructor body rather than the class. Format 147 recovered [19/19 review sites and 11/11 separate Clang controls](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/DEPTH.md#cpp-constructor-bodies), up from zero. These checks cover simple same-file cases, not general C++ overload resolution.

**Mixed languages:** The [JVM control](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/DEPTH.md#jvm-interop-control) now finds 4/4 relationships, including a Scala call through a Kotlin singleton and a Java annotation on a Kotlin class. This covers simple declarations in one package and directory, not arbitrary build configurations. The earlier [JS/TS check](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/DEPTH.md#mixed-language-site-review) found 4/4 imports without linking four unbound names.

**Version status:** The CLI, worker and optional Node SDK share the preview version. The index format tracks compatibility, not release maturity. This is a source build, not a stable release or an installer. [Preview milestone](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/GOAL.md#next-milestone-a-fast-cloneable-preview).

**Java update:** Calls such as `Unit.ONE.size()` now resolve when the static field has the same declared type as its owner in the same file. [Java bytecode confirmed 3/3 calls](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/DEPTH.md#java-static-field-receivers), up from 0/3. Both CodeGraph builds found all three but also counted an abstract declaration as a call. Bloodgraph retained [all 27 earlier Java calls](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/DEPTH.md#java-local-and-nested-types). These are small fixtures, not a general Java score.

**SDK speed (portable, format 146 revision 3):** Alternating two 24-result searches took **17 µs** at the median, versus **137–138 µs** for CodeGraph. Looking up one cached ID was much slower: **20 µs** versus **0.125 µs**. These [warm SDK tests](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/SDK.md#direct-comparison-with-both-pins) used one reader and 55 TypeScript functions on macOS ARM64. They exclude startup. The [shared page budget](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/SDK.md#format-146-shared-page-budget) improved smaller alternating searches without raising the 64-row limit.

**Optional macOS SDK check:** On Apple Silicon, the [experimental workspace helper](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/sdk/node/README.md#optional-macos-workspace-check) reduced median ID latency from 17.5 to 10.7 µs in one order and 20.5 to 12.1 µs in reverse. [Direct ID reads still trail CodeGraph](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/SDK.md#format-146-macos-identity). This local build is off by default. It does not change the CLI or MCP server.

**SDK traversal (format 146 revision 5):** On a [dense three-hop graph](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/SDK.md#format-146-dense-neighbors), callers and callees took **0.38–0.41 ms** at the median, down from **1.24–1.32 ms** in revision 4. Both returned the same 49 neighbors in the same order. Short chains and direct callers still took longer than CodeGraph.

**Task context (format 146 revision 6):** The Blood CLI now builds only the requested output format. [JSON formatting used less CPU in three isolated examples](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/CONTEXT.md). All 320 measured CLI responses matched the prior bytes, but end-to-end times were mixed.

**Freshness (format 146 revision 6):** The [macOS ARM64 replay](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/EDITS.md#format-146-recovery-and-load-replay) passed 270/270 standard edits and two 30/30 maximum-load runs. The slowest edit took 1.91 seconds. Eight connected readers recovered after each of three interrupted writers in a separate test. This is not a daily-use guarantee.

**Indexing:** In a [four-round Linux review](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/VEINS.md), Veins indexed the three projects 3.43× faster than Bloodgraph 146 r2. Total CPU time was similar. Bloodgraph used less peak memory but more disk space. The selected call counts were close on these inputs, not across all languages.

## Support matrix

![Quickcheck: 39 of 40 projects passed. Swift returned one of three calls. macOS ARM64 has local tests. No distribution is qualified.](docs/assets/support.svg)

[Quickcheck](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/QUICKCHECK.md) found all expected symbols in **40/40** projects and **118/120** exact calls in each layout. Swift missed two calls. Each cell covers three small examples, not an entire language. See the [per-language rows](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/breadth-v137.csv) and [platform requirements](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/SUPPORT.md). No platform has passed release qualification.

## Benchmarks

The [launch post](https://lnkd.in/p/e9Q3pbCq) reported these early Linux results on **1,233 JavaScript and TypeScript files**. Each column has its own scale, starting at zero. Lower is better.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="https://github.com/RobLe3/bloodgraph/raw/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/assets/launch-still.svg">
  <img src="https://github.com/RobLe3/bloodgraph/raw/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/assets/launch.svg" alt="Historical Linux comparison of indexing time, memory and median MCP search latency. Exact measurements follow." width="100%">
</picture>

**Explore the chart:** expand a comparison below, or [download the benchmark kit](https://raw.githubusercontent.com/RobLe3/bloodgraph/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/Bloodgraph-Benchmark.zip), [verify the checksum](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/portable/README.md#verify-the-download-and-choose-a-candidate), extract it and open `launch.html`. The offline chart lets you switch metrics, change the reference and replay the bars. To skip motion, use the [static chart](docs/assets/launch-still.svg).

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

These are historical figures, not a result for the current build. Indexing fewer relationships can make a tool look faster. The [independent review](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/REVIEW-2027-01-01.md) found differences in call counts. Compare graph coverage before comparing speed. An MCP search also measures a different operation from an SDK lookup.

**External reviewers:** download the [benchmark ZIP](https://raw.githubusercontent.com/RobLe3/bloodgraph/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/Bloodgraph-Benchmark.zip) and [SHA-256 file](https://raw.githubusercontent.com/RobLe3/bloodgraph/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/Bloodgraph-Benchmark.zip.sha256) from the same commit. The [run guide](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/portable/README.md) starts with an offline correctness check and explains how to measure both pinned CodeGraph builds. Use its `constructors` command with Clang for the independent C++ check. The ZIP contains the test tools, not the product binaries.

The [macOS SDK checks](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/SDK.md#format-85-macos-path-checks) improved local lookup medians, but both CodeGraph pins still win warm ID reads. The [SDK path comparison](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/SDK.md#format-70-sdk-paths) found faster wide traversals but slower short paths than both CodeGraph pins. It does not measure CLI or MCP traversal.

The [optional SDK](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/sdk/node/README.md) batches broad search results and supports `getNodesByIds` in one verified snapshot. [Reusing endpoint rows after repeat requests](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/SDK.md#format-71-disjoint-endpoints) sped up repeated batches, but warm ID lookups remain slower than CodeGraph. [Warm page tests](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/SDK.md#format-64-page-hydration) compare two Bloodgraph readers, not CodeGraph.

The [short language benchmark](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/benchmarks/LANGUAGE-KIT.md) checks why an unrelated file can change TypeScript refresh behavior and compares search by interface. It does not establish a general speed advantage.

[Open blockers](https://github.com/RobLe3/bloodgraph/blob/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e/docs/BLOCKERS.md) include graph completeness and release qualification.

## Working with the older source on main

<details>
<summary>Build instructions, query examples and compatibility notes for the format 57 source in this branch</summary>

Local code navigation for **TypeScript, TSX, JavaScript, JSX, Rust, Blood and experimental Ruby**. Blood runs the CLI, MCP server, result ranking, context formatting and shortest-path search. A Rust worker handles parsing, SQLite and initial call resolution. It uses [CodeGraph's native kernel](https://github.com/colbymchenry/codegraph/tree/84428f9836c126e8fff812c0e4bb592d0bc3f13f/codegraph-kernel) with [two newer CFML readers](benchmarks/FRAMEWORKS.md#nested-cfml-sql-expressions-v55), a [Ruby quoted-append repair](benchmarks/DEPTH.md#ruby-quoted-appends) and [Blood's Tree-sitter grammar](https://github.com/anomalyco/blood/tree/v0.0.28/editors/tree-sitter).

**Experimental. Keep CodeGraph installed.** M1–M4 passed on earlier builds. The [replacement checks](docs/PARITY.md) and [platform qualification](docs/SUPPORT.md) are incomplete. Use a disposable workspace for testing. [Current progress](PROGRESS.md) lists the tested revisions and remaining release gates.

See the [language audit](benchmarks/DEPTH.md), [TypeScript call checks](benchmarks/RECEIVERS.md) and [edit workloads](benchmarks/EDITS.md) for what has actually been measured. Recognizing a file does not establish that its calls resolve correctly. The [TypeScript scope checks](benchmarks/RECEIVERS.md#scope-and-field-evidence-v50) cover captured constants, field chains and simple awaited factories. [Guarded reassignment](benchmarks/RECEIVERS.md#guarded-reassignment-v51) covers one checked fallback to the same nominal type. The [destructuring check](benchmarks/RECEIVERS.md#destructured-results-v52) follows simple constant bindings through a named interface. [Inline parameter types](benchmarks/RECEIVERS.md#inline-parameters-and-imported-constants-v53) and exported instances use different evidence. The [nested binding checks](benchmarks/RECEIVERS.md#nested-bindings-and-inherited-instances-v54) cover inherited instance methods and literal indexed field types. A field definition is not proof of runtime dispatch. A [cold comparison](benchmarks/COLD.md#two-repository-cold-replay-at-1938c37) covers two repositories, with different call counts and a small slowdown against our previous build. The [dense update check](benchmarks/EDITS.md#dense-publication-and-controlled-load) measures eight live readers during compilation and indexing. It does not qualify every workload or replace a daily-use pilot.

## Build and test

Tested on macOS ARM64 with [Blood 0.0.28](https://github.com/anomalyco/blood/tree/v0.0.28), Rust/Cargo 1.101, Clang, Python 3.12 and Node 20 with npm. Install Git, tar and Make. From this checkout:

```sh
make test
bg="$PWD/dist/bloodgraph"
(
  demo=$(mktemp -d) && cd "$demo" || exit 1
  printf '%s\n' 'function render() {}' 'export function preview() { render() }' > demo.ts
  "$bg" index
  "$bg" callers render
  "$bg" path preview render
)
```

The example creates a temporary project and leaves your working index alone. Expect one indexed file, one call, no incomplete files and a path from `preview` on line 2 to `render` on line 1.

The first build fetches pinned inputs into `.build/`, using `../codegraph` or `CODEGRAPH_SRC` if available. The Blood grammar generator uses npx at build time. Keep both `dist/` binaries together. Neither needs Node at runtime. See NOTICE for the kernel license. No binaries are distributed. A successful test run exits zero and leaves `dist/bloodgraph` and `dist/bloodgraph-worker`. These are development builds. The [local reproducibility check](scripts/repro.py) builds two clean exports of a committed revision, not the working tree. To test a rebuilt pair against earlier and same-format binaries, follow the [migration and graph replay](docs/SUPPORT.md#verify-migration-on-the-rebuilt-pair).

## Query a workspace

Use `bloodgraph -h` to list commands and `bloodgraph help sync` or `bloodgraph sync --help` for one command. Help works without an index.

Run the executable from the project root. To reuse the example above, change into the temporary directory containing `demo.ts` and set `bg` to the actual absolute executable path. Add `.bloodgraph/` to your local excludes before indexing. Use trusted workspaces; the index contains symbol names, signatures, paths and source hashes. Bloodgraph does not install hooks or change client registrations.

```sh
bg=/absolute/path/to/dist/bloodgraph
"$bg" index                      # rebuild the local SQLite graph
"$bg" status                     # inspect counts and incomplete files
"$bg" files                      # first 1,000 paths with diagnostics
"$bg" query render --json        # names and locations
"$bg" node render                # exact name, qualified name or ID
"$bg" callers render             # also callees, impact (three hops)
"$bg" sync                       # after edits, moves or deletions
```

Run `sync` explicitly. Use `sync --quiet` or `sync -q` for silent operation and check the exit status. Graph queries reflect the last committed index. `node` and `explore` verify content hashes before returning source. The scanner skips hidden and ignored files, nested Git roots, build directories and symlinks. Index linked worktrees separately. Files over 4 MiB are reported as incomplete. Positions use one-based lines and zero-based UTF-16 columns. Source results use exclusive end positions.

This checkout writes a Bloodgraph index (format 57). To try it without migrating, index a separate copy of the source. Otherwise, keep the old binary pair and a consistent SQLite backup of the companion index before running `sync`. An upgrade rebuilds facts in a transaction. Older binaries cannot read the upgraded index. Roll back by restoring the matching pair and backup, not by opening a CodeGraph database. See the [migration rehearsal](docs/SUPPORT.md#local-relocation-rehearsal).

### If the index is incomplete

Check `bloodgraph status` and `bloodgraph files` in the indexed root. Correct the source if possible, run `bloodgraph sync`, then check the incomplete count again. Automatic fresh reads refuse incomplete results. A warning can coexist with partially recovered declarations. The [syntax recovery tests](benchmarks/DEPTH.md#syntax-recovery-at-96ce6f2) describe which edits cleared warnings and what they restored.

For a simple Delphi `.dpk` containing `package Bundle; contains ExampleUnit; end.`, use `bloodgraph node Bundle` to see the module and its source. General search omits modules. This [experimental reader](docs/adr/060.md) does not follow package dependencies or support directives, comments or explicit unit paths.

### Try the pinned public sample

With the M1 inputs prepared, run `python3 -B benchmarks/try_codegraph.py callers isSourceFile` from this checkout. The [isolated CLI trial](docs/DAILY.md) uses a temporary copy and home. It does not follow edits. Keep CodeGraph primary: the [eight-reader stress test](benchmarks/EDITS.md#controlled-load-on-v57) missed five deadlines despite [270/270 timely standard edits](benchmarks/EDITS.md#standard-replay-on-v57). See the [production blockers](https://github.com/RobLe3/bloodgraph/issues/26#issuecomment-8248048725).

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

## Follow the milestone

Run `python3 scripts/progress.py` for a live GitHub issue summary. Add `--watch` to print inline terminal bars every 15 minutes until Ctrl+C. The [paired edit report](benchmarks/EDITS.md#linked-edit-order-check-on-v57) compares two Bloodgraph builds, not CodeGraph. The monitor lists outstanding P0 and P1 sub-issues of [#26](https://github.com/RobLe3/bloodgraph/issues/26). Only issues closed as completed count. The six milestone checkboxes and the original M1 backlog remain separate. Site preservation counts groups with no lost exact identifiers or new competing targets, independently of total scores. Development scores, method targets, graph comparisons and edit workloads come from recorded evidence. The monitor separates the nine-cell edit matrix, earlier development stress matrix and [individual controlled load trials](benchmarks/EDITS.md#controlled-load-on-81b3830). A passing trial does not cancel a missed deadline on another build. Graph bars count languages with identical declaration and relationship sets on the fixtures, not full language support. Refreshing the monitor does not rerun benchmarks. These figures do not measure engineering hours or CodeGraph parity. See the [M1 replay](benchmarks/REPLAY.md). The command does not start development work or install a background service.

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

The [Node reader](sdk/node/README.md) opens a Bloodgraph index for exact lookup, ranked search, verified source and graph traversal. It does not replace the full CodeGraph SDK. See the [proposed support matrix](docs/SUPPORT.md) before considering migration.

</details>
