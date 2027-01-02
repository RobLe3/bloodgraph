# What the TypeScript and JavaScript misses tell us

## Sources and scope

The compiler that selects development cases is TypeScript 5.9.3. The Microsoft TypeScript **input** is a different [pinned source tree](LOOKUPS.md). Do not change the selector to match either graph. TSX uses the same checker. JavaScript also needs lexical scope, module and JSDoc evidence. Running a JavaScript engine on the source would answer a different question and could execute project code.

Upstream sources reviewed as text, outside the installed toolchain:

- TypeScript 5.9.3 [member resolution](https://github.com/microsoft/TypeScript/blob/c63de15a992d37f0d6cec03ac7631872838602cb/src/compiler/checker.ts#L13998-L14043) and [inherited member selection](https://github.com/microsoft/TypeScript/blob/c63de15a992d37f0d6cec03ac7631872838602cb/src/compiler/checker.ts#L13659-L13678). The checker starts from declarations, applies type arguments when necessary and fills in inherited members. The [Go implementation](https://github.com/microsoft/typescript-go/blob/89d5d5b2849a0db0957065889ca58536fa6d2e4a/internal/checker/checker.go#L19220-L19281) uses the same broad sequence. Neither implies that looking up a method by name alone is sufficient.
- ECMAScript [arrow functions](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/spec.html#L24218-L24231) and [super references](https://github.com/tc39/ecma262/blob/db75a09a00ea648ad4e66657162e7b43f21922f8/spec.html#L19741-L19759). An arrow inherits its surrounding receiver. An ordinary nested function need not. Super lookup begins above the defining class, even when the child overrides the name.
- TypeScript [JSDoc reference](https://www.typescriptlang.org/docs/handbook/jsdoc-supported-types.html) and [JavaScript binding](https://github.com/microsoft/TypeScript/blob/c63de15a992d37f0d6cec03ac7631872838602cb/src/compiler/binder.ts#L3277-L3299). On the vendor sample, a parameter's class can be named only in a comment, sometimes through an imported typedef. A second parameter with the same spelling inside a callback must not hide a later call outside that callback.

## Measured effects

[Previous](members-v33.csv) · [Current](members-v34.csv) · [Remaining discrepancies](member-gaps-v34.csv) · [Binding decision](../docs/adr/048.md)

| Caller | Sites | v33 | Ancestry and arrows | With JavaScript evidence (v34) | Each CodeGraph pin | Minimum |
|---|---:|---:|---:|---:|---:|---:|
| Commander JS | 188 | 127 | 136 | 188 | 185 | 187 |
| CodeGraph TS | 5,040 | 4,697 | 4,774 | 4,774 | 4,963 | 5,002 |
| Microsoft TypeScript | 3,066 | 2,560 | 2,731 | 2,731 | 2,784 | 2,925 |
| Excalidraw TS | 3,116 | 3,014 | 3,033 | 3,033 | 3,093 | 3,105 |
| Excalidraw TSX | 1,121 | 1,060 | 1,060 | 1,060 | 1,061 | 1,091 |

These are exact lines, not unique methods. The first change recovered 276 lines. JavaScript evidence recovered 52 more, including one where a nested callback shadowed the outer parameter. No selected match was lost. All 33,359 named-function sites stayed exact. Another 122 new call records are outside the method sample. This is a development result on one vendor library, not general JavaScript qualification.

A fresh CodeGraph-project replay against both reference builds agreed with the retained indexes. Microsoft TypeScript and Excalidraw use rebuilt candidate indexes and retained peer indexes on the same frozen manifest. No peer timing is implied.

## Where to optimize next

1. **Declaration positions.** All 60 differing TSX line pairs have matching names and files. Examples put a variable's name and the start of its arrow initializer on different lines. Test navigation to the declaration while keeping the complete source span and correct call owner. Do not waive line differences in the scorer.
2. **Receiver types.** Simple dotted receivers account for 180 Microsoft TS, 152 CodeGraph TS and 58 Excalidraw TS misses. A further 90 across those files are marked as local bindings. Classify their parameter types, initializer expressions and enclosing scopes before expanding inference. A spelling match is not type evidence.
3. **Dispatch and contracts.** Keep interface signatures distinct from method bodies. Test overrides, same-name classes in other files, reassignment, ambiguous exports and repeated edits. The current reader does not instantiate arbitrary generics or evaluate runtime prototype mutations.

Run after [preparing the pinned peers](LOOKUPS.md):

```sh
python3 tests/test_inheritance.py
python3 tests/test_jsdoc.py
python3 benchmarks/call_scope.py --node "$NODE24" --control members
python3 benchmarks/member_gaps.py --node "$NODE24"
```

The diagnostic classifies each nonexact line once. Its labels describe visible evidence, not proof of the underlying cause. Recheck exactness, extras, recall and costs separately after each change.

## Cost of v34

[Ten alternating Microsoft TypeScript pairs](cost-v33-v34.csv) against 8dd47f3 using [the candidate comparison protocol](COLD.md#cost-of-namespace-resolution) measured median elapsed time of 2,430 ms versus 2,381 ms (+2.0%, ratio interval 0.980–1.038). CPU rose 1.2%, sampled RSS 0.4% and storage 0.08%. All four paired 95% intervals include equality. The candidate indexed 214 additional call rows. These measurements do not measure JavaScript parsing cost or show a speed improvement.

## Multiline bindings, v35

[Exact results](members-v35.csv) · [Receiver categories](receiver-types-v35.csv) · [Source tests](../tests/test_contracts.py)

For a directly bound multiline arrow or function expression, the name can occur well before the executable body. The compiler key starts at the variable name. Both peer graphs and v34 started at the initializer instead. Bloodgraph now starts at the matching variable declarator and ends at the end of the initializer. This preserves the annotation and excludes neighboring declarators. Same-line arrows retain the original navigation anchor.

| Project | v34 | v35 | Each CodeGraph pin | Minimum |
|---|---:|---:|---:|---:|
| Excalidraw TSX | 1,060/1,121 | **1,120/1,121** | 1,061/1,121 | 1,091 |
| Excalidraw TS | 3,033/3,116 | 3,034/3,116 | 3,093/3,116 | 3,105 |

A fresh Excalidraw replay against both pins confirmed both rows. All 61 line discrepancies became exact without a selected loss. This is better navigation, **not 61 new calls**. The graph retained all edge tuples when compared by endpoint paths, qualified names, end lines, edge kind and call line, including multiplicity. Seventeen position-derived IDs changed in Excalidraw. On the other two snapshots no symbol IDs or selected results changed.

After sync, re-query affected declarations. Do not rely on an old ID or assume a saved focus moved safely. If a location no longer agrees, stop the handoff and select the new declaration explicitly. This changes only the companion index.

### What the compiler sees in the remaining 684 misses

Run `python3 benchmarks/member_gaps.py --node "$NODE24" --by-declaration`. This [second pass](receiver_types.cjs) requires an exact match to the original key before grouping the failed lines by the compiler's receiver declaration. The largest categories are:

| Evidence | CodeGraph TS | Microsoft TS | Excalidraw TS + TSX | Next discriminating test |
|---|---:|---:|---:|---|
| Variable initialized by a call | 70 | 96 | 3 | Resolve a declared factory return through imports, reject competing overloads and unrelated methods with the same name. |
| Variable with explicit annotation | 25 | 44 | 3 | Check assignment order, local shadows and nullable branches. |
| Outer parameter with a named type | 24 | 30 | 14 | Follow the enclosing declaration unless a local or callback rebinds the name. |
| Property declaration | 45 | 19 | 2 | Resolve the type in the field owner's module, not the calling file. |
| Variable initialized with new | 42 | 6 | 8 | Check constructor identity in enclosing blocks and through aliases. |

These categories describe the receiver, not proven defects or guaranteed gains. For example, an untyped factory might require body and control-flow analysis. Keep unresolved targets explicit rather than promoting a global name match. Recheck all five cells individually. The TSX and vendor JS floors are met, but 228 CodeGraph TS, 194 Microsoft TS and 71 Excalidraw TS additional exact lines are still needed to meet the other floors.

## Factory results and nested blocks, v36

[Exact results](members-v36.csv) · [Remaining receivers](receiver-types-v36.csv) · [Cold cost](cost-v35-v36.csv) · [Regression tests](../tests/test_inheritance.py)

The [TypeScript checker](https://github.com/microsoft/TypeScript/blob/c63de15a992d37f0d6cec03ac7631872838602cb/src/compiler/checker.ts#L16397-L16454) can instantiate return types and infer them from bodies. Bloodgraph handles a narrower case: a local constant initialized by a resolved call with an explicit class return type. Resolve the name in the factory's module, not at the use site. A qualified namespace export can expose a static factory. A nested block can inherit a local binding, but a new declaration masks it.

A negative control caught a false link: an unresolved call and a resolved namesake shared a line. Another used a type parameter named like an imported class. Reject these cases. Record generic exclusions during extraction because display signatures omit the binder. This reduced the observed index growth from 1.79% in a discarded prototype to 0.25%. Overload selection, generic instantiation and inferred return types are not qualified.

| Project | v35 | v36 | Each CodeGraph pin | Remaining to floor |
|---|---:|---:|---:|---:|
| CodeGraph TS | 4,774 | 4,822/5,040 | 4,963 | 180 |
| Microsoft TS | 2,731 | 2,789/3,066 | 2,784 | 136 |
| Excalidraw TS | 3,034 | 3,034/3,116 | 3,093 | 71 |
| Excalidraw TSX | 1,120 | 1,120/1,121 | 1,061 | 0 |
| Commander JS | 188 | 188/188 | 185 | 0 |

No selected losses. The 106 gains include 67 fewer misses on call-initialized variables. All 33,359 named-function sites stayed exact. The two changed snapshots gained 239 distinct call facts, 133 outside the selected method control. Those require separate review. No general accuracy win follows.

**Regression:** in ten alternating Microsoft TS cold pairs against v35, median elapsed rose from 2,441 to 2,499 ms (ratio interval 1.015–1.039). CPU rose 2.3%, storage 0.25%. The sampled RSS interval includes equality. Profile the two additional reference scans and repeated same-line checks before expanding inference. This compares Bloodgraph builds, not CodeGraph timing.

## Cold export lookup (v39)

The [v36 regression](cost-v35-v36.csv) prompted a stage profile on Microsoft TypeScript. In one instrumented run, binding took 302 ms, including 209 ms walking imports and writing bindings. The graph search cloned paths and identifiers on every star re-export. Index exports by module and borrow the name on each hop instead. Only a unique destination is copied. A second distinct terminal is ambiguous even if more paths remain. Type and runtime graphs stay separate.

Ten alternating fresh-index pairs per comparison on the same host, with 321 files and no diagnostics:

| Baseline | Wall median → candidate | CPU median → candidate | Paired 95% ratios, wall / CPU |
|---|---:|---:|---|
| [13e39de, before lookup change](cost-v39-binding.csv) | 2,378 → 2,275 ms | 3,087 → 2,985 ms | 0.945–0.971 / 0.957–0.977 |
| [v35, before receiver changes](cost-v35-binding.csv) | 2,282 → 2,255 ms | 2,973 → 2,958 ms | 0.981–1.008 / 0.989–1.012 |

Against 13e39de the medians fell **4.4% elapsed and 3.3% CPU**. Neither sampled RSS nor index size changed conclusively. The candidate matched all seven [canonical tables](../tests/test_contracts.py) including duplicates on the three project snapshots and the language corpus (1,444 files in total). The v35 comparison includes 177 more call rows. Its timing intervals cross equality, so the prior slowdown was not detected but a small regression is still possible. Index size rose 0.28% vs v35. Neither comparison is against CodeGraph.

A separate experiment delayed the path and destination edge indexes until resolution completed. Sampled RSS rose about 11% and both timing intervals included equality. Rejected.

## Interface fields and nullable receivers (v40)

[Method controls](members-v40.csv) · [Changed call targets](call-delta-v40.csv) · [Tests](../tests/test_contracts.py)

| Caller | Sites | v39 exact | v40 exact | CodeGraph, each | Still needed |
|---|---:|---:|---:|---:|---:|
| CodeGraph vendor JS | 188 | 188 | 188 | 185 | 0 |
| CodeGraph TS | 5,040 | 4,822 | 4,871 | 4,963 | 131 |
| Microsoft TypeScript | 3,066 | 2,789 | 2,812 | 2,784 | 113 |
| Excalidraw TS | 3,116 | 3,034 | 3,041 | 3,093 | 64 |
| Excalidraw TSX | 1,121 | 1,120 | 1,120 | 1,061 | 0 |

All 79 gains were new exact answers with no selected losses or selected extra targets. The separate 33,359 named binding sites stayed exact. The parser adapter represents interface properties as `Type field` but object type properties as `field: Type`. Resolve either form in its declaring module. A successful call cannot dispatch on null or undefined. Accept one remaining named owner, including simple generic arguments. Do not select among competing concrete types. Unrelated simple defaults and block comments nested in parameter types no longer hide a receiver.

The new diagnostic checks the full delta, not just the frozen controls. Compare distinct file, line, caller and destination tuples, including callback calls. On changed lines, ask the source-only compiler for every call's signature without giving it any candidate destinations. Of 306 added tuples, 217 matched the sole call's destination and 89 matched one of several calls on that line. No tuple was removed. Multiple calls on a line prevent attribution to a specific expression. This does not certify caller ownership, dynamic dispatch or completeness. It is not a new independent holdout.

```sh
python3 benchmarks/call_scope.py --node "$NODE24" --control members
python3 benchmarks/call_delta.py --node "$NODE24" --previous /path/to/53f4f47/dist
```

## Cold check after v40 and v41

[Ten alternating Microsoft TS pairs vs 53f4f47](cost-v39-v41.csv) retained all 321 files with 159 additional call rows. Median wall time rose from 2,357 to 2,365 ms (+0.30%), CPU from 3,083 to 3,095 ms (+0.39%), sampled RSS by 0.21% and index size by 0.05%. All four paired 95% intervals include equality. The storage change is eight 4 KiB pages at the median. This check covers the combined cost of the new receiver rules and routing changes on TS; it does not measure the extra parser pass on Dart or Go.

## Object parameters and typed defaults (v42)

[Method controls](members-v42.csv) · [Local pattern tests](../tests/test_contracts.py) · [Changed calls](call-delta-v42.csv)

A flat object pattern can rename a receiver. For `{ account: local }: Page`, resolve the field named `account` in the module declaring `Page`, not a class named `local` at the call site. A sibling flag with a simple default or an unrelated rest binding no longer hides a known receiver. Reject nested or computed bindings, a default on the selected field, rest objects and competing field types. For a directly typed parameter, a simple matching construction or a default from a property of `this` does not replace the declared owner. This locates a static declaration, not a guarantee of the runtime body.

| Caller | v41 | v42 | CodeGraph, each | Floor | Still needed |
|---|---:|---:|---:|---:|---:|
| CodeGraph TS | 4,871 | 4,873/5,040 | 4,963 | 5,002 | 129 |
| Microsoft TS | 2,812 | 2,819/3,066 | 2,784 | 2,925 | 106 |
| Excalidraw TS | 3,041 | 3,051/3,116 | 3,093 | 3,105 | 54 |
| Excalidraw TSX | 1,120 | 1,120/1,121 | 1,061 | 1,091 | 0 |
| Commander JS | 188 | 188/188 | 185 | 187 | 0 |

All 19 gains were new exact answers with no selected extras or losses. The gains were from previously blocked parameter, namespace and class lookups. The local destructuring example tests a separate path. All 33,359 named binding sites stayed exact. The method controls remain development evidence, not a holdout.

Across the three snapshots 57 distinct call tuples were added and none removed. The [first audit](call-delta-v42-before-fields.csv) had eight unknowns in Excalidraw. The compiler points to anonymous arrow initializers. The [revised diagnostic](import_sites.cjs) uses the declared name and span of the immediately enclosing class field only when that arrow is its initializer. The [compiler check](../tests/call_targets.py) leaves computed names, anonymous calls and missing methods unresolved. Neither the five method answer sets nor their scoring changed. Of 57 additions, 43 matched single-call lines and 14 matched one compiler target among multiple calls on the line. Those 14 are not unique confirmations.

## Typed locals and captured parameters (v43)

[Method controls](members-v43.csv) · [Changed calls](call-delta-v43.csv) · [Decision](../docs/adr/052.md) · [Compiler check](../tests/call_targets.py)

| Caller | v42 | v43 | CodeGraph, each | Floor | Still needed |
|---|---:|---:|---:|---:|---:|
| CodeGraph TS | 4,873 | 4,906/5,040 | 4,963 | 5,002 | 96 |
| Microsoft TS | 2,819 | 2,850/3,066 | 2,784 | 2,925 | 75 |
| Excalidraw TS | 3,051 | 3,054/3,116 | 3,093 | 3,105 | 51 |
| Excalidraw TSX | 1,120 | 1,120/1,121 | 1,061 | 1,091 | 0 |
| Commander JS | 188 | 188/188 | 185 | 187 | 0 |

An annotation can locate the declaration that a closure calls. In the compiler check, a nested function captures an interface parameter, a second shadows it with a class parameter and a third captures a local declared as that interface but constructed with the class. The fourth shadows it with `any`. TypeScript 5.9.3 and the index agree: contract, class, contract, no known target. No fixture code runs.

The first version gained 67 exact method answers while losing ten other compiler-supported call tuples. Anonymous callbacks shared their caller's row but hid its destructured parameters. A second attempt restored those ten but missed six additions when default expressions made the stored signature too complex. Use the actual parameter node for captures and keep the stored signature for its own destructured arguments. All 67 gains remain, with no selected extras or losses. The separate 33,359 named binding sites stayed exact.

On the three snapshots, 794 distinct tuples were added versus v42, none removed. Of those, 506 matched a single call on the line and 288 matched one of several calls. The latter are ambiguous. This diagnostic cannot certify runtime dispatch, caller attribution or unselected omissions. Remaining gaps include factory returns, namespaces and deeper property chains. Neither retired holdout was used.

[Site preservation by project, extension and control](preservation-v43.csv). A gain at one location must not hide a loss at another, even when both builds have the same total. This command checks exact answers including the absence of competing destinations on each selected line. It prints all rows before failing on a lost answer or a new extra. Also run the default full delta: the ten losses during development were outside these selected sites.

```sh
python3 benchmarks/call_delta.py --node "$NODE24" --previous /path/to/a4413e4/dist --preservation
python3 benchmarks/call_delta.py --node "$NODE24" --previous /path/to/a4413e4/dist
```

[Ten alternating Microsoft TS cold pairs against v42](cost-v42-v43.csv): wall median 2,196 → 2,228 ms (+1.44%, paired 95% ratio 1.011–1.020), CPU 2,880 → 2,924 ms (+1.54%, 1.013–1.020). Both regressed. Storage rose by 256 KiB (+0.40%). Sampled RSS was inconclusive. The graph gained 627 call rows but 626 distinct tuples. Profile scope walking and additional edge resolution separately. Do not remove supported relationships to recover time. This comparison is not against CodeGraph.

The extra row is intentional. In the pinned Microsoft snapshot, `src/compiler/scanner.ts:1119` calls `scanner.getTokenFullStart()` twice on one line. Both calls reach the same declaration. Preserve two rows in the index, but count one distinct endpoint tuple in the delta. The new [multiplicity test](../tests/test_contracts.py) checks same-line repetitions, callback kind, separate module aliases and changes after sync.

## Profiling typed and static receivers

Three disposable, instrumented Microsoft TypeScript indexes at 5883c8e each visited 24,056 dotted references. The 4,892 typed lookups had 2,559 distinct keys, took 47–51 ms and wrote 2,687 rows. Another 10,776 lookups checked for a local construction then a possible static call, but just 46 reached a static method. This latter path took 49–52 ms, not including the successful construction branch. These are exploratory timings, not competitive trials.

[Negative filters only, with borrowed row strings](cost-v42-filter.csv): ten alternating pairs on the same Microsoft files versus a4413e4 (v42). Median wall time fell 0.86% and CPU rose 0.05%. Both paired intervals include equality. This was not enough to rule out the regression.

[Filters plus transaction-local method targets](cost-v42-targets.csv): ten more alternating pairs against a4413e4. Median elapsed time fell from 2,203 to 2,175 ms (−1.27%, paired 95% ratio 0.982–0.990) and median CPU from 2,887 to 2,871 ms (−0.54%, 0.989–0.997). Sampled RSS was inconclusive. Storage was still 256 KiB above v42. This addresses the observed cold timing regression on this snapshot, not the general performance target.

[Same graph, optimized vs 5883c8e](cost-v43-targets.csv). With 58,040 call rows on each side, ten alternating pairs took 2,165 vs 2,234 ms elapsed (−3.11%, paired 95% ratio 0.964–0.972) and 2,865 vs 2,930 ms CPU (−2.21%, 0.973–0.982). Sampled RSS rose 1.11% at the median but the interval included equality (0.989–1.015). Storage matched in all trials. Both builds had the same timing scope. A slower outlier on the baseline reached 2,549 ms; the new maximum was 2,220 ms. A ten-run maximum is not a production percentile.

[Seven-table replay](equivalent-v43.csv) compared all stored rows across 1,444 input files, including repeated calls, declarations, bindings and diagnostics. All matched. Identical incomplete extraction on 17 matrix files remains incomplete. This does not compare the search index, SQLite layout, session behavior or external peers.

```sh
python3 benchmarks/graph_equivalence.py --previous /path/to/5883c8e/dist
python3 benchmarks/candidate_cost.py --previous /path/to/5883c8e/dist --project typescript
```

## Sibling defaults and overload diagnostics (v44)

[Method controls](members-v44.csv) · [Site preservation](preservation-v44.csv) · [Raw signature delta](call-delta-v44.csv) · [Separate body diagnostic](call-bodies-v44.csv)

A parameter with a simple default can share a signature with a known receiver. Accept dotted constants, plain quoted strings, flat object values and a zero-argument factory followed by a field. Do not infer the receiver's type from any of these defaults. Skip delimiters inside quoted strings so a later shadow cannot disappear. [Tests](../tests/test_contracts.py) include a hidden class name, a union, a missing annotation and stale targets after a definition changes.

| Caller | v43 | v44 | CodeGraph, each | Floor | Still needed |
|---|---:|---:|---:|---:|---:|
| CodeGraph TS | 4,906 | 4,906/5,040 | 4,963 | 5,002 | 96 |
| Microsoft TS | 2,850 | 2,856/3,066 | 2,784 | 2,925 | 69 |
| Excalidraw TS | 3,054 | 3,065/3,116 | 3,093 | 3,105 | 40 |
| Excalidraw TSX | 1,120 | 1,120/1,121 | 1,061 | 1,091 | 0 |
| Commander JS | 188 | 188/188 | 185 | 187 | 0 |

No selected answer was lost and no competing target was added. Across the snapshots, 31 distinct call tuples were added and none removed. On the original signature diagnostic, 24 matched a single call, five matched one of several calls, one differed and one was unknown.

Both exceptions involve `ts.map` in Microsoft's `src/harness/fourslashImpl.ts` at lines 957 and 959. The compiler selected the overload at `src/compiler/core.ts:316`. Bloodgraph returned the implementation at line 320. On line 957 there are also unresolved calls. Preserve these as signature discrepancies.

The additional `call_delta.py --implementations` report checks for exactly one body of the same symbol, syntax kind and parent. [Compiler tests](../tests/call_targets.py) cover two signatures each for a function and class method, and an interface contract that must not become a class call. On this separate diagnostic 25 matched single-call lines and six matched one of multiple calls. It does not update the signature result, method floors or production graph. A user asking for the selected overload still needs a distinct answer from one asking for executable code.

[Ten alternating Microsoft TS pairs vs ff90e3c](cost-v43-v44.csv) included 14 more call rows. Elapsed median fell 1.11% (paired 95% ratio 0.981–1.001), CPU fell 0.71% (0.986–1.003) and sampled RSS rose 0.19% (0.988–1.033). None establishes a change. The index used 36 KiB fewer in every pair despite the additional calls. This does not establish a general storage reduction.

## Nested generic arguments (v45)

A receiver of type `Channel<Packet<Key, Value[]>>` dispatches on the outer channel. A receiver of type `Channel<Value>[]` does not. The previous parameter check split at every comma and treated array brackets inside the arguments as a reason to reject the whole type.

The resolver now consumes named arguments, commas, nested type applications and array suffixes in one pass, without recursive calls or an allocation per argument. Only erase the argument list if the entire list matches. Do not treat intersections, competing union owners, unbalanced terms, callable types or indexed access as an unambiguous owner. This rule identifies the declaring type, not a runtime specialization or a selected overload.

[Compiler control](../tests/call_targets.py): both TypeScript 5.9.3 and Bloodgraph select the imported method for a nested generic and an optional channel of arrays. Neither finds that method on the array receiver in this isolated no-library fixture. [Integration controls](../tests/test_contracts.py) include a property, a competing owner, sync after replacing the target and comparison with a fresh index.

[Preservation](preservation-v45.csv) · [Unfiltered change](call-delta-v45.csv). All seven new call tuples in the CodeGraph project matched the compiler on single-call lines. No tuples were removed. The other two snapshots showed no changes. All 33,359 named binding controls retained their answers. This is development evidence, not an unseen evaluation.

[All 15 rows on fresh indexes](members-v45.csv), including both pinned references:

| Caller | v45 exact | CodeGraph, each | Floor | Still needed |
|---|---:|---:|---:|---:|
| CodeGraph TS | 4,913/5,040 | 4,963 | 5,002 | 89 |
| Microsoft TS | 2,856/3,066 | 2,784 | 2,925 | 69 |
| Excalidraw TS | 3,065/3,116 | 3,093 | 3,105 | 40 |
| Excalidraw TSX | 1,120/1,121 | 1,061 | 1,091 | 0 |
| Commander JS | 188/188 | 185 | 187 | 0 |

[Ten alternating cold pairs](cost-v44-v45.csv) on the CodeGraph snapshot against d058fd6: elapsed median −0.11%, CPU −0.81%, sampled RSS +0.58%. All three paired 95% intervals include equality. The index stored seven additional call rows and grew by 8 KiB in every trial (37,404,672 to 37,412,864 bytes). This is a storage regression vs the prior Bloodgraph build. It is not a matched speed or coverage claim against CodeGraph.

[Nonexact receivers by declaration](receiver-types-v45.csv): reproduce with `python3 benchmarks/member_gaps.py --node "$NODE24" --by-declaration`. Variables initialized by a call account for 43 of the 127 CodeGraph TS misses, 56 of 210 Microsoft TS misses and 3 of 51 Excalidraw TS misses. A parameter declared in an enclosing function accounts for another 9, 20 and 14 respectively. These are compiler syntax categories, not proof of the cause or estimates of recoverable answers. Investigate factory return types and captured parameters with conflicting local names before relaxing any owner check.

## Typed getters (v46)

A getter's annotation can identify the receiver of a subsequent call. Resolving it in the caller's scope can select a namesake instead. [ADR 056](../docs/adr/056.md) explains why we keep the accessor token, use the declaring module and stop at ordinary methods. A [compiler probe](../tests/call_targets.py) distinguishes an interface from the class constructed inside the getter and checks an invalid method access. [Sync controls](../tests/test_contracts.py) include a derived shadow, type parameter, static accessor and competing declarations.

[Site preservation against 0d93795](preservation-v46.csv): 13 more exact CodeGraph TS answers and seven more on Microsoft TS. No selected losses, new competing targets or changes to the 33,359 named binding answers. [All changed call tuples](call-delta-v46.csv): 103 additions on CodeGraph and 21 on Microsoft TS, none removed. TypeScript confirmed 91 additions on single-call lines. For the other 33 the target is present among multiple calls on the line. This is weaker evidence than identifying the exact call. No Excalidraw tuples changed.

[Fresh indexes, both pinned references](members-v46.csv):

| Caller | v46 exact | CodeGraph, each | Floor | Still needed |
|---|---:|---:|---:|---:|
| CodeGraph TS | 4,926/5,040 | 4,963 | 5,002 | 76 |
| Microsoft TS | 2,863/3,066 | 2,784 | 2,925 | 62 |
| Excalidraw TS | 3,065/3,116 | 3,093 | 3,105 | 40 |
| Excalidraw TSX | 1,120/1,121 | 1,061 | 1,091 | 0 |
| Commander JS | 188/188 | 185 | 187 | 0 |

[Ten alternating cold pairs](cost-v45-v46.csv) on the CodeGraph project vs 0d93795: median elapsed was 1,782 ms on both builds. CPU changed by −0.24%. Both intervals include equality. Sampled RSS rose by 1.09% (paired 95% ratio interval 1.002–1.026) and the main index grew 72 KiB on every trial. Keep both regressions open. The 103 additional calls change the stored graph, so this is not a matched performance comparison against CodeGraph.

[Ten further pairs, reversing which build starts](cost-v46-v45.csv): now **v45** had 1.12% higher sampled RSS. In each series the build listed second had the higher median despite alternating individual trials. The initial memory regression did not reproduce consistently. Neither order supports a clear timing difference. Keep the two series separate.

[Main file allocation](storage-v45-v46.csv) reproduced the 72 KiB increase on CodeGraph. Of that, 36 KiB went to the source index, 16 KiB to the destination index, 4 KiB to the edge path index, 12 KiB to the edges and 4 KiB to references. Total payload grew by 27,590 bytes. Unused space within allocated pages grew by 44,187 bytes, including 30,452 inside the source index. Microsoft TS grew 8 KiB and Excalidraw 4 KiB. These are separate fresh builds. No peak or WAL measurement.

Run `python3 benchmarks/storage_cost.py --previous PREVIOUS --candidate CANDIDATE` with two binary directories and SQLite with dbstat. The check accounts for all main database pages, including free pages, and rejects incomplete snapshots. It does not check graph equivalence. Use `graph_equivalence.py` as a separate gate for optimizations.

## Imported types and factory scopes v47

[Both CodeGraph builds](members-v47.csv) · [Site preservation](preservation-v47.csv) · [Full change audit](call-delta-v47.csv) · [Decision](../docs/adr/059.md)

| Development control | v46 → v47 | Sites | Each pin | Required | Still needed |
|---|---:|---:|---:|---:|---:|
| Microsoft TS | 2,863 → 2,879 | 3,066 | 2,784 | 2,925 | 46 |
| CodeGraph TS | 4,926 → 4,960 | 5,040 | 4,963 | 5,002 | 42 |
| Excalidraw TS | 3,065 → 3,073 | 3,116 | 3,093 | 3,105 | 32 |
| Excalidraw TSX | 1,120 → 1,120 | 1,121 | 1,061 | 1,091 | 0 |
| Commander vendor JS | 188 → 188 | 188 | 185 | 187 | 0 |

All 58 gains were additional exact answers. No previously exact selected site was lost, no competing answer was added and all 33,359 named-function sites stayed exact. The two compatibility development replays retained the same 284/300 and 294/300 answers by identity. No release holdout was used.

Across the broader graph, 212 calls were added and none removed. The compiler named the destination alone on 172 lines and among multiple calls on another 35. Do not count the other five as matches. On three Excalidraw calls to `focusContainer`, the checker points to the signature in `types.ts:1316`; the graph points to the annotated field in `App.tsx:2828`. The two remaining calls point to fields initialized with wrappers, `syncActionResult` and `resetShouldCacheIgnoreZoomDebounced`. The checker supplied no target for either. These are navigation destinations, not verified runtime calls. Keep the contract distinction and wrapper verification open.

The same language controls, dispatch checks and depth audit produced identical CSVs to v46. The 31 differing language groups and 17 diagnostics remain open.

## Captured constructions and factory chains v48

[Both CodeGraph builds](members-v48.csv) · [Site preservation](preservation-v48.csv) · [Full change audit](call-delta-v48.csv) · [Decision](../docs/adr/061.md)

| Development control | v47 → v48 | Sites | Each pin | Required | Still needed |
|---|---:|---:|---:|---:|---:|
| Microsoft TS | 2,879 → 2,889 | 3,066 | 2,784 | 2,925 | 36 |
| CodeGraph TS | 4,960 → 4,976 | 5,040 | 4,963 | 5,002 | 26 |
| Excalidraw TS | 3,073 → 3,073 | 3,116 | 3,093 | 3,105 | 32 |
| Excalidraw TSX | 1,120 → 1,120 | 1,121 | 1,061 | 1,091 | 0 |
| Commander vendor JS | 188 → 188 | 188 | 185 | 187 | 0 |

Captures added 18 exact answers. [One annotated intermediate method](../docs/adr/062.md) added eight more. The first chain implementation treated a getter as a method. A new negative test failed before the fix and passed afterward. No selected exact answer was lost, there were no new competing destinations and all 33,359 named-function answers remained exact. Across all three projects, 40 calls were added and none removed. The compiler named the graph's target alone on 30 lines and among multiple calls on ten. The latter do not prove which expression bound to which target. Both development replays kept the same 284/300 and 294/300 answers. The five v47 exceptions remain open.

CodeGraph TS now leads the references by 13 answers, but the error reduction is still short of the required half. Excalidraw TS trails both references by 20. Do not pool the gains across projects.

## Index v49 Ruby change

[Both references](members-v49.csv) · [Identity comparison](preservation-v49.csv) · [All changed calls](call-delta-v49.csv). Against 183a0ae, all 33,359 named functions remained exact. All five method groups and both reference results matched the preceding table. No new or removed calls across the three TS/JS snapshots. This is a regression check, not an assessment of [Ruby method recovery](DEPTH.md#ruby-quoted-appends).

## Scope and field evidence v50

[Exact-site preservation](preservation-v50.csv) · [Changed calls](call-delta-v50.csv) · [Decision](../docs/adr/065.md)

| Development control | v49 → v50 | Sites | Floor | Short |
|---|---:|---:|---:|---:|
| Microsoft TS | 2,889 → 2,913 | 3,066 | 2,925 | 12 |
| CodeGraph TS | 4,976 → 4,995 | 5,040 | 5,002 | 7 |
| Excalidraw TS | 3,073 → 3,083 | 3,116 | 3,105 | 22 |
| Excalidraw TSX | 1,120 → 1,120 | 1,121 | 1,091 | 0 |
| Commander vendor JS | 188 → 188 | 188 | 187 | 0 |

Against 00c25ab the six changes recovered 53 exact answers without losing any or introducing competing destinations at scored sites. All 33,359 named functions stayed exact. The awaited-factory change passed a new compiler fixture but recovered no measured answers by itself. A first version incorrectly trusted an async overload body. The negative control now passes. Captured factories added 24, instance aliases four, annotated chains 15 and loop/arrow scope ten. Of 108 broader additions, the compiler named the destination alone on 77 lines and among multiple calls on 31. No calls were removed. The 31 are not expression-level confirmations.

For the five v47 exceptions, [the compiler](field-origins-v50.json) locates the same class field as the graph in all five cases. Three calls select the interface signature at `types.ts:1316` but the field holds an arrow at `App.tsx:2828`. Two fields have call initializers (`withBatchedUpdates` and `debounce`); the snapshot checker gives neither a target signature. These are useful navigation results, not five verified runtime targets. This additional diagnostic does not change any answer key.

From the repository root with the pinned oracle and snapshots:

```sh
node benchmarks/import_sites.cjs "$PWD/.build/oracle/node_modules/typescript/lib/typescript.js" \
  .build/m1-src excalidraw call-fields < benchmarks/field-lines-v50.json
```

[Both pinned references](members-v50.csv) scored 2,784 on Microsoft TS, 4,963 on CodeGraph TS, 3,093 on Excalidraw TS, 1,061 on TSX and 185 on vendor JS. Bloodgraph trails both by ten on Excalidraw TS. Neither a lead on another project nor the absence of a false positive on the selected sites closes that gap.

## Guarded reassignment v51

[Identity audit](preservation-v51.csv) · [Changed calls](call-delta-v51.csv) · [Decision](../docs/adr/066.md)

The guarded fallback control failed on 1d5945f. A new [compiler fixture](../tests/call_targets.py) now verifies both the factory and the imported result method. [Negative cases](../tests/test_contracts.py) include a different field type, unguarded and wrong-branch assignments, a closure write, destructuring and loop rebinding. Changing the preferred field type removes the edge on sync and produces the rebuilt graph.

CodeGraph TS gained 12 exact sites, reaching 5,007/5,040. There were 13 new graph calls on that repository: 12 matched single-call lines and one matched a target among multiple expressions. No other repository changed. There were no lost identities or added competing targets. Named functions stayed at 33,359/33,359. Do not count the additional ambiguous line as an exact gain. The [v50 stress failure](EDITS.md#scope-aware-typescript-worker-v50) remains a separate release blocker.

[Both CodeGraph builds](members-v51.csv) returned 4,963 correct CodeGraph TS results with 77 missed sites apiece. Bloodgraph missed 33, a 57% reduction on this one control. The Microsoft and Excalidraw TS gaps to their floors are still 12 and 22. Neither TSX nor vendor JavaScript regressed.

## Destructured results v52

[Binding and ownership rules](../docs/adr/068.md). The new [compiler fixture](../tests/call_targets.py) checks the selected factory method and both direct and captured calls on a renamed result property. The consumer, named return interface and concrete field type are in three separate modules.

[Site identities](preservation-v52.csv) · [Changed calls](call-delta-v52.csv) · [Remaining misses](receiver-types-v52.csv)

Microsoft TS gained 14 exact sites over 81b3830 (2,913 → 2,927/3,066). Relaxing the blanket generic-owner exclusion only for disjoint parameter names recovered ten. Keeping a destructured value tied to the enclosing initializer across function boundaries recovered four more. No selected identity was lost and no competing destination was added. Of the 55 additional graph calls, 15 were unique compiler matches on their lines. Forty matched one of several calls on a line; those are not unique confirmations. No removals or changes on either other repository.

The first version could mask a previously declared local just because its name reappeared as the key in an unrelated rename. A broader correction then exposed an extra interface method in the Vite development replay (294 → 293 exact): the checker can identify a static contract without proving an implementation. Limit the correction to flat aliases and leave nested patterns conservative. No protected data or answer key changed.

Repeat the remaining-miss diagnostic with `python3 benchmarks/member_gaps.py --node "$NODE24" --by-declaration`. Excalidraw TS still has 33 nonexact sites, including six binding elements, five import specifiers and seven typed parameters. These are syntax groups, not seven verified inference fixes. At least 22 additional exact sites are required.

[Both CodeGraph builds](members-v52.csv) missed 282 exact answers on Microsoft TS. Bloodgraph missed 139, a 50.7% error reduction on this control. The other four groups matched their v51 figures. Both development replays retained all previously exact questions (284/300 and 294/300), including the Vite case. These are development results, not independent release qualification.

## Inline parameters and imported constants v53

[Site preservation](preservation-v53.csv) · [Changed calls](call-delta-v53.csv) · [Remaining declarations](receiver-types-v53.csv) · [Decision](../docs/adr/069.md)

Excalidraw TS improved from 3,083 to 3,094/3,116. Eleven more exact sites are required. No selected identity was lost and no competing target was added. Across all three snapshots, 45 new calls matched single-call lines and one matched one of several calls. None were removed. The other four method scores did not change; all 33,359 named functions stayed exact.

The first run failed an older static-call test: it expected no result for a destructured, explicitly typed instance. The [compiler fixture](../tests/call_targets.py) confirms an instance method in that position. The revised test now requires that exact instance destination and separately rejects a static call on the same binding. Switching the declaration from static to instance and removing the other method reverses both results after sync. Neither frozen benchmark labels nor protected questions changed.

[Both references](members-v53.csv) scored 3,093 on Excalidraw TS, with 23 nonexact sites each versus Bloodgraph’s 22. This small lead does not meet the error reduction requirement. The initial implementation also lost one development answer (284 → 283): two new callers displaced two existing results on a full page. Ranking projected calls after otherwise equal neighbors restored the answer without removing any graph edges. Both development replays retained their exact identities (284/300 and 294/300). A mixed-evidence regression test covers first-page order and synchronization.

## Nested bindings and inherited instances v54

[Both CodeGraph builds](members-v54.csv) · [Site preservation](preservation-v54.csv) · [Changed calls](call-delta-v54.csv) · [Remaining declarations](receiver-types-v54.csv) · [Decision](../docs/adr/070.md)

Relative to 528b5f0 the compiler control gained 11 exact Excalidraw TS sites, one TSX and two Microsoft TS. No previously exact site was lost. All five development floors now pass. This does not establish accuracy on unseen repositories or resolve the language-depth inventory.

| Control | Bloodgraph exact | Each pin exact | Nonexact, Bloodgraph vs pin |
|---|---:|---:|---:|
| Microsoft TS | 2,929/3,066 | 2,784 | 137 vs 282 |
| CodeGraph TS | 5,007/5,040 | 4,963 | 33 vs 77 |
| Excalidraw TS | 3,105/3,116 | 3,093 | 11 vs 23 |
| Excalidraw TSX | 1,121/1,121 | 1,061 | 0 vs 60 |
| Vendor JS | 188/188 | 185 | 0 vs 3 |

The first draft blocked fallback across every unrecognized loop. This lost four calls outside the selected controls. Three were in loops with no initializer; the fourth was in a loop that reused a parameter name. In the latter, the iterable's declaration independently gives the same element type (`ScriptInfo.containingProjects: Project[]`), but general iterable inference is still open. The final change narrows the new exclusion to destructured loop bindings. No calls were removed. Both 300-question development replays kept all previous exact answers (284 and 294).

The primary signature audit confirmed 14 of 15 additions as the only call on the line. The one unresolved name, `tryParseSpreadsheet`, crossed a named import and a local export list. The checker selected an anonymous arrow; [its direct variable binding](binding-v54.json) is the same declaration as the graph target. The separate diagnostic below does not change primary scores. It rejects wrappers and destructuring in [compiler tests](../tests/call_targets.py).

```sh
echo '[["packages/excalidraw/components/App.clipboard.ts",[153]]]' |
  "$NODE24" benchmarks/import_sites.cjs "$PWD/.build/oracle/node_modules/typescript/lib/typescript.js" \
    "$PWD/.build/m1-src" excalidraw call-bindings
```

## Defaulted callbacks v57

[Before](default-callbacks-v56.csv) · [After](default-callbacks-v57.csv) · [Compiler control identities](preservation-v57.csv) · [Unrestricted delta](call-delta-v57.csv)

A function parameter named `slot` hid a same-named module declaration, even inside a captured arrow. Bloodgraph v56 incorrectly reported both as callers of the module function. Across TS, TSX, JS and JSX, direct-edge controls improved from **8/16 to 16/16**. Both CodeGraph pins scored **16/16**. Per suffix, two calls must not select fixed targets; two other calls must reach their actual global and nested declarations. The eight conditional uses remain indexed as references, not direct calls. Node ran only the authored program, checking omitted arguments, explicit `undefined`, overrides and the two positive cases. This does not measure callback-flow recall.

The compiler development controls preserved every previously correct site and all 33,359 named functions without adding competing targets. The full graph comparison removed exactly one edge outside those controls. The primary signature diagnostic did not name the destination. TypeScript 5.9.3 instead identifies the [parameter on line 10053](https://github.com/microsoft/TypeScript/blob/050880ce59e30b356b686bd3144efe24f875ebc8/src/compiler/utilities.ts#L10053-L10058) as the symbol read on line 10056. Its default is a composed predicate, not the previously reported `path.ts:115` declaration. That establishes binding identity, not a runtime target. No calls were added.

```sh
python3 benchmarks/default_callbacks.py --node "$NODE24" --strict
python3 tests/test_contracts.py Contract.test_default_callback_parameter_hides_unrelated_global_and_import
python3 tests/call_targets.py --node "$NODE24"
echo '[["src/compiler/utilities.ts",[10056]]]' |
  "$NODE24" benchmarks/import_sites.cjs "$PWD/.build/oracle/node_modules/typescript/lib/typescript.js" \
    "$PWD/.build/m1-src" typescript call-parameters
```

The contract test also checks renamed imports. Removing then restoring the parameter in both JS and TS gave four matching seven-table sync/rebuild comparisons. [Conditional dependency work](https://github.com/RobLe3/bloodgraph/issues/38) remains open. See [ADR 075](../docs/adr/075.md).

## Nested this paths, format 60

[Preservation by identity](preservation-v60.csv) retained 33,359 named functions and the five existing method scores. [Outside the selected controls](call-delta-v60.csv), the compiler supported 86 additional source-only sites, 82 as single matches. See [the removed map link and workspace comparison](WORKSPACES.md#nested-receiver-audit-on-format-60). To reproduce, run `python3 -B benchmarks/call_delta.py --previous PREVIOUS/dist --candidate CANDIDATE/dist --node "$NODE24"` with 5a4fe62 and the format-60 pair. Repeat with `--preservation`. Neither command reads a retired evaluation.

## Local factories on shared lines, format 61

[ADR 085](../docs/adr/085.md) addresses an undercount on a small, independent TypeScript 5.9.3 fixture. The checker identified `create`, inherited `touch` and `Service.write`. Format 60 lost the last call when the first two shared a line. Run `python3 -B tests/call_targets.py --node "$NODE24"` with the prepared compiler. All 19 compiler checks passed. In [the 40-importer control](../tests/test_contracts.py), adding and removing the inherited method changed its edge without losing or rewriting the local initializer. Repeated initializers and same-name method collisions still abstain.

[Preservation](preservation-v61.csv) versus the retained format-60 pair: all 45,709 previously exact answers retained out of 45,890, no gains or new competing targets. [Full source-only delta](factory-v61-delta.csv): zero added or removed call sites on the three development snapshots. This is a fixture-level correction, not an improvement to those aggregate scores. Reproduce with `python3 -B benchmarks/call_delta.py --previous PREVIOUS/dist --candidate CANDIDATE/dist --node "$NODE24" --preservation`, then repeat without the final flag.

Blood SHA-256 `f117c62eec7e83bcab0f7509036fa55f4a7b8a60a564ee8c0820ee60eab2f3e9`; first format-61 worker `d0575075e9f202434d6b52a87ac24c49744a6830bb52d58223ba5f0bd7597555`. After the owner check, worker `08874b0367b41d218a43a2d6fb711d66ef9a9a2af331cbac80d8c785cd6411d2` matched all eight graph tables across the same three snapshots and the language matrix (1,444 files, 16 unchanged diagnostics) versus the retained format-60 writer. The four Excalidraw workspace inventories matched byte for byte. The 37 binding-only additions remain open.

## Plain parameters on format 63

Format 62 linked `function invoke(collect) { collect() }` to a same-named global. A typed parameter, a captured parameter, a parenthesized arrow, an inline unparenthesized callback and a same-named import reproduced the error. [ADR 089](../docs/adr/089.md) keeps the parameter reference without claiming a runtime destination. Removing the parameter makes the ordinary global call visible again. Genuine globals and nearer nested declarations remain. Both TS and JS syncs matched rebuilds.

The [unrestricted comparison](call-delta-v63.csv) found 50 distinct Microsoft TypeScript caller-line destinations removed, no additions and no CodeGraph or Excalidraw site changes. Signature-based classification reported all 50 as unknown. The [lexical audit](parameters-v63.json) instead counted 51 edge occurrences on 50 lines, including a duplicate. TypeScript 5.9.3 bound all 51 matching callee names to parameters. The audit checks source, line, owner and reference multiplicity in the graph and file, line, spelling and multiplicity against the compiler. This is not expression-column attribution.

[Identity preservation](preservation-v63.csv) retained 45,709/45,890 exact answers with no new competing targets. The removed false positives are outside those positive controls. No score increase is claimed. All four Excalidraw source and workspace inventories matched the format-61 replay byte for byte. The 37 binding-only occurrences remain separate.

Reproduce with `python3 -B benchmarks/parameter_delta.py --previous V62/dist --candidate V63/dist --node NODE24` on the frozen development sources. Pass those same arguments to `benchmarks/call_delta.py` with and without `--preservation`. Development worker SHA-256 `8aab0756bf13c39f7d25c50801107c3b9e9aad20aef1c085ec12c02d19a9121f`, compared with `37ab7383571febc9572dbef5a6b7b3212e59c25b7812b7160fd11b76bfbc738f`.

## Destructured parameters on format 65

[ADR 092](../docs/adr/092.md) · [Preservation](preservation-v65.csv) · [Call changes](call-delta-v65.csv) · [Lexical checks](parameters-v65.jsonl).

On macOS ARM64, worker SHA-256 `976219729a9584cd3608d38a080e339662414076c149611577414e3c3ed1ce6e`. The old TypeScript fixture emitted twelve calls instead of six. The new reader kept the six intended calls separately for TypeScript and JavaScript. Switching an alias to a key restored the real call, and reversing that edit removed it. Each sync matched a clean index. The compiler fixture distinguishes captured, renamed, defaulted and array bindings from a property key, initializer or non-parameter local.

Against format 64, the 45,709 correct source-only controls remained correct by identity (45,890 total). No gains on the remaining 181. Ten Microsoft TypeScript call occurrences and one Excalidraw occurrence disappeared. No other call-site differences in this comparison. Signature matching alone could not adjudicate these removals. For all eleven, the TypeScript compiler bound the callee to a binding element inside a parameter, not the global. That does not identify a runtime argument. [Workspace replay](WORKSPACES.md#format-65-parameter-replay) verified the same single removal on enriched inputs.

Reproduce with the [format-63 commands](#plain-parameters-on-format-63) using V64 and V65. Add `--patterns --project typescript` to `parameter_delta.py`, then repeat with `--project excalidraw`. Run the new `destructured_parameter_calls` contract and `tests/call_targets.py` against the matching binaries. These are development controls, not release evaluation.

Separate negative probes still found unrelated global `tick` calls for `const {tick} = input; tick()`, `for (const tick of items) tick()` and `catch (tick) { tick() }` in TS and JS. Each requires its own scope boundary. Keep LOCAL-SHADOW open.

## Local pattern scopes on format 66

[ADR 093](../docs/adr/093.md) · [Preservation](preservation-v66.csv) · [Call changes](call-delta-v66.csv) · [Compiler checks](locals-v66.jsonl).

The expanded regression fixture against format 65 returned thirteen direct relationships instead of seven. Format 66 kept the seven expected links independently in TS and JS, including calls after scope exit and a nearer nested function. Renaming a bound identifier to a property key restored the global link. Both edits matched rebuilds. Separate TypeScript compiler probes checked lexical declarations at seven call lines for each language, including closures. No project code ran.

On the public development inputs, one Microsoft and one Excalidraw occurrence were removed, no other site differences. Both callee identifiers resolve to local bindings in the compiler. This evidence rejects the old name-based target; it does not identify a runtime value. The same 45,709/45,890 identities remain exact. [Workspace replay](WORKSPACES.md#local-scope-replay) retained all 1,540 positives. The 181 non-exact development answers are still open.

Run the [previous procedure](#destructured-parameters-on-format-65) with V65 → V66, substituting `--locals` for `--patterns`. Use `python3 -B tests/test_contracts.py -k scoped_calls` on a matching build. In separate import probes neither build linked bare calls after destructuring a namespace import or a require result. This limitation still needs module evidence.

## Destructured namespace functions on format 67

[ADR 094](../docs/adr/094.md) · [Identity comparison](preservation-v67.csv) · [Graph delta](call-delta-v67.csv).

On macOS ARM64 the format-66 worker missed all three TypeScript compiler targets: shorthand, renamed and captured calls. In the first experiment a generator shadow produced a false link, while the substring `var` in a function name blocked a real one. Reject conflicting declarations and match a whole token. The revised pair matched 3/3 declarations separately in TS and JS. The extended contract checked six positive namespace calls per language, a real global, shadowing, mutable bindings, defaults, late declarations, absent, non-callable and duplicate exports. Changes to the import, target and barrel (including conflicting star exports) matched clean rebuilds after all nine transitions per language.

Run `python3 -B tests/test_contracts.py -k namespace_pattern` and `python3 -B tests/call_targets.py --node "$NODE24" --oracle .build/oracle` against the matching build. Repeat the source-only procedure with format 66 as previous and 67 as candidate. No site changes on the three public development projects: 45,709/45,890 retained, not an accuracy gain. The [workspace replay](WORKSPACES.md#namespace-pattern-replay) was also unchanged.

The development diagnostic `python3 -B benchmarks/member_gaps.py --node "$NODE24" --by-declaration` reproduced the [format-54 buckets](receiver-types-v54.csv). All 181 remaining lines lack the selected endpoint without a competing call in this control. Eight Microsoft TS receivers were parenthesized type assertions. Test their declared types separately from runtime dispatch. No retired holdout used.

Worker SHA-256 `64c2cfe06bf32369f13dfd68d47b17c5d4cf612160cb3b1eed90b23862058fb9`; launcher `f117c62eec7e83bcab0f7509036fa55f4a7b8a60a564ee8c0820ee60eab2f3e9`.

## Asserted selections and factory results on format 68

[ADR 095](../docs/adr/095.md) · [Site preservation](preservation-v68.csv) · [Full change counts](call-delta-v68.csv).

Microsoft TypeScript improved from **2,929 to 2,941/3,066** on the development control. Eight recoveries came from parenthesized type assertions; retaining non-null factory origins added four more. No previously exact answer was lost and no competing destination was added on the controls. The other seven groups were unchanged, including 33,359/33,359 named bindings. The combined result is 45,721/45,890, with 125 Microsoft, 33 CodeGraph and 11 Excalidraw TS misses. This is not independent evaluation.

The first candidate added 11 Microsoft graph calls, all single compiler matches. The final candidate added 22 relative to 142cf1a: 19 single matches and three lines with multiple expressions. No other additions or removals. The compiler identified one compatible expression on each of the three lines in `src/server/session.ts`: the inner `getLanguageService` at 1570, and the outer `positionToLineOffset` at 2416 and 2512. These are not three more single-call lines. Graph edges still lack expression spans.

The new JSONL diagnostic includes every compiler call beginning on a changed line, including unresolved and repeated targets. Offsets are absolute UTF-16 code units, end exclusive. This output is for review only. The regression test distinguishes two calls to the same target after a non-BMP character.

Run in an isolated development checkout with both pairs and the frozen inputs:

```sh
python3 -B tests/test_contracts.py -k asserted_receiver -k non_null_factory
python3 -B tests/call_targets.py --node "$NODE24" --oracle .build/oracle
python3 -B benchmarks/call_delta.py --node "$NODE24" --previous "$V67" --candidate "$V68" --preservation
python3 -B benchmarks/call_delta.py --node "$NODE24" --previous "$V67" --candidate "$V68"
python3 -B benchmarks/call_delta.py --node "$NODE24" --previous "$V67" --candidate "$V68" --spans
```

V67 and V68 point to the respective binary directories. The synthetic fixtures also checked type-only namespace imports, a same-named local class, generic and block masks, interfaces, unresolved names, union results and changed factory owners. Incremental results matched rebuilds. Type assertions are statements by the program author, not proof of runtime dispatch. The worker SHA-256 on macOS ARM64 was `3d95e093ac4ccf8ae09691c2b8f27c8b764580a67129783846db2d4d45a39a6b`, same launcher as format 67.

## Catch bindings

Format 81 vs 87ee66e (80), local macOS ARM64. The frozen CodeGraph
`recreate` handler calls `lock.release()` at src/index.ts:583. TypeScript
5.9.3 selects FileLock.release at src/utils.ts:660. The exception name
is disjoint from lock. Conversely, an exception named like an enclosing
parameter can invalidate a previously plausible method target.

Run `python3 tests/test_contracts.py -k test_catch_receivers` and
`python3 tests/call_targets.py --node "$NODE24"` after building the
candidate and preparing the frozen compiler. The independent Ticket
test went from two missed and two incorrect targets to all five outcomes
matching the checker. A first change still linked through a catch binding
shadowing the constructor. The final candidate passes that case, nested
patterns, all three sync/rebuild states and all 27 compiler diagnostics.

[Preservation](preservation-v81.csv) gained six exact identities with
none lost or newly competing. CodeGraph TS 5,007→5,012/5,040, Microsoft
TS 2,941→2,942/3,066. Other groups unchanged: **45,727/45,890** combined.
[Full delta](call-delta-v81.csv): eleven added calls, no removals. Six
lines had a single matching expression. Five had multiple expressions
including one matching target; no one-to-one span claim. The other six
non-reference graph tables matched across 1,444 earlier inputs. No edge
changed in the 211-file matrix. The two compatibility development replays
kept 284/300 and 294/300 exact, both 75/75 located, without endpoint losses.

Use `benchmarks/call_delta.py` with `--previous`, `--candidate` and
`--node` as above. Run separately with `--preservation` and `--spans`.
The counts above group the latter by project and change. Exact compiler
spans, graph differences, rejected attempts and replay logs are in
`.build/catch81/`. [ADR 111](../docs/adr/111.md) explains the two scopes.

### Namespace parameter types

Format 83 could send a call to a file-level class instead of the class
declared with its caller inside a namespace. A generic parameter with
the same spelling could also reach that class. Format 84 uses the
annotation's declaration block, including for captured parameters.
[ADR 114](../docs/adr/114.md) describes the scope limits.

Run `python3 -B tests/call_targets.py --node "$NODE24"` with the prepared
TypeScript 5.9.3 oracle and `python3 -B tests/test_contracts.py -k test_namespace_parameter`
on a built checkout. The compiler fixture changed from three missing
targets and two incorrect ones to all five outcomes matching. The edit
test compares three states with rebuilds and checks that an anonymous
callback keeps its relationship kind.

[Site preservation](preservation-v84.csv): Microsoft TypeScript
2,942→2,950/3,066, no losses or new competing answers in any of eight
groups. Combined: **45,735/45,890**. [Full delta](call-delta-v84.csv):
15 additions, no removals. Eleven are the sole expression on the line;
four have a matching expression among several. All are in
`src/services/findAllReferences.ts`. The first audit assumed direct calls
only and rejected line 2711. The source and format-83 references confirm
one callback there. All 15 kinds match the prior references: 14 direct,
one callback.

Of 19 changed references, 18 now carry a namespace owner, including
three calls through function-valued fields that remain unresolved.
The nineteenth is an intersection alias in `harnessIO.ts`, not a class.
The other six graph tables matched on 1,444 inputs. No graph rows
changed in the depth sample. Repeat the two `call_delta.py` commands
[above](#catch-bindings) with formats 83 and 84. Local evidence,
including the failed assumption: `.build/tsnamespace84/`.

### Module cache annotations

On macOS ARM64, format 84 indexed the lazy cache fixture without warnings
but missed all three compiler-selected calls. Format 85 matches all three
and leaves both namesakes unresolved. Reproduce after building:

```sh
python3 -B tests/call_targets.py --node "$NODE24"
python3 -B tests/test_contracts.py -k test_module_let
```

The first patch suppressed every function containing `var`. It missed three
valid calls, including one where a nested function owned the shadow.
[ADR 115](../docs/adr/115.md) describes the revised check. The edit test
compares seven states to rebuilds: imported alias, changed owner,
ambiguous union, removal, private binding, conflict and restoration.

The next patch passed the compiler fixture but failed the existing
`test_typed_namespace_requires_value_evidence` contract. The annotation
`typeof Enabled | undefined` describes a namespace value. Treating it as
an instance removed the valid local call to `Enabled.send`. The revised
walker now accepts only one nominal owner plus optional nullish types.
It leaves type queries to the value resolver.

[Site preservation](preservation-v85.csv) gained six exact Microsoft
TypeScript sites (2,950→2,956/3,066), with no losses or new competing
answers in the eight groups. Total: **45,741/45,890**. The wider
[graph comparison](call-delta-v85.csv) added 19 TypeScript and three
CodeGraph edges, each matching the only compiler expression on its line.
No edge was removed. All 41 changed references preserved their file,
caller, line, relationship kind and method. Nineteen have no new edge:
their declared types include unindexed platform and library APIs. No
rows changed in the depth sample. Repeat `call_delta.py` with formats
84 and 85 using both `--preservation` and `--spans` separately. Local
evidence: `.build/lazy-typed85/`. No timing conclusion.

## Instance fields on factory results

Formats 85 → 86, macOS ARM64. TypeScript 5.9.3 selects three
`Catalog.lookup` calls through a constructor parameter property in the
[fixture](../tests/call_targets.py). Format 85 retained the three
`fetch` calls but missed every lookup. Format 86 matches all six calls.
[Retargeting tests](../tests/test_contracts.py) follow an imported field
type across two modules, remove it and restore it. Sync matches a clean
index after each change. Ordinary parameters, static members, generic
shadows, overloads and conflicting owners produce no new target.

[Preservation by identity](preservation-v86.csv): Microsoft TypeScript
2,956 → 2,958/3,066, total **45,743/45,890**. No previously exact
site was lost or gained a competing answer. The wider
[graph comparison](call-delta-v86.csv) added six direct calls in
`src/server/scriptVersionCache.ts`. On lines 343 and 344 there is just
one expression. On 330, 334, 338 and 370 the compiler selects both
`_getSnapshot` and the outer method on its `index` field. The latter four
are not four additional single-expression control answers.

No edge was removed. Two reference changes in CodeGraph's
`src/db/queries.ts` (2474, 5150) concern `includes` on a string, not a
project method. Neither created an edge. Excalidraw and the language
sample were unchanged. Repeat `call_delta.py` with `--preservation` and
`--spans` separately on these two formats. Local evidence:
`.build/field86/rc/`. [Decision](../docs/adr/117.md).
