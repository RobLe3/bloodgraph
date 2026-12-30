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
