# Framework and embedded-source checks

## Next.js file routes, index v24

Run `make test` and `python3 tests/next_routes.py --node "$NODE24"` after preparing the [pinned peers](LOOKUPS.md). The [upstream resolver](https://github.com/colbymchenry/codegraph/blob/84428f98/src/resolution/frameworks/nextjs.ts) distinguishes pages from API handlers. The [navigation pass](https://github.com/colbymchenry/codegraph/blob/84428f98/src/resolution/next-router-synthesizer.ts) connects JSX links to destinations.

A temporary project has a config, a root page, a grouped dynamic product page, a Pages Router index, two App Router HTTP methods and one Pages Router API endpoint. Neither a layout nor a parallel slot is a page. An anchor on the root page points at a concrete product. The key is authored independently. Compare the entire route list, path, start line, outgoing edge type and target name, plus all navigation pairs.

| Engine | Routes and target edges | Navigation pairs |
|---|---:|---:|
| CodeGraph 1.6.7 | 6/6 | 1/1 |
| CodeGraph 84428f98 | 6/6 | 1/1 |
| Bloodgraph v23 | 0/6 | 0/1 |
| Bloodgraph v24 | 6/6 | 1/1 |

Additional Bloodgraph-only checks cover CLI and MCP queries, ambiguous ownership, project boundaries, catch-all segments, group stripping and false links in a string, a nested helper and a same-line neighbor. Removing a destination and editing API exports produced the same stored graph as a rebuild. Removing the config removed its routes. Manifest-only edits changed activation under a connected fresh reader.

The native adapter derives routes in the index transaction. It scopes them to the nearest detected project and never evaluates configs. Only recognized named default declarations and exported HTTP functions are bound. A route points to declaration source, not a fictional URL span. The navigation pass handles literal internal anchor and Link hrefs on supported page functions. It skips competing dynamic destinations. Complex exports, custom link identities, optional catch-all base paths, programmatic navigation, middleware and complete framework parity remain unverified. Route synthesis currently rebuilds on edits in activated workspaces. This is not a speed result.

## Embedded source, index v25

Run `python3 benchmarks/embedded.py --node "$NODE24"` after preparing the pinned peers. [Before](embedded-v24.csv) · [After](embedded-v25.csv) · [Authored cases](embedded.py)

Nine host forms × two placements × LF and CRLF. Each case contains two named declarations, a non-BMP character before each declaration and one direct call. Require both names exactly once, both complete UTF-16 ranges, the directed call and no extra calls involving these symbols. This compares stored facts, not speed. Separate native CLI tests also read the 72 bodies byte for byte and check a multiline edit, deletion of the old declaration and a commented-out Razor block.

| Host | v24 | v25 | CodeGraph, each |
|---|---:|---:|---:|
| Vue script | 2/4 | 4/4 | 2/4 |
| Vue setup | 2/4 | 4/4 | 2/4 |
| Svelte | 2/4 | 4/4 | 2/4 |
| Astro frontmatter | 4/4 | 4/4 | 4/4 |
| Astro client script | 2/4 | 4/4 | 2/4 |
| CFML script block | 0/4 | 4/4 | 0/4 |
| CFML component | 0/4 | 4/4 | 4/4 |
| Razor code | 0/4 | 4/4 | 0/4 |
| CSHTML functions | 0/4 | 4/4 | 0/4 |

Only the first line of a part needs its opening column added. The worker now applies that offset while the parser knows the host position. It keeps C# method owners instead of attributing all references to the containing template. The resolver links unique same-owner calls in these templates and CFML components. Razor method declarations extend the pinned contract; upstream's [documented Razor support](https://github.com/colbymchenry/codegraph/blob/84428f98/README.md#supported-languages) focuses on markup links.

The strict 202-file tuple comparison now exits nonzero for six extension groups against development and eight against release. Against development, the two moved start columns point at the actual Astro variable and CFML function. The eleven additional declarations are six Razor methods and five object members in ArkTS and TSX. Inspection confirmed each in source. Release also differs in CFC and CFS. Sixteen files still have diagnostics. Do not mask these differences or describe this sample as broad framework qualification.

## CFML component scope, index v26

[Cases](cfml_scope.py) · [Before](cfml-v25.csv) · [After](cfml-v26.csv) · [Change review](../docs/PARITY.md#prefixed-cfml-tags)

Nine component forms × LF and CRLF. Each contains two methods and undeclared callees. Require both exact method ranges and the complete list of call names, owners and lines. This checks stored references, not call columns or successful dispatch. Run `python3 benchmarks/cfml_scope.py --node "$NODE24"`.

| Build | Exact | Failures |
|---|---:|---|
| CodeGraph 1.6.7 | 14/18 | paired and damaged |
| CodeGraph 84428f98 | 12/18 | nested, paired and quoted |
| Bloodgraph v25 | 12/18 | nested, paired and quoted |
| Bloodgraph v26 | 18/18 | none on this sample |

Only two Rust CFML readers come from the newer commit. The build verifies their hashes before applying Bloodgraph's host-column changes. It does not copy the newer TypeScript implementation or change either reference. The 36 earlier embedded probes reproduced exactly.

## Flow regression caught on the full fixture set

The parallel extraction refactor lost the Flow pragma check in the shared parse path. The earlier smoke snapshots had no matching inputs. The upstream JavaScript comparison fell to 102 shared tuples, 16 reference-only and one candidate-only. A new independent test reproduced the missing type aliases for both JS and JSX and after sync. Index v28 restores TSX parsing for Flow with the original suffix and stored language. Run `python3 tests/test_bulk.py`.

Both pins now share all 118 tuples across six JS files. The full command still reports six differing groups against development and eight against release, with 16 diagnosed files out of 202. In ArkTS the new namespace reader additionally identifies the declared Shapes namespace and qualifies its area function. Do not equate exact matching on the JS files with a clean all-language run.

## Next.js component transitions, index v29

Run `python3 tests/next_routes.py --node "$NODE24"`. The added project has four pages and five intended source/destination pairs in a page, functions and an arrow component. A sixth expression pushes a path onto an ordinary array. Compare all stored navigation pairs to the authored list, not to another engine's output.

| Build | Correct pairs | Missing | Extra |
|---|---:|---|---|
| CodeGraph 1.6.7 | 4/5 | object pathname | array push |
| CodeGraph 84428f98 | 4/5 | object pathname | array push |
| Bloodgraph v28 | 0/5 | all five | none |
| Bloodgraph v29 | 5/5 | none | none |

The positive cases are a redirect, router push, template Link, literal anchor expression and Link with a pathname object. Bloodgraph assigns each to a declaration by line and UTF-16 column. In this example both peers report the root route at line 1 (import); Bloodgraph reports line 2 (function). The original six routes and one navigation pair still match.

The worker caches unbound destinations in changed files of active Next projects. It resolves them against the whole route table after edits. Separate controls cover a non-BMP character before a function, aliasing, block and parameter shadows, spreads, template holes, ambiguous destinations, file removal and reactivation. After editing a menu, sync matched a clean rebuild.

These are static links, not observed navigation. Link tags use spelling, not identity. Programmatic targets require supported imports and direct literals or whole-segment holes. Arbitrary computed paths, all lexical scopes, anonymous callbacks, proxies, optional catch-all base paths and middleware are not qualified. This small project is not a performance result.

## Nested CFML SQL expressions v55

[Cases](cfml_queries.py) · [Before](queries-v54.csv) · [After](queries-v55.csv) · [Decision](../docs/adr/071.md)

Five operand forms × two SQL quote styles × LF/CRLF = 20 disposable CFC files. Require exact method ranges and the complete multiset of call names, owners and lines, including a following method. The baseline uses a simple numeric argument. The remaining forms cover punctuation inside a quoted argument, a comment hash, an escaped literal and two sibling operands. No database or fixture code runs.

| Build | Exact / 20 |
|---|---:|
| Bloodgraph v54 | 4 |
| Bloodgraph v55 | 20 |
| CodeGraph 1.6.7 | 0 |
| CodeGraph pinned development | 4 |

The earlier worker dropped real calls or read the query as code. A separate [native test](../native/src/extract.rs) checks ordered references and original UTF-16 columns with Unicode before the nested expressions. A [sync test](../tests/test_contracts.py) changes an operand, damages a query, then repairs it. After each edit the next method retains its call and all seven tables match a fresh index. The test does not require the damaged expression itself to resolve. These controls do not establish dispatch, the behavior of upstream HEAD or full malformed-query recovery.

```sh
python3 benchmarks/cfml_queries.py --node "$NODE24"
(cd benchmarks && python3 -m unittest test_cfml_scope)
(cd native && CFLAGS=-fsigned-char cargo test --release --locked cfml_nested)
python3 tests/test_contracts.py Contract.test_cfml_query_repair_replaces_old_operands_and_preserves_next_method
```

## CFScript query boundaries

[Audit](cfml_space.py) · [File-level observations](cfml-space-v127.jsonl) ·
[Decision](../docs/adr/158.md) · [Upstream change](https://github.com/colbymchenry/codegraph/commit/524e696864607f4dd7d467eae33ab7050bb9bbac)

An exact file requires matching method ranges and the full multiset of
call references by owner, spelling and line. The first 30 files combine
six separators with bare, nested, member, static and dynamic calls. Seven
identifier-prefix controls protect legitimate names. The remaining 20
files reuse the earlier nested-query cases. No query or project code runs.

| macOS ARM64 build | Separators /30 | Prefixes /7 | Prior cases /20 | Exact /57 | Missing / extra references |
|---|---:|---:|---:|---:|---:|
| Bloodgraph 126 | 20 | 7 | 20 | 47 | 0 / 10 |
| Bloodgraph 127 | 30 | 7 | 20 | 57 | 0 / 0 |
| CodeGraph release pin | 18 | 7 | 0 | 25 | 78 / 18 |
| CodeGraph development pin | 19 | 7 | 4 | 30 | 40 / 23 |

Format 127 removed one false reference in each of ten files. It
preserved all previous correct rows. A separate native test checks
UTF-16 columns with a non-BMP character before the query. Four upgrades
(two file orders × LF/CRLF) each retained the expected 191 call
references across the 37 new cases and matched clean rebuilds.
These upgrades changed no resolved edge. The newer upstream change
motivated the controls but was not run as a third reference.

Use isolated binary pairs, both pinned builds and a new output directory:

```sh
python3 -B benchmarks/cfml_space.py --builds "$BUILDS" --node "$NODE24" \
  --baseline-dir "$V126" --bin-dir "$V127" --evidence "$OUT/raw" > "$OUT/result.jsonl"
python3 -B tests/test_contracts.py -k test_cfml_
(cd benchmarks && python3 -B -m unittest test_cfml_space)
```

Check the output for missing or extra references as well as range
mismatches. The unit test verifies the checked-in evidence, not an
arbitrary new report. Local raw rows: `.build/cf127/pairs/ir/`.
