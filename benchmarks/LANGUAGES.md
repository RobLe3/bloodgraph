# Upstream parser coverage

The CodeGraph README lists 35 language rows. To test actual discovery and extraction, the runner takes documented extensions from that README at the development pin and exports the corresponding upstream kernel fixtures. It does not scan a developer's working files. Use the [reference setup](LOOKUPS.md), then:

```sh
python3 benchmarks/fixtures.py --all
python3 benchmarks/fixtures.py --all --node "$NODE24"
```

The first command compares the 1.6.7 release. The second uses development 84428f98. Both runs use the same 202 files, including malformed inputs. The comparison unit is a distinct tuple of ID, kind, name, qualified name, path, start line, end line and start column. Missing files and mismatches make the command exit nonzero. The default without `--all` keeps the original six-extension regression set.

| Reference | Shared tuples | Bloodgraph only | Reference only | Matching extension groups |
|---|---:|---:|---:|---:|
| Release | 4,775 | 7 | 8 | 50/52 |
| Development | 4,782 | 0 | 0 | 52/52 |

**The release comparison fails** on CFML: six candidate-only and seven release-only tuples in .cfc, one each in .cfs. Later upstream CFML fixes are outside both pins. Eight README extensions lacked an exact-case fixture: .app, .cc, .cuh, .dpk, .lpr, .mjs, .r and .tofu. Neither the extension list nor the tuple count measures framework support.

The first broad run before adding routes missed 46 groups. Routing headers by content corrected the C++ and Objective-C differences. Dart can emit multiple declarations with one ID. Bloodgraph keeps the last within a file and rejects conflicts with another file. Tests check search-index integrity after replacement.

**17 files had diagnostics.** A recovered declaration is not a clean parse. Full-content freshness mode refuses incomplete workspaces. Independent marker tests cover source extraction for nine routes including Vue, Svelte and Astro, then compare incremental changes with a rebuild. No inference about call accuracy, embedded coordinates, package semantics, all language variants or competitive speed follows from these fixtures. Both binaries share extraction code, so compiler and independent project evidence are still required.

## TS and JS scanner follow-up (v14)

The [upstream recovery design](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/docs/design/kernel-error-trees.md) requires matching character tables and UTF-16 recovery for non-ASCII error trees. The native scanners previously used host character classes. On this Mac, 12/203 UTF-16 trees differed from the pinned WebAssembly grammars.

The build now verifies the original crate checksums, extracts private copies and compiles the three scanners with the kernel's WebAssembly-derived character tables. It enables the kernel's UTF-16 recovery policy for TS, TSX, JS and JSX only. Neither upstream nor the Cargo cache is edited. This does not correct syntax errors in the sources.

Reproduce after the [M1 setup](LOOKUPS.md) and `make test`:

```sh
(cd native && CFLAGS=-fsigned-char cargo build --locked --release --example tree_audit)
"$NODE24" benchmarks/scanners.cjs
```

All **203/203** trees matched, including 161 trees with syntax errors: five patterns × ten characters × four language routes, plus three previously deferred CodeGraph files. The audit compares 71,650 nodes in preorder by kind, field, UTF-16 offsets, flags and child count. It measures the recovery parse, not the clean UTF-8 path or binding semantics. The runtime test checks declaration spans on malformed input with CRLF and non-ASCII text.

Rebuilding the 362-file CodeGraph snapshot reduced incomplete files from three to zero without changing any of 19,212 symbol, 47,298 edge, 93,316 reference or 2,737 binding rows compared with v13. All 4,782 development fixture tuples still match. **16/202 fixture files still have diagnostics.** The broader release differences remain open.

## Seven-language development controls (index v17)

Run `make test`, then use the [two pinned references](LOOKUPS.md):

```sh
python3 tests/rust_compiler.py --node "$NODE24"
python3 benchmarks/language_cells.py --node "$NODE24"
```

[Cells by engine, extension and directory](language-cells.csv). One authored file per language per directory contains three expected declarations, a directed call and an unused declaration. Source checks use TypeScript with JS checking and preserved JSX, Rust metadata compilation, Ruby syntax checking and a separate Blood package. These checks do not prove the graph. The authored key checks name and line, the expected edge and extra neighbors.

Bloodgraph passed 7/7 application and 7/7 vendor controls. Both CodeGraph builds passed all six applicable application controls and indexed none of the six applicable vendor files. Blood is not applicable to either reference. These are tiny synthetic files in a directory called `vendor`, not representative dependencies. No timing, general language qualification or ranking follows.

### Independent compiler checks

Rust 1.101.0: offline Cargo metadata identified one dependency-free library. The fixture's unoptimized textual MIR contained 12 concrete call occurrences across 11 caller/target/file tuples outside tests. The previous worker missed one after a parameter was shadowed. All three builds now match those 12 calls. CodeGraph also reports the generic trait operation and two possible implementations as calls. Bloodgraph distinguishes one obligation (`needs`) and two implementation relationships. Do not equate any of these with a concrete runtime choice. The MIR reader is fixture-specific and rejects unfamiliar formats.

Blood 0.0.28: the compiler's signature map supplies top-level declarations other than tests. `blood show --json --callers --kind calls` independently checks top-level function callers, including test names and locations. Previously test calls were attributed to the file. The broader compiler relation view also checks incoming references to a service, its layer and a failure type. That comparison verifies endpoints, not edge semantics. The CLI controls check the specific relationship kinds. This does not resolve arbitrary imports, generic specializations or runtime layer selection.

## Seven-language MCP controls on 815c281

Run `python3 benchmarks/language_queries.py --node "$NODE24"`. The [152 task rows](language-queries.csv) separate both reference builds, language, application and vendor directories. Each generated file defines 12 functions, including an isolated decoy, and 16 directed edges. The key is authored independently of the engines. Each 43-question group checks 12 first locations, 12 located declarations, 10 nonempty caller sets and nine nonempty callee sets. The checks use the compatibility profile with equal limits and count extra in-scope endpoints. Graph sets do not test exhaustiveness outside this namespace.

| Language | Bloodgraph src | Bloodgraph vendor | CodeGraph src, each | CodeGraph vendor, each |
|---|---:|---:|---:|---:|
| TypeScript | 43/43 | 43/43 | 43/43 | 0/43 |
| TSX | 43/43 | 43/43 | 43/43 | 0/43 |
| JavaScript | 43/43 | 43/43 | 43/43 | 0/43 |
| JSX | 43/43 | 43/43 | 43/43 | 0/43 |
| Rust | 43/43 | 43/43 | 43/43 | 0/43 |
| Blood | 43/43 | 43/43 | N/A | N/A |
| Ruby | 43/43 | 43/43 | 43/43 | 0/43 |

No tool errors. The vendor difference reflects default file selection, not better resolution at equal coverage. The same small graph shapes repeat across languages. Syntax and compiler checks run before scoring, but do not validate the edge key. These results do not establish accuracy on real libraries, complex dispatch or performance.

## Real library development probes

[Manifest and runner](library_probes.py) · [Initial reviewed results](libraries-815c281.csv)

Run `python3 benchmarks/library_probes.py --fetch --node "$NODE24"` with an empty cache. Omit `--fetch` for later runs. Fetch reads six pinned Git repositories without checking out or running their code. Each trial copies 21 ordinary source blobs to a fresh root. The same bytes appear under `src/`, `vendor/` and `deps/` in separate runs. The neutral dependency path controls for the default vendor exclusion. These are isolated library excerpts, not installed or buildable applications.

The key has ten reviewed names per language from Radix Primitives, Preact, React Tabs, regex, Rake and Blood's standard library. Score the first location and the first line of the declaration at that location, not the entire body. An attached Blood attribute must appear with the keyword line. The runner checks these against `blood show`.

**Key audit:** the exploratory list mistakenly counted a Rust function inside a block comment. All engines correctly omitted it. Replace it with the live helper at line 276. Eight Blood attributes precede their function keywords. An independent compiled caller fixture placed the function on the attribute line, and the compiler's source included both lines. The reviewed key uses those bounds. These corrections are development work, not a held-out result or engine improvements.

At 815c281 all seven routes located 10/10 declarations in each path. The source probe found **4/10 JSX**: six arrow functions lacked their bindings. All other source groups scored 10/10. Each reference scored 9/10 Rust locations and 10/10 on every other applicable task outside vendor. Each scored zero on the vendor path. The runner does not ask CodeGraph about Blood.

## M4 checks on index v22

[All routes, tasks and path controls](libraries-v22.csv). The only differences on the original layouts were the six corrected JSX source answers in each layout. The worker now includes a same-line simple variable binding in source and preserves the original column for navigation. It does not reconstruct destructuring, typed bindings or multi-line assignments. For attributed Blood declarations, the index now stores the actual visibility and signature while keeping the attribute location.

The [upstream README](https://github.com/colbymchenry/codegraph/blob/84428f98/README.md) describes a `!vendor/` opt-in. The [directory policy](https://github.com/colbymchenry/codegraph/blob/84428f98/src/directory.ts) lists vendor as a default exclusion. A fourth run put precisely that negation in a temporary root .gitignore. Both CodeGraph builds then matched their non-vendor results. **The zero default score does not mean CodeGraph cannot index dependencies.**

Each pair below is first location / located declaration prefix, out of ten **each**. The first three CodeGraph conditions scored identically, not pooled. Bloodgraph scored identically across all four.

| Language | Bloodgraph, each layout | CodeGraph, src, deps or opt-in vendor, each build | CodeGraph, default vendor, each build |
|---|---:|---:|---:|
| TS | 10 / 10 | 10 / 10 | 0 / 0 |
| TSX | 10 / 10 | 10 / 10 | 0 / 0 |
| JS | 10 / 10 | 10 / 10 | 0 / 0 |
| JSX | 10 / 10 | 10 / 10 | 0 / 0 |
| Rust | 10 / 10 | 9 / 10 | 0 / 0 |
| Blood | 10 / 10 | N/A | N/A |
| Ruby | 10 / 10 | 10 / 10 | 0 / 0 |

The [controlled MCP matrix](language-queries.csv) reproduced byte for byte. `make test` exercises Rust modules, aliases, methods and trait obligations and Blood namespaces, generics, services, effects, scoped providers and layers. The compiler tests compare static declarations and callers, not dynamic dispatch. The live Rust MIR comparison and cooperative session checks also passed. No evidence here qualifies other frameworks, embedded coordinates, unbounded graphs or M5 speed.

## Blood namespace lookup, index v30

The [consumer](../tests/fixtures/blood/src/consumer.blood) changes namespace mid-file, calls a sibling namespace, declares a service requirement and failure, and supplies a layer. Index v29 prefixed an already qualified reference with the caller's namespace. The compiler saw the call from `example.frontend.display` to `example.client.charge`; the graph did not.

The resolver now retains the original path and the declaring namespace separately. It first tries a namespace-relative declaration, then a dotted absolute name. If the preferred scope contains competing eligible declarations, it leaves the reference unresolved. Service requirements, provided layers and failure types are not ordinary calls.

Run `python3 tests/blood_compiler.py` with Blood 0.0.28. The v30 graph matched all 15 top-level declarations, 10 incoming direct calls across eight functions and eight contract references across three targets. A second compiler check added and removed a nearer declaration in another file. The same text changed targets and changed back on sync. Both edges matched in each of four states including the rebuild. The separate native fixture test executes the layer and checks the result.

This is not compiler-equivalent name resolution. The index does not load a Blood package dependency graph, infer all receiver types or follow arbitrary dynamic dispatch. Duplicate packages, bundles, generics and inferred effects need broader checks.
