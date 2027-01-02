# Language depth: all 35 CodeGraph rows

**Not at parity.** All three engines found all 211 paths. Graphs differ in 32 of 35 languages, and a simple successful call is a poor predictor of dispatch accuracy. This is a development audit, not a held-out evaluation or performance comparison.

Run after [building both references](LOOKUPS.md) and `make test`:

```sh
python3 benchmarks/language_depth.py --node "$NODE24"
python3 benchmarks/language_links.py --node "$NODE24" --diagnose
python3 benchmarks/dispatch_sites.py --node "$NODE24" --diagnose
```

All inputs live in disposable copies. No downloaded project is run. Read the CSV values: successful execution means the audit ran, not that parity passed.

[Latest matrix (v147)](#cpp-constructor-bodies) · [Depth review (v110)](#pascal-explicit-calls) · [Diagnostics and review (v56)](#rust-site-review-v56) · [Dispatch (v39)](#typed-dispatch-v39) · [Graph and diagnostics (v41)](#local-relationships-v41)

## Three different questions

1. **Do the graphs agree?** [v36](depth-v36.csv) → [v37](depth-v37.csv). The [README at the development pin](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/README.md#supported-languages) determines the rows. The [runner](language_depth.py) uses 202 pinned upstream files plus nine supplements for missing extensions and a plain C header. There are 60 distinct documented extensions and 62 route groups, counting C, C++ and Objective-C headers separately. The C++ header is content-detected. An unknown header or undocumented selection rule needs review. Compare each pin separately. Declarations include identity, kind, name, qualified name, path and start/end lines and start column. Edges are distinct directed IDs and kind, grouped by source. Fold callback calls into calls. Repeated sites and edge metadata are not compared. A changed declaration ID can change every incident edge.
2. **Can each language resolve a simple relationship?** [v36](links-v36.csv) → [v37](links-v37.csv). [One authored example per row](language_links.py) includes an unused alternative. Check both endpoints and the exact local neighbor set for that relationship, including the outer Nix application. Liquid rendering and Terraform variable use are references, not function calls. These two conventions were checked against raw graphs before rescoring both versions. Bloodgraph went from 27/35 to 35/35. Each pin scored 33/35, missing the Razor and VB cases. No compiler validation of the whole suite. For example, the Objective-C case is a C function in a .m file, not message dispatch.
3. **Which declaration does a harder call reach?** [18 authored probes](dispatch_sites.py) across nine languages compare target declaration lines on selected source lines, with a negative control for a shadowed callback. The ArkUI check requires an instantiation to the decorated child struct, not an ordinary call. [Results](dispatch-v37.csv): v37 **3/18**, each pin **15/18**. The three v37 positives are direct Ruby, direct Dart and explicit Pascal calls. Neither peer got the two Ruby mixin targets or the requested concrete Rust trait implementation. A link to the trait contract can still be useful, but is not that body. These deliberately difficult probes do not estimate population accuracy.

## Graph results, v37

| Metric | Shared with release / dev | Only Bloodgraph vs release / dev | Only release / dev |
|---|---:|---:|---:|
| Files | 211 / 211 | 0 / 0 | 0 / 0 |
| Declaration tuples | 4,789 / 4,796 | 22 / 15 | 11 / 3 |
| Containment | 4,644 / 4,648 | 17 / 13 | 6 / 1 |
| Calls | 241 / 241 | 58 / 58 | 339 / 338 |
| Other relationships | 118 / 118 | 3 / 3 | 752 / 752 |

Calls differ in 29 languages, other relationships in 30. Only CUDA, Liquid, Metal and Nix have no observed difference across these columns; Liquid and Metal have no call pairs in this fixture set. Bloodgraph reported diagnostics on 17 files, each reference on four. Some inputs are deliberately broken, but the added Delphi package also produced no useful declaration. Do not equate discovery with a successful parse. All three builds share some kernel logic.

v37 adds 19 shared call pairs and two shared non-call relationships without removing a previous pair. Reviewing newly added sites exposed incorrect recursion through super, chained receivers and Scala constructor delegation in an intermediate build. Require the original call spelling at its UTF-16 column. VB recovery is limited to a malformed array-type suffix that swallowed an empty-argument Return invocation. The earlier TypeScript and JavaScript controls did not change. No timing conclusion follows.

## What to address first

- **Dart** (54 dev-only calls, 234 other dev-only links): [library privacy](https://dart.dev/language/libraries), parts and import visibility before global lookup. Compare [CodeGraph's local scope check](https://github.com/colbymchenry/codegraph/blob/84428f98/src/resolution/dart-local-scope.ts). The callback and member probes both misdirect to the top-level function.
- **Pascal** (49 dev-only calls): [distinguish read, call and method-pointer contexts](https://github.com/colbymchenry/codegraph/blob/84428f98/src/resolution/pascal-scope.ts). Do not turn every bare reference into a call. **ArkTS** (30): distinguish component construction, event wiring and ordinary calls.
- **Ruby**: [prepend before class, include before parent](https://github.com/ruby/ruby/blob/7b4ea5bb73df1524444f2f61ab5d32e30e94b6f2/doc/syntax/calling_methods.rdoc#L348-L369). Local Ruby 2.6.10 confirmed the four owners. **Rust**: [receiver adjustment and in-scope trait candidates](https://github.com/rust-lang/rust/blob/4fe83d837d4fb63f0c49e9bf5c74ea07cb8ced25/compiler/rustc_hir_typeck/src/method/probe.rs#L580-L600). Rust 1.101 MIR distinguished inherent, boxed and explicit trait calls. Keep generic obligations separate. Blood is additional to the 35: the [v0.0.28 resolver](https://github.com/anomalyco/blood/blob/c3b7430d145ebedb7248e0b92a86780d14c8c211/compiler/resolve/call.blood#L669-L692) defers ambiguous member meaning to type checking. Keep [compiler controls](LANGUAGES.md) separate.
- **Terraform** (41 other dev-only links): enforce [directory scope](https://developer.hashicorp.com/terraform/language/files). Child input/output wiring and ancestor tfvars remain separate work. **Erlang**: preserve [arity](https://www.erlang.org/doc/system/ref_man_functions.html) when extending local lookup to imports. **Liquid**: literal root snippet references do not establish dynamic theme resolution.
- For each remaining language, qualify cross-file navigation, name collisions, malformed input, incremental edits, vendor paths and framework behavior separately on new projects. Measure precision, recall and costs only on equivalent source coverage. Preserve disagreements until independently adjudicated.

## Receiver follow-up, v38

[Dispatch](dispatch-v38.csv) · [Graph comparison](depth-v38.csv) · [Scope and edit tests](../tests/test_routes.py)

| Target group | v37 | v38 | Each peer |
|---|---:|---:|---:|
| Ruby | 1/4 | 4/4 | 2/4 |
| Dart | 1/3 | 3/3 | 3/3 |
| Pascal | 1/2 | 2/2 | 2/2 |
| Python | 0/1 | 1/1 | 1/1 |
| Swift | 0/1 | 1/1 | 1/1 |
| ArkTS | 0/1 | 1/1 | 1/1 |
| Rust | 0/3 | 0/3 | 2/3 |
| Go | 0/1 | 0/1 | 1/1 |
| Java | 0/2 | 0/2 | 2/2 |

The development score rose to **12/18 vs 15/18**. No previously exact probe regressed. The 35 simple results were byte-identical to [v37](links-v37.csv). The 211-file comparison gained four shared call pairs and one shared instantiation. The release still has 335 unshared call pairs, the development build 334; Bloodgraph has 58 vs each. There are also 751 other relationships unique to each peer comparison. These differences need adjudication, not automatic copying.

- Ruby searches single-file prepends, the owner, includes and the superclass in order. Unsupported mixins block inference. Reopened classes, dynamic dispatch and refinements are not qualified.
- A [Dart invocation](https://github.com/dart-lang/sdk/blob/2f5a888a5e6a7316074416822a9584d54e3f5ab5/pkg/analyzer/lib/src/dart/resolver/method_invocation_resolver.dart#L749-L792) can resolve to a callback rather than a top-level function. The pinned extractor places an argument selector at the parenthesis. Check scope at that position. An intermediate implementation misread a type and an initializer as parameter names and lost two valid sites. Both are restored.
- Explicit self calls in Python and Swift no longer also resolve to top-level namesakes. The Pascal rule handles a result assignment between matching scalar functions. ArkTS requires a local decorated child and a decorated owner building it. Neither rule attempts general inter-file inference.

Next compare Go's [receiver search by embedding depth](https://github.com/golang/go/blob/6e676ab2b809d46623acb5988248d95d1eb7939c/src/go/types/lookup.go#L145-L196), Java's [applicability and specificity rules](https://github.com/openjdk/jdk/blob/890adb6410dab4606a4f26a942aed02fb2f55387/src/jdk.compiler/share/classes/com/sun/tools/javac/comp/Resolve.java#L1564-L1654) and Rust's ordered receiver adjustments. Use same-name distractors and both unambiguous and ambiguous cases. Add new unseen projects before treating any result as qualification.

### Reproduce the source review

`python3 benchmarks/language_sources.py --fetch` downloads 16 pinned compiler, runtime and specification files into the ignored build directory and verifies their [SHA-256 digests](language-sources.tsv). Omit `--fetch` to check the cache offline. These are selected primary texts, not a compiler installation. The public source pins are study versions, not a claim that every tool on the host was built at those revisions. The installed product does not load them.

## Typed dispatch (v39)

[Six additional exact answers](dispatch-v39.csv) bring the selected controls to **18/18** vs **15/18** for each pin. Rust gained three, Java two and Go one. No selected answer was lost. The [35 simple controls](links-v37.csv) and [211-file comparison](depth-v38.csv) were byte-identical to v38. The 31 differing language rows still need review.

Run `python3 benchmarks/dispatch_compilers.py` with rustc, Go and a JDK (set JAVA_HOME for an unlinked JDK). It compiles only our three small fixtures in temporary output directories. Rust MIR distinguishes inherent calls from the explicit trait implementation and a generic contract. Java bytecode selects the int and String descriptors. Go assembly names the receiver with inlining disabled. Tested with rustc 1.101.0, Go 1.27.5 and javac 27.0.1.1. An unknown output format is a failed check, not a pass.

These are compiler checks of existing labels, not unseen examples. [Additional tests](../tests/test_typed_dispatch.py) cover reversed declarations, ambiguous methods, masked receivers, and edits compared with rebuilds. The [implementation limits](../docs/adr/050.md) matter: these checks cannot certify arbitrary type inference.

## Local relationships (v41)

[Full matrix](depth-v41.csv) · [Warned files](diagnostics-v41.csv) · [Regression tests](../tests/test_heritage.py)

Two rules recovered **134 previously unshared pairs per reference** without removing an existing pair or introducing a new disagreement. The first binds explicit base and interface declarations in the same file and lexical owner. For colon-style headers, the target kind distinguishes a superclass from an interface. The second matches Go and Dart type identifiers by exact source position to a local declaration. It rejects qualified imports and conservatively masks type parameters. The first Dart attempt misidentified an anonymous extension on Map as a declaration of Map. Requiring declaration syntax removed both false targets.

The gains comprise 24 extends, 20 implements, 66 Dart references and 24 Go references. These are directed pairs, not calls or independent correctness labels. A Dart mixin can supply an interface; its implements edge does not identify a runtime method. Go embedding is not treated as inheritance.

| Unshared pairs | Same file | Other file, same language | Other language | Total |
|---|---:|---:|---:|---:|
| Release calls | 246 | 63 | 26 | 335 |
| Development calls | 245 | 63 | 26 | 334 |
| Bloodgraph calls vs each | 58 | 0 | 0 | 58 |
| Other, each pin | 489 | 97 | 31 | 617 |
| Other, Bloodgraph vs each | 3 | 0 | 0 | 3 |

All missing calls and other pairs have both endpoint IDs in the opposing graph. The 617 comprise 430 references, 130 instantiations, 21 imports, 20 extends, 12 implements and four decorators. Containment and declaration differences are separate. **31/35 language rows still differ.** Emit the worklist and the warning comparison with:

```sh
python3 benchmarks/language_depth.py --node "$NODE24" --differences
python3 benchmarks/language_depth.py --node "$NODE24" --diagnostics
```

The worklist gives each unshared relation, direction, file pair, declaration positions, IDs and missing endpoints. File and language boundaries are review categories, not automatic exceptions. For example, both pins linked a ColdFusion call in `broken-template.cfm:2` to a Liquid section in `torture.liquid:12`. The inputs show a name collision, not a bridge between those languages. Both pins also selected a Scala helper for Kotlin's `broken-wide.kt:9` despite the local declaration on line 12. Do not copy these edges to improve overlap.

### Recovery review

All 17 warned files matched both pins on the measured declaration tuples. Four had warnings in both pins too: the Erlang app, the ColdFusion template, Visual Basic and the supplemental Delphi package. Only file nodes survived for the app, Visual Basic and package. Those three are not successful extractions. Fourteen files took native Unicode recovery, including Visual Basic. Keep the [recovery warning](../docs/adr/046.md).

Six warned files differed in outgoing pairs. Besides the two collisions above, check the R helper against the loaded environment, the broken C++ call against its enclosing namespace, the Scala helper against the top-level declaration, and the Terraform resource self-reference against the output expression. Matching declarations alone does not establish correct recovery.

## Six foreign-name collisions (v43)

[Results by engine](cross-v43.csv) · [Experiment](cross_language.py) · [Runtime](https://github.com/RobLe3/bloodgraph/tree/ff90e3c)

All three engines indexed the same 211 paths in six separate copies each. In each of five variants only one foreign name changed. Pascal needed the same change in its declaration and implementation. Every reported endpoint still had to exist. The local ColdFusion call from the file to `pageHelper` had to survive every run. Compare declaration anchors and direction, not just names. Run `python3 benchmarks/cross_language.py --node "$NODE24"`.

| Unchanged source | Foreign declaration changed |
|---|---|
| CFML conditional and Solidity transfer | Terraform local `cond` |
| ColdFusion template | Liquid section `header` |
| Swift string method | Liquid capture `trimmed` |
| Kotlin method `ok` | Scala method `helper` |
| TSX decorator | Pascal function `Get` |

Both pins emitted all six foreign calls before renaming and none afterward. Bloodgraph emitted none in either condition. In the broken Kotlin fixture, both pins also **switched to the local helper** when only the Scala method changed. Bloodgraph kept the Kotlin target before and after. No project configuration or source in these isolated fixtures connects these declarations. Treat the six foreign calls per pin as name collisions, not calls to copy. Several sources are deliberately malformed: this describes recovery on these inputs, not every-language compiler behavior.

The unchanged [v41 matrix](depth-v41.csv) reproduced at ff90e3c. Keep the original counts. Of 26 cross-language reference-only calls per pin, 20 were outside this experiment. No blanket exception for cross-language edges. The other discrepancies, including 31 cross-language non-call pairs per pin, still need review.

## All 26 cross-language calls (v46)

[78 observations](cross-v46.csv) · [Experiment](cross_language.py) · [Runtime f63981d](https://github.com/RobLe3/bloodgraph/tree/f63981d)

Run `python3 benchmarks/cross_language.py --node "$NODE24" --all`. Before perturbing anything, compare the proposed cases with the cross-language call differences computed from three fresh indexes. Fail if either pin has a different inventory, an endpoint is missing or a caller cannot be identified. Reindex 17 copies per engine, each changing one target name without touching the caller. Check all 211 paths, the caller identity, the renamed declaration and a local ColdFusion call on every run. The original six cases reproduce.

On both pins, **26/26 links disappeared** when the target was renamed. Bloodgraph had none before or after. The affected caller gained a different endpoint in three cases per pin:

| Caller | Original target | New target |
|---|---|---|
| Kotlin method | Scala helper | Local Kotlin helper |
| Svelte component | ArkTS select | Vue select |
| TSX file | Flow render | ArkTS render |

No other outgoing call disappeared from the probed callers. These are endpoint changes, not predictions of execution. A genuine imported function can also cease to resolve after a rename. Check the source before deciding which links should exist.

For example, the Svelte file imports `format` from `$lib/utils`, not the Vue component. The Vue setup imports `useStore` from `@/stores/main`, not the TSX fixture. The C++ expression takes the address of `helper<int>`; the Objective-C declaration is a non-template C function. In contrast, the Scala and Kotlin files share the package name `com.example.torture` and both mention `Registry`. Neither the perturbation nor the shared spelling proves that the two Scala calls can invoke that Kotlin method. A mixed-language build and type check remain necessary.

Keep all 26 in the raw difference counts. This experiment covers the cross-language **calls**, not the 31 cross-language non-call pairs, and does not settle every call's correctness. Several inputs are malformed. Do not copy the peers' fallback choices or block all mixed-language links.

## Syntax recovery at 96ce6f2

[All 51 observations](recovery-v47.csv) · [Experiment](diagnostic_recovery.py). Run `python3 benchmarks/diagnostic_recovery.py --node "$NODE24"` after preparing the two pins. A successful exit checks manifests and both sync comparisons. Read the actual warning and declaration counts separately.

All 211 files remained visible. In separate clean copies the runner made targeted syntax edits to the 16 broken examples while preserving non-ASCII text. For the seventeenth input, it substituted a Pascal program for a Delphi package at the same path. It then restored the original bytes and reapplied the edits in a separate Bloodgraph workspace. After each explicit sync, all seven stored graph tables matched a fresh build of that state, including duplicate rows.

| Inputs | Bloodgraph warnings before → after | Each CodeGraph pin |
|---|---:|---:|
| Malformed Erlang app, CFML template and VB | 3 → 0 | 3 → 0 |
| Malformed R, C++, C#, Dart, Kotlin, Lua, Luau, PHP, Ruby, Rust, Scala, Swift and Terraform | 13 → 0 | 0 → 0 |
| Delphi package → Pascal program control | 1 → 0 | 1 → 0 |

All engines recovered two more non-file declarations each in R and Ruby, one in Terraform and three in VB. A missing warning is not evidence that recovery was complete. The [native adapter](../native/src/extract.rs) marks Unicode fallback explicitly. Treat the extra warnings as a reporting difference on malformed input, not a reason to suppress them. The Erlang app had no non-file declarations in either condition. This experiment checks syntax response, not type correctness or every call relationship.

The package case is different. [Embarcadero's package syntax](https://docwiki.embarcadero.com/RADStudio/Florence/en/Packages_%28Delphi%29) allows a package with a contains clause and no requires clause. The pinned Pascal grammar and walker handle programs but do not expose this package declaration. All engines produced zero non-file declarations for it and one for the substitute program. **Unsupported construct**, not a malformed fixture or a fixed package. The substitution is only a positive control for routing. No Delphi compiler ran.

## Delphi packages and relationship review v48

[Updated matrix](depth-v48.csv) · [Repair replay](recovery-v48.csv) · [Decision](../docs/adr/060.md). Only the Delphi package row changed from v47. Bloodgraph now records one module and its containment in the actual package file. Both pins still omit it. The program control still works. The warning count fell from 17 to 16, all on deliberately broken inputs. All seven tables matched clean rebuilds after both batches of edits. The other 16 syntax edits still cleared the corresponding Bloodgraph warnings. This tests the supported subset, not arbitrary Delphi projects.

Use this worklist after building the references:

```sh
python3 benchmarks/language_depth.py --node "$NODE24" --differences > .build/relationships.csv
python3 benchmarks/depth_review.py .build/relationships.csv --strict > .build/review.csv
```

**Strict review fails.** The [reviewer](depth_review.py) checks the inventory against the matrix by route, reference, direction and relationship group. It refuses duplicate decisions, stale endpoint identities and missing evidence. The [case notes](depth-reviews.csv) apply separately to each reference. Keep unresolved evidence visible. Do not remove differences from the graph comparison after reviewing them.

| Pin | Raw relationships | CodeGraph defect | Unsupported construct | Unresolved evidence |
|---|---:|---:|---:|---:|
| Release | 1,037 | 15 | 1 | 1,021 |
| Development | 1,027 | 15 | 1 | 1,011 |

These are directed endpoint pairs, including containment, not unique questions or counts of broken features. The initial review covers the six previously checked name collisions per pin, two ArkTS constructions and two Flow links that contradict explicit module paths, five Swift constructions attributed to an unrelated Dart class, and the Delphi package omission. The Swift fixtures have no Dart bridge. The named Dart constructor parameter is required, while the Swift calls supply no arguments. These are judgments on isolated fixture graphs, not claims about projects with configured bridges. No other relationships have been cleared. The absence of adjudicated Bloodgraph defects in this first selection is not evidence that the remaining cases favor Bloodgraph.

## Ruby quoted appends

[Before](ruby-appends-v48.csv) · [After](ruby-appends-v49.csv) · [Decision](../docs/adr/064.md)

The [development probe](ruby_appends.py) sends only its own examples to Ruby 2.6.10's Ripper parser, never to an evaluator. It checks which lines are heredocs, method names and start lines, and the complete ordered list of call names, enclosing methods and lines, including duplicates. A diagnostic prevents an exact result. Run after preparing both pins:

```sh
python3 benchmarks/ruby_appends.py --node "$NODE24" --bin-dir dist --strict
python3 tests/test_ruby_appends.py
```

| Reader | LF | CRLF | Files with diagnostics |
|---|---:|---:|---:|
| Bloodgraph v48 | 3/9 | 3/9 | 2 |
| CodeGraph 1.6.7 | 3/9 | 3/9 | 0 |
| CodeGraph development 84428f98 | 3/9 | 3/9 | 0 |
| Bloodgraph v49 | 9/9 | 9/9 | 0 |

All three original readers retained a spaced shift and both true heredocs. They lost methods around unspaced single and double quotes, two appends, a tab, Unicode interpolation and a mixed append plus real heredoc. The new upstream reader alone stayed at 6/18. A first local retry recovered 16/18 but also tried to rewrite the real command in both mixed examples. Leaving a first mention alone fixed those two failures. The separate sync test alternates forms and compares seven tables after rebuilding. A malformed input checks that a same-named local in another method cannot expose a fake method inside literal text.

This is evidence for syntactic ownership, not actual runtime dispatch or independent release qualification. It does not cover every Ruby binding, embedded program or malformed heredoc. These extra files do not change the frozen language inventory.

## Rust site review v56

[Matrix](depth-v56.csv) · [Endpoint decisions](depth-reviews.csv) · [Decision](../docs/adr/072.md)

On the same 211 inputs only Rust changed. Against each reference the four Rust files gained **two shared calls** (15 → 17) and **20 shared non-call, non-containment pairs** (15 → 35). No shared declaration or containment count changed. Remaining Rust differences fell from 37 to 19 per pin. That is a comparison of endpoint sets, not evidence that every additional edge is correct.

The [Rust compiler check](../tests/rust_compiler.py) now distinguishes a function passed by value from a call to it. It checks parameter and return types, two aggregate constructions and a parameter hiding a function. Rustc compiles only the dependency-free control, not the damaged upstream samples. Reproduce with `python3 tests/rust_compiler.py --node "$NODE24"` and the [worklist commands](#delphi-packages-and-relationship-review-v48). The review tool now defaults to the v56 matrix.

For each pin:

- Six method-to-contract links correspond to six links in the other direction. The pin uses call edges to navigate to implementations. None of the three trait signatures has a body. These twelve differences do not describe twelve runtime calls. The implementation and contract endpoints remain distinct.
- Two differences locate the same reference to `handler` at file scope or at its static initializer `CB`. Bloodgraph uses the latter.
- Three unsupported sites remain release work: a value passed inside a local expression macro, a route macro token and an incomplete struct literal.
- Two sites still lack decisive evidence in `broken-shapes.rs`: the receiver in `s.inner.store().put(...)` has no verified type and the unclosed call before `Mode::C { x }` obscures a possible match arm. Do not infer either target from spelling alone.

| Pin | Raw pairs | CodeGraph defect | Semantic difference | Unsupported | Unresolved |
|---|---:|---:|---:|---:|---:|
| Release | 1,019 | 15 | 14 | 4 | 986 |
| Development | 1,009 | 15 | 14 | 4 | 976 |

Strict review still fails. No Bloodgraph defect has yet been classified in the remaining ledger. That is not evidence that none exists. The 16 diagnostics and 31 differing language groups remain. The 35 basic, 18 advanced and 18 Ruby controls matched the preceding results.

## Format 60 regression controls

The format-60 depth matrix was byte-identical to [v56](depth-v56.csv). The strict ledger still failed with 986 unresolved release rows and 976 development rows, 31 differing language groups and 16 candidate diagnostics. The earlier 1,021/1,011 counts predate the Rust review.

The [basic fixture](links-v60.csv) scored 35/35 against 33/35 on each reference. [Advanced dispatch](dispatch-v60.csv) scored 18/18 against 15/18. The [Ruby append fixture](ruby-appends-v60.csv) scored 18/18 against 6/18. These are narrow correctness checks. They do not adjudicate the existing graph ledger, certify language depth or count Blood among the 35 README routes.

Use the pinned CodeGraph source, isolated launcher and development distribution described above. Run `language_links.py`, `dispatch_sites.py` and `ruby_appends.py --strict` from this directory, each with `--node "$NODE24" --oracle "$DEV" --bin-dir "$BIN"`. The [edit report](EDITS.md#standard-replay-on-format-60) identifies the worker. Compare the exact column for each engine; a successful process exit alone is insufficient.

### Ruby block parameter, development control

A new case motivated by [upstream #4060](https://github.com/colbymchenry/codegraph/pull/4060), separate from the depth ledger and retired holdouts. In a class with a method named `route`, put the following inside another method:

```ruby
route
queue.each do |route|
  route
  route()
  self.route
end
route
```

On macOS ARM64, Ruby Ripper classified the first bare identifier inside the block as a variable read. The format-61 declaration-only worker reported all five occurrences as calls to the method. The pinned extractor's bare-identifier check recognizes a statement position without checking block parameters. Keep the four genuine calls, including both explicit forms. This is a new false positive, not evidence that the earlier 18 control scores changed.

### Ruby block controls on format 62

[Format 61](ruby-blocks-v61.csv) and both pinned CodeGraph builds recorded 81 calls where Ruby Ripper found 48 calls and 33 parameter reads. [Format 62](ruby-blocks-v62.csv) retained exactly the 48 call sites and dropped the 33 reads. All nine fixtures matched by line, target file and multiplicity. These are development controls, not a held-out accuracy estimate. Brace blocks here use a conditional body, not every possible bare brace statement.

The first draft inspected the peers' unresolved references. It found zero because resolved calls need not remain there. That comparison was invalid and is excluded. The [corrected harness](ruby_blocks.py) reads actual method edges for every engine and also checks Bloodgraph's raw references. Reproduce in a disposable environment with both pinned builds and the isolated release CLI on PATH: `python3 -B benchmarks/ruby_blocks.py --node NODE24 --oracle DEV --bin-dir BUILD/dist --strict`. Ripper parses authored fixtures without executing them. Use `ruby_appends.py` with the same flags for the separate 18 controls.

The append replay was byte-identical to [the previous report](ruby-appends-v60.csv), 18/18. The four graph comparisons against 15466d2 were unchanged, including 16 diagnostics. These new fixtures do not retire any of the 986/976 unresolved ledger entries.

## Dart construction sites on format 64

On macOS ARM64, worker SHA-256 `6579b26ba4eba387b73b091b7775571b33876cbfebfa3eaa6decb526e63c4ffa`. [Matrix](depth-v64.csv) · [Dart sites](dart-sites-v64.csv) · [Decisions](depth-reviews.csv) · [ADR 090](../docs/adr/090.md).

The format-63 matrix matched v56 byte for byte. At `TortureMini.dart:22–23`, Bloodgraph recorded the implicit call but missed the explicit construction. The new [fixture](../tests/test_routes.py) went from 0/5 to 5/5 explicit sites. It checks same-line repetitions, UTF-16 columns, ambiguous and foreign classes, named and prefixed constructors, removal, restoration and rebuilds.

The first fix added seven occurrences for five expressions. At `TortureDoubleWalk.dart:15`, the walker visited the nested constructor twice inside the local function and once under its host. The two pins also include the host. A second fixture reproduced three edges instead of one. Rejecting that build cost one apparently shared endpoint but restored the correct inner owner. Final additions: that local function, the method on line 28, `TortureMini.dart:23`, `TortureReadsTypes.dart:121` and `torture.dart:75`. All previous class-use occurrences remained. Shared non-call, non-containment Dart pairs rose 96 → 101 against each pin. No other matrix rows changed.

Separately, 21 implicit construction expressions on 20 caller/class pairs have the same endpoints, lines and counts but different labels: Bloodgraph reports calls, the pins report instantiations. Two pairs now also have a shared explicit construction, so there are 20 candidate-only and 18 reference-only rows per pin. Reviewed these 38 differences as representation, **not** feature parity or 38 fixed calls. A client asking only for instantiations still sees less. Excluded the ambiguous concise-constructor sample and the non-const Holder used with const. This is a source and graph audit; no Dart compiler ran.

| Pin | Raw pairs | CodeGraph defect | Semantic difference | Unsupported | Unresolved |
|---|---:|---:|---:|---:|---:|
| Release | 1,014 | 15 | 52 | 4 | 943 |
| Development | 1,004 | 15 | 52 | 4 | 933 |

Strict review still fails; 31 differing language groups and 16 diagnostics remain. Basic 35/35, advanced 18/18 and Ruby 18/18 results matched the prior CSVs byte for byte. Follow the [worklist procedure](#delphi-packages-and-relationship-review-v48) with the matching build and both pins. Run the same language-depth command with `--dart-sites` instead of `--differences` and compare to the site CSV. Run `python3 -B -m unittest test_depth_review test_language_depth` in this directory. The reviewer now defaults to v64. Use the v56 matrix and its matching historical ledger for earlier inventories.

## Python review v69

The 124 comparison rows matched [v64](depth-v64.csv) byte for byte. The five Python fixture files do not exercise the separate [1,000-file import gate](PYTHON.md). Across 35 families, 31 still differ and 16 inputs have recorded Bloodgraph diagnostics. Two malformed Python files had none; see PY-PARSE.

Before review the 2,018 endpoint differences included 943 unresolved vs release and 933 vs development. [Seven decisions per pin](depth-reviews.csv) identify four missing Bloodgraph references, one unsupported cross-file guess by CodeGraph and two representations of one constructor. **Strict review fails** with 936 and 926 unresolved, respectively. Neither the four confirmed defects per pin nor previously unsupported constructs are waived.

## Python references and recovery v70

[Matrix](depth-v70.csv) · [Repair replay](recovery-v70.csv) · [Resolved endpoints](python-resolved-v70.csv) · [Test details](PYTHON.md#value-references-and-syntax-recovery)

Four references per pin moved from reference-only to shared. No other
relationship changed. The 2,010 remaining differences still include 936
unresolved vs release and 926 vs development. Strict review fails.
The 31 differing families did not change. The diagnostic count rose from
16 to 19: all three additional inputs are syntactically invalid Python,
including an unrendered template. The recovery audit cleared all 19
warnings after edits. Its Delphi program substitution is an additional
route control, not a twentieth warning or proof of general package support.

## Rust and Ruby review

The format-86 replay used both pinned builds on 211 disposable inputs.
All 124 rows match [v70](depth-v70.csv), including 19 files with
diagnostics and 31 differing families. The default review matrix now
matches that inventory. Strict review rejects unresolved evidence,
confirmed Bloodgraph defects and unsupported constructs. Recording a
defect is not a fix. Blood needs its own compiler-backed verification
outside these 35 CodeGraph families.

[Endpoint decisions](depth-reviews.csv) account for four more differences
per pin. Both pins link `chains` to `Store::put` at broken-shapes.rs:84
despite the missing `inner` field. At line 43 they link a pattern to a
construction. In the [reduced compiler control](../tests/rust_compiler.py)
rustc rejects the missing field with E0609. The corrected receiver selects
`Channel::put`. MIR distinguishes a discriminant read from constructing
the record. These controls do not imply the malformed upstream file
compiles.

Both pins also expose two genuine Bloodgraph omissions in Ruby: the
scoped superclass at torture.rb:45 and the class reference at
broken-shapes.rb:59. The other five Ruby differences per pin still need
review. See [RB-SCOPED](../docs/BLOCKERS.md#rb-scoped--29--missing-scoped-class-relationships).

| Pin | Bloodgraph defect | CodeGraph defect | Semantic difference | Unsupported | Unresolved |
|---|---:|---:|---:|---:|---:|
| Release | 2 | 18 | 54 | 4 | 932 |
| Development | 2 | 18 | 54 | 4 | 922 |

Strict review fails. The raw inventory remains 2,010 differences across
both pins. Local inputs, engine identities and actual use lines:
`.build/depth86/`. The difference CSV's source line identifies the
caller declaration, not necessarily the expression.

### Rust record variants on format 87

Format 86 missed the positive constructor. The first fix introduced a
false edge in a disabled function. The revised [rule](../docs/adr/118.md)
passed the construction, pattern and disabled-function controls.
The edit fixture retained two identical uses on one line, retargeted
both to another enum and matched clean rebuilds. The separate typed
method chain remains unresolved. Run `python3 tests/rust_compiler.py`
and `python3 tests/test_contracts.py -k test_rust_variant` after building.

Both pins produced the same matrix and exact difference inventory on
formats 86 and 87. The direct Rust control covers a case that this
211-file inventory missed. Neither the new constructor nor the two
reference errors establish general Rust parity.

## Ruby class resolution

[Matrix](depth-v88.csv) · [Recovered identities](ruby-resolved-v88.csv)
· [Decision](../docs/adr/119.md)

On macOS ARM64, formats 87 → 88, Ripper confirmed three relationships
in a valid synthetic source. Bloodgraph went from 0/3 to 3/3. It links
a qualified superclass, a nested class reference and a zero-argument
singleton call despite a same-named class in another module. Ripper
inspects syntax without loading the file. Repeat after building:

```sh
python3 benchmarks/ruby_classes.py --bin-dir dist
python3 benchmarks/ruby_relative.py --bin-dir dist
python3 tests/test_contracts.py -k test_ruby
```

The first attempt rejected a valid singleton next to a second singleton
block. It also linked a class reopened under an absolute path until
the lookup considered both spellings. Additional negative controls caught
stale links after a separate file reassigned a constant, removed it or
changed method visibility. Recheck all 19 scope and mutation states,
including restoration, against clean rebuilds.

The pinned comparison independently gained three relationships per
reference: the superclass, the class reference and `Charge.build` at
broken-shapes.rb:59. No other language row changed. The downstream
`call` remains unproven. Four Ruby differences remain per pin, down
from seven. The raw inventory fell from 2,010 to 2,004. Strict review
still fails: 931 unresolved vs release, 921 vs development, and four
unsupported constructs per pin. The matrix at that checkpoint was v88. Use the
prior checkout for historical decisions. Local evidence: `.build/ruby88/`.

## Rust field dispatch

[Per-case results](rust-fields-v89.csv) · [Executable comparison](rust_fields.py)
· [Decision](../docs/adr/120.md)

On macOS ARM64, rustc 1.101.0, three small source variants each contain
two calls to a field's method and two calls on its result. Compare
caller-qualified destinations with multiplicity, not elapsed time. The
first variant returns `Cursor`; the second returns `Editor`. The third
adds an implementation of `Focus` with a shared default method competing
with an inherent mutable method.

| Build | Matched / expected | Missing | Extra |
|---|---:|---:|---:|
| Bloodgraph 88 | 0/12 | 12 | 0 |
| Bloodgraph 89 | 12/12 | 0 | 0 |
| CodeGraph release | 10/12 | 2 | 2 |
| CodeGraph development | 10/12 | 2 | 2 |

Both references correctly followed the changed return type. In the
last variant they chose `Cursor::activate` twice, whereas MIR selected
the default body of `Focus::activate`. The [Rust Reference](https://doc.rust-lang.org/reference/expressions/method-call-expr.html)
explains why the shared receiver comes before a mutable borrow.
This is a three-variant development comparison, not a population score.

The first candidate also linked a disabled crate. The next excluded
those sites but left the two trait calls unresolved. The revised
selector distinguishes overrides from default bodies and rejects
ambiguous peers. The [compiler control](../tests/rust_compiler.py)
checks actual declaration lines for the override. The [edit test](../tests/test_contracts.py)
covers 14 states, including replacement, argument counts, borrowed and
async results, disabled methods and competing traits.

After building, set `BUILDS` to a directory containing the pinned
`release` and `development` Git checkouts with built CLI distributions.
Use Node 24 for the two reference CLIs. No fixture code runs.

```sh
python3 benchmarks/rust_fields.py --bin-dir dist --builds "$BUILDS" --node "$NODE24"
python3 tests/rust_compiler.py
python3 tests/test_contracts.py -k test_rust_field_calls
```

Local raw evidence: `.build/rust89/{before,final,trait}/fields.jsonl`.
The verified build is in `trait`, not the earlier `final` directory.
The 211-input depth matrix and endpoint inventory matched format 88
byte for byte. Neither reference mistake in the malformed Rust fixture
was copied into the graph.

## Swift instance calls

Use checkout 54ea973 for the original v90 commands and ledger.

[Matrix](depth-v90.csv) · [Recovered pairs](swift-resolved-v90.csv) · [Use sites](swift-sites-v90.csv)
· [Executable comparison](swift_instances.py) · [Decision](../docs/adr/121.md)

On macOS ARM64, Apple Swift 6.4.4 type-checked a small fixture without
running it. The comparison keys each call by caller declaration, source
line and target declaration. It keeps two calls on the same line and
counts a repeated compiler dump of an initializer only once.

| Engine | Matched / expected | Missing | Extra |
|---|---:|---:|---:|
| Bloodgraph 89 | 1/6 | 5 | 4 |
| Bloodgraph 90 | 6/6 | 0 | 0 |
| CodeGraph release | 6/6 | 0 | 1 |
| CodeGraph development | 6/6 | 0 | 1 |

Both pins attributed the callback at line 5 to the instance method.
Swift bound it to a parameter. Bloodgraph 89 instead chose the global
function. During development, the first build missed the method in
`let rows = rows(in: 1).map { … }`. Another build lost the shadow check
when the method was removed. The final regression tests vary the
method, local binding, argument labels, closure and extension file.

Run from the built checkout with both pinned reference builds and Node 24:

```sh
python3 benchmarks/swift_instances.py --bin-dir dist --builds "$BUILDS" --node "$NODE24"
python3 tests/test_routes.py -k test_swift
export CODEGRAPH_SRC="$BUILDS/development"
for report in differences swift-sites; do
  python3 benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --bin-dir dist --release-dist "$BUILDS/release/dist" "--$report" > "$report.csv"
done
cmp swift-sites.csv benchmarks/swift-sites-v90.csv
python3 benchmarks/depth_review.py differences.csv --matrix benchmarks/depth-v90.csv --strict
```

The [depth runner](language_depth.py) also retains line numbers and
occurrence counts for Swift. The strict command is expected to
**fail**. In the 211-file matrix, shared Swift call pairs rose from
4 to 11 per pin (eight new occurrences). No other row changed. The raw
two-pin difference count fell from 2,004 to 1,990. Of the 42 remaining
Swift differences per pin, 12 are Bloodgraph defects, 16 are incorrect
reference links, six reflect three constructor-kind differences, one
is unsupported and seven lack sufficient evidence. The seven include
competing Session declarations, a damaged selector and a receiver with
no reliable type. Classification is not a fix. Across all languages,
889 release and 879 development differences remain unexplained, plus
12 known defects and five unsupported relationships on each side.

Local evidence: `.build/swift90/`, candidate `scope`. These checks do
not measure speed, peak memory, or general Swift project resolution.

## Swift values and stored receivers

[Matrix](depth-v91.csv) · [Recovered identities](swift-resolved-v91.csv)
· [Use sites](swift-uses-v91.csv) · [Decision](../docs/adr/122.md)

Apple Swift 6.4.4 on macOS ARM64, 90 → 91. The compiler type-checked
the [fixtures](../tests/fixtures/swift) without running the applications.
Each cell is **matched / expected, extra edges**. Keep the controls
separate. They do not measure performance.

| Control | Bloodgraph 90 | Bloodgraph 91 | CodeGraph release | CodeGraph development |
|---|---:|---:|---:|---:|
| Values, types, construction and calls | 7/22, 0 | 22/22, 0 | 16/22, 4 | 16/22, 4 |
| Implicit instance calls | 6/6, 0 | 6/6, 0 | 6/6, 1 | 6/6, 1 |
| SwiftUI computed property → method | 0/1, 0 | 1/1, 0 | 1/1, 0 | 1/1, 0 |
| Field and alias shadow a global enum | Not compared | 2/2, 0 | 2/2, 0 | 2/2, 0 |

The first control keeps repeated columns and compares calls separately
from function values. Both pins lost five repeated value occurrences and
one nested target. They also linked four shadowed names to free functions.
The first Bloodgraph fix lost the nested method after an unrelated
conditional. Another build got **0/2 with two extras** on the shadow
control. Both arms now prefer the declaring scope. A capture initializer
also exposed a mistake in the test: constructing a local object is valid
even though the property is no longer the receiver.

Repeat with the [Swift harness](swift_instances.py) and both pinned builds:

```sh
export CODEGRAPH_SRC="$BUILDS/development"
for option in --values --shadow; do
  python3 benchmarks/swift_instances.py --bin-dir dist --builds "$BUILDS" --node "$NODE24" "$option"
done
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer python3 benchmarks/swift_instances.py --bin-dir dist --builds "$BUILDS" --node "$NODE24" --stored
python3 tests/test_routes.py -k test_swift
for report in differences swift-uses; do
  python3 benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --bin-dir dist --release-dist "$BUILDS/release/dist" "--$report" > "$report.csv"
done
cmp swift-uses.csv benchmarks/swift-uses-v91.csv
python3 benchmarks/depth_review.py differences.csv --strict
```

The command-line tools lacked the SwiftUI State macro plugin. Changing
the deployment target did not help. Full Xcode succeeded when its
compiler applied its own plugin sandbox. A second outer sandbox prevented
plugin startup. Both graph tools ran separately under the offline profile.
No project plugin or downloaded project code was executed.

In the 211-file comparison, all 12 previously missing pairs per pin
match by directed endpoints, kind, line and multiplicity: nine references,
two calls and one construction. Bloodgraph also records field reads of
`store` at 20 and 39 in TortureWrappedCalls.swift and `rootQueue` at 28 in
torture.swift. The pins omit those two pairs. The raw two-pin inventory
fell from 1,990 to 1,970. Only the Swift rows changed. Its 32 remaining
differences per pin comprise 16 reference defects, eight differences in
representation, one unsupported preview and seven unresolved cases.

The diagnostic count rose from 19 to 20 files. The parser already lost a
protocol suffix in preparse-composition.swift. The additional warning
now makes that visible. **Strict review still fails:** 889/879 unresolved
differences and five unsupported relationships per pin. Raw evidence:
`.build/swift91/member/`; intermediate failures are retained separately.

## Dart library calls

[Matrix](depth-v92.csv) · [Analyzer spans](dart-spans-v92.csv) ·
[Decisions](depth-reviews.csv) · [ADR 123](../docs/adr/123.md)

On macOS ARM64, the [15-file control](../tests/fixtures/dart/imports)
compares all cross-file call occurrences, including two on one line.
The denominator excludes same-file calls and other relationship kinds.

| Engine | Matched | Extra |
|---|---:|---:|
| Bloodgraph 91 | 0/11 | 0 |
| Bloodgraph 92 | 11/11 | 0 |
| CodeGraph release | 4/11 | 8 |
| CodeGraph development | 4/11 | 8 |

The [Dart analyzer](https://dart.dev/get-dart/archive) 3.14.5 rejected
three unavailable functions and one ambiguous import. The harness
changed each of three declaration arities separately and checked the
affected lines and counts. An initial mutation also produced a secondary
error in the ambiguous caller. Exclude that file only for mutations.
All three indexers saw the same original files, including negative cases.
The [library rules](https://dart.dev/language/libraries) distinguish
exports from imports, private names, prefixes and visibility filters.

Use an absolute Dart executable path and the two [pinned builds](LOOKUPS.md):

```sh
python3 benchmarks/dart_imports.py --dart "$DART" --node "$NODE24" --builds "$BUILDS" --bin-dir dist
python3 tests/test_routes.py -k test_dart
```

The broader basic and dispatch controls were also repeated on this
worker: 35/35 and 18/18 versus 33/35 and 15/18 for each pin. Each
engine matched 27/27 module cases on both original and renamed inputs.
Those small controls do not establish full language support.

The edit controls cover 23 import states and four extension states.
The analyzer accepted [extensions.dart](../tests/fixtures/dart/extensions.dart)
without diagnostics. Format 91 and the first import fix treated two
unnamed extensions as local classes and linked a Map construction
to the extension. The revised walker retains all three methods without
creating those two class names or that call.

### Reviewing the pinned Dart differences

The import fix alone did not change the 211-file matrix. The extension
correction removed one wrong call per pin at TortureReadsTypes.dart:68.
Two anonymous owners now differ from the pins, as do the qualified
names of their methods. Eight directed containment differences per pin
record the changed owner IDs, not eight missing members. The raw
two-pin inventory rose from 1,970 to 1,984. Only Dart changed.

To repeat, use a fresh directory for the 21 Dart sources. Set
`CODEGRAPH_SRC` to the development checkout and use the pinned release
CLI on PATH. The analyzer is expected to reject the intentionally
incomplete sources. It never needs a package install.

```sh
export CODEGRAPH_SRC="$BUILDS/development"
python3 benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --release-dist "$BUILDS/release/dist" --dart-uses > uses.csv
python3 benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --release-dist "$BUILDS/release/dist" --differences > diff.csv
mkdir dart-only
git -C "$CODEGRAPH_SRC" archive 84428f9836c126e8fff812c0e4bb592d0bc3f13f '__tests__/fixtures/kernel-parity/*.dart' | tar -xf - -C dart-only --strip-components=3
(cd dart-only && "$DART" analyze --format=machine .) > analyzer.log || test $? = 3
python3 benchmarks/dart_evidence.py dart-only analyzer.log uses.csv diff.csv > spans.csv
cmp spans.csv benchmarks/dart-spans-v92.csv
python3 benchmarks/depth_review.py diff.csv --strict > review.csv
```

The [span check](dart_evidence.py) requires a rejection at every
same-spelling token on every reported line, using UTF-16 columns.
It does not assign verdicts. Of 57 candidates per pin, six had syntax
errors in the source file and stay open. For the other 51, the directives
also provide no path to the specific local destination selected by the
pin. Those 13 calls, ten constructions and 28 references are incorrect
on this manifest. Missing packages alone would not prove this. This
says nothing about which external declarations a complete project uses.

For the local call in TortureInitializers.dart:18, adding a required
argument to the local declaration on line 15 produced one new arity
error there. Changing the other declaration selected by both pins at
TortureAnnotatedComments.dart:173 affected only line 174 of that file.
The ledger counts the right and wrong destinations separately.

Strict review **still fails**: 835 release and 825 development differences
lack evidence, including 132 Dart differences per pin. Five unsupported
relationships per pin remain. Local measurements, failed trials and
binary identities: `.build/dart92/`, final worker under `extension/`.
No speed, memory or language-wide parity claim follows from these checks.

## Pascal unit visibility

[Matrix](depth-v93.csv) · [Sites](pascal-uses-v93.csv) ·
[Recovered pairs](pascal-resolved-v93.csv) · [ADR 124](../docs/adr/124.md)

On macOS ARM64, Free Pascal 3.2.4 compiled a [program and three units](../tests/fixtures/pascal/units)
to annotated assembly in Delphi mode. The [harness](pascal_units.py)
compares file, caller, line, destination file, routine and multiplicity.
It counts calls to fixture routines, not runtime helpers. The compiler
does not link or run a program. No project configuration is loaded.

| Layout | Format 92 | Format 93 | CodeGraph release | CodeGraph development |
|---|---:|---:|---:|---:|
| Original | 0/16 | 16/16 | 11/16 | 11/16 |
| Swap two units | 0/16 | 16/16 | 11/16 | 11/16 |
| Later unit has a private namesake | 0/16 | 16/16 | 11/16 | 11/16 |

There were no extra calls on these valid programs. Each reference missed
five explicitly qualified calls per layout. Swapping the units changed
four destinations. The first resolver stopped at an implementation-only
routine and scored 12/16 in the third layout. The [unit scope rules](https://docs.freepascal.org/docs-html/current/ref/refsu102.html)
and assembly agree: that routine is local, not an export. The final
resolver follows the [reverse uses order](https://downloads.freepascal.org/fpc/docs-pdf/ref.pdf#page=247)
among visible declarations.

Three independent negative controls changed just one relevant line or
import. The compiler rejected private access, an absent qualifier and a
wrong argument count. Format 93 emitted no calls on those lines. Both
pins linked the wrong-arity call. Format 92 also emitted none, but it
failed every positive control.

To reproduce, use the macOS ARM64 Free Pascal backend and matching RTL,
a new output directory, and the [pinned builds](LOOKUPS.md). The test
compiler came from the [Homebrew fpc](https://formulae.brew.sh/formula/fpc)
3.2.4 arm64_tahoe bottle, SHA-256
`05b283f10fab1a483b54430cc92c706291dba8cf9e84a1921f7cc129457cb668`.
Only the backend and RTL were unpacked into temporary project storage.

```sh
python3 benchmarks/pascal_units.py --compiler "$FPC/ppca64" --rtl "$FPC/units/aarch64-darwin/rtl" --bin-dir dist --builds "$BUILDS" --node "$NODE24" --assembly asm93
python3 tests/test_routes.py -k test_pascal
export CODEGRAPH_SRC="$BUILDS/development"
python3 benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --release-dist "$BUILDS/release/dist" --pascal-uses > uses.csv
cmp uses.csv benchmarks/pascal-uses-v93.csv
```

With the same reference CLI on PATH, repeat the difference and strict
review commands above. Four pairs per pin now match, including lines
and counts: two imports in TortureProgram.dpr, its Local call and
RunExample in Example.lpr. No other pairs changed. The warning count
rose from 20 to 21 because preparse-pascal.pas was previously silent.
Its 19 nodes and 20 outgoing relationships still match each reference.

Of 1,976 total differences, **830 release and 820 development** remain
unexplained. Pascal accounts for 54 per pin, including the MakeBase and
Run calls in TortureProgram.dpr. A confirmed [forward-class defect](../docs/BLOCKERS.md#pascal-forward--29--missing-inheritance-through-a-forward-class) and five unsupported relationships per pin
also block strict review. The development evidence under
`.build/pascal93/` includes assembly, failed attempts, both baselines
and the final worker under `candidate/`. No timing comparison was made.

## Pascal forward classes and helpers

[Matrix](depth-v94.csv) · [Sites](pascal-uses-v94.csv) ·
[Recovered pairs](pascal-resolved-v94.csv) · [ADR 125](../docs/adr/125.md)

The [new control](pascal_types.py) uses the same macOS ARM64 compiler
and reference pins as the unit comparison. Free Pascal's annotated
assembly shows TChild's parent table and the direct Step → Walk call.
The two helper targets are explicit in the source. When a callback
parameter shadows Walk, the compiler emits an indirect call instead.

| Layout | Format 93 | Format 94 | Release | Development |
|---|---:|---:|---:|---:|
| Direct | 0/4 | 4/4 | 4/4 | 4/4 |
| Callback shadow | 0/3 | 3/3 | 3/3 | 3/3 |

No engine added extra links among the measured calls, references and
inheritance edges. The first format-94 build recovered the three type
relationships but missed the direct call. It failed the new routing
test. The revised helper rule passed that test, including repeated calls
on one line, case differences, callback shadowing and a with block.

The CLI and a persistent MCP connection returned Step as a caller of
Walk, removed it when the parameter shadowed the method and restored
it after repair. Callees and impact agreed. A separate local SDK check
followed the same three states through one reader, including path
traversal. All edits used explicit sync, not a freshness deadline.

```sh
python3 benchmarks/pascal_types.py --compiler "$FPC/ppca64" --rtl "$FPC/units/aarch64-darwin/rtl" --bin-dir dist --builds "$BUILDS" --node "$NODE24" --assembly types94
python3 tests/test_routes.py -k test_pascal
python3 benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --release-dist "$BUILDS/release/dist" --pascal-uses > types.csv
cmp types.csv benchmarks/pascal-uses-v94.csv
```

In Torture.pas, TDerived at 57 and TBaseHelper at 83 now reach the
definition at 31, not the forward at 22. TRecHelper at 93 refers to
the record at 87. Each matches both pins by endpoint, line and count.
No other directed pairs changed. The 21-file warning count stayed
unchanged. Of 1,970 total differences, **828 release and 818 development**
remain unexplained. Five unsupported relationships per pin still block
strict review. Evidence is under `.build/forward94/`.

## Pascal inherited calls

[Matrix](depth-v95.csv) · [Sites](pascal-uses-v95.csv) ·
[Recovered pairs](pascal-resolved-v95.csv) · [ADR 126](../docs/adr/126.md)

The [Delphi-mode program](../tests/fixtures/pascal/dispatch/sample.lpr)
contains six direct calls to a parent implementation. The
[harness](pascal_types.py) reads caller labels, source markers and
branch destinations in Free Pascal 3.2.4 ARM64 assembly. No program
was linked or executed. Format 94 missed all six. Format 95 and both
CodeGraph pins matched **6/6 without extras**, including the distinct
overloads on line 32. The earlier helper controls stayed 4/4 and 3/3.

The first attempt skipped targets with local variables. It recovered
two pairs in the 211-file comparison, but missed both Run overloads.
The next attempt emitted six false calls after a duplicate child class
was introduced. Requiring a unique complete class on **both** sides
corrected that error. Fourteen states now match clean rebuilds, including
an unknown argument, unsupported overload, default parameter, a missing
base, a duplicate child, two identical calls on one line and repair.

The final build recovered **four pairs and five occurrences** per pin.
Torture.pas lines 184 and 185 both call the Integer method at 148.
Line 192 calls the parameterless method at 165. Line 197 selects Area
at 170. TortureChains.pas line 36 selects Run at 30. No other pair
changed. The 21-file warning inventory stayed identical. Of 1,962
differences, **824 release and 814 development** remain unexplained,
including 48 Pascal differences per pin. Five unsupported relationships
per pin also block strict review. No speed or memory claim follows.

Repeat the unit and type commands above on the current pair, using a
new assembly directory and comparing the site export with v95:

```sh
python3 benchmarks/pascal_types.py --compiler "$FPC/ppca64" --rtl "$FPC/units/aarch64-darwin/rtl" --bin-dir dist --builds "$BUILDS" --node "$NODE24" --assembly types95
python3 tests/test_routes.py -k test_pascal_inherited
python3 benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --release-dist "$BUILDS/release/dist" --pascal-uses > inherited.csv
cmp inherited.csv benchmarks/pascal-uses-v95.csv
```

Local evidence: `.build/overload95/`, including the two failed attempts,
compiler listings, comparison inputs, raw results and worker hashes.

## Terraform module addresses

[Matrix](depth-v96.csv) · [Recovered pairs](terraform-resolved-v96.csv) ·
[ADR 127](../docs/adr/127.md)

On macOS ARM64, the [HCL v2.23.0 oracle](terraform_hcl/main.go) parsed
ten [output expressions](../tests/fixtures/terraform/module/out.tf)
and listed their external traversals. The fixture has one declaration
per address in vars.tf. We compared paths, qualified names, source
lines and multiplicity. These are **static references**, not a plan,
a provider check or an independent release evaluation.

| Reader | Correct occurrences | Missing | Extra |
|---|---:|---:|---:|
| Bloodgraph 95 | 1/12 | 11 | 1 |
| Bloodgraph 96 | 12/12 | 0 | 0 |
| CodeGraph release | 12/12 | 0 | 4 |
| CodeGraph development | 12/12 | 0 | 4 |

Both pins linked loop-local identifiers on lines 5, 6, 9 and 10
to unrelated module declarations. Format 95 did this on line 10.
The collection on each line still needs its own reference. The two
uses on line 8 and both collection expressions on line 10 must survive.

The [module scope](https://developer.hashicorp.com/terraform/language/files),
[address forms](https://developer.hashicorp.com/terraform/language/expressions/references)
and [dynamic block iterator](https://developer.hashicorp.com/terraform/language/expressions/dynamic-blocks)
rules inform the separate routing tests. They cover duplicate, removed,
renamed and neighboring declarations, default and explicit iterators,
and a resource block in a variable assignment file.

In the 211-file comparison, three additional pairs match each pin.
The module at line 138 is referenced from lines 90 and 123 of torture.tf
and a file-level reference reaches the resource at 185. No other pair
changed. The [ledger](depth-reviews.csv) records a separate reference
defect on lines 250 and 252: aws_x.y cannot be declared by a resource
block in [a variable assignment file](https://developer.hashicorp.com/terraform/language/values/variables).
The two rejected targets remain in the comparison. They are not credited
as recovered links.

The [declaration and site table](terraform-sites-v96.csv) explains
**27 more pairs per pin, not 27 recovered links**. All three extractors
recorded two declarations each for var.region, local.name, module.vpc,
aws_instance.web, aws_s3_bucket.logs and data.aws_ami.ubuntu.
[Terraform rejects duplicates](https://github.com/hashicorp/terraform/blob/v1.12.2/internal/configs/module.go#L285-L376).
The [release resolver](https://github.com/colbymchenry/codegraph/blob/1dd70eb2f9987e2110f8962557f467f6107a94ae/src/resolution/frameworks/terraform.ts#L72-L82)
and [development resolver](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/src/resolution/frameworks/terraform.ts#L72-L82)
select the first same-directory candidate. All 28 occurrences point
to broken-shapes.tf instead of torture.tf. Bloodgraph declines to
choose. The ledger records a difference in recovery policy on invalid
input. It does not claim successful resolution or adequate diagnostics.

To isolate ordering, we duplicated the synthetic declarations in a.tf,
then in z.tf instead. Both pins moved all 16 links from a.tf to vars.tf.
Bloodgraph reported no links in either conflict and all 12 expected
links with only the original file. These checks do not cover override
files or prove general malformed-source recovery.

**Nine Terraform differences per pin** remain unexplained: eight
provider references and one self-reference. Across 1,956 differences
there are **792 release and 782 development** unresolved, plus five
unsupported relationships each. Diagnostics stayed identical. No
performance tests were run for this comparison.

Reproduce with Go (tested with 1.27.5), the two pinned builds and the
current binary pair. Build the oracle in scratch space, never in the
module being analyzed:

```sh
WORK=$(mktemp -d)
(cd benchmarks/terraform_hcl && GOWORK=off GOTOOLCHAIN=local go build -mod=readonly -trimpath -o "$WORK/hcl" .)
python3 benchmarks/terraform_addresses.py --oracle "$WORK/hcl" --bin-dir dist --builds "$BUILDS" --node "$NODE24" --conflicts
python3 benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --release-dist "$BUILDS/release/dist" --terraform-uses > "$WORK/sites.csv"
cmp "$WORK/sites.csv" benchmarks/terraform-sites-v96.csv
python3 tests/test_routes.py -k test_terraform
```

[Expected traversals](../tests/fixtures/terraform/expected.txt) come
from HCL, not either graph. Local evidence: `.build/terraform96/`.

## Terraform sibling recovery

[Matrix](depth-v97.csv) · [Affected sites](terraform-recovery-v97.csv) ·
[Warnings](terraform-diagnostics-v97.csv) · [ADR 128](../docs/adr/128.md)

A stray closing bracket in broken-wide.tf at line 7 made the shared
parser swallow a following output. Format 96 had no output. Both pins
linked the resource to itself on line 14. HashiCorp HCL v2.23.0 reports
a diagnostic and ends the resource at line 11. The output owns lines
13–15 and its value refers to the resource. Format 97 agrees, including
the reference at 14 and the diagnostic. An independent
[small fixture](../tests/fixtures/terraform/damaged.tf) reproduces the
boundary error. The source bytes stay unchanged.

The first recovery build retained the output but missed an ASCII
diagnostic when recovery was ineligible. The final build also reports
broken-shapes.tf, previously silent. The warning inventory rose from
21 to 22 files. Four rejected cases preserve warnings without using the
recovered route. Five other states, including repair and reintroduction,
matched clean rebuilds. One SDK reader followed the reference through
four syncs, including an unrecoverable edit. This was not a latency test.

More correct ownership **increased graph differences**. Each pin gained
two Bloodgraph-only pairs: output containment and its reference. The
reference-only self-edge is still recorded. No other directed pairs
changed. The ledger now has 1,960 differences: **791 release and 781
development** unexplained, plus five unsupported relationships each.
Eight provider differences per pin remain unexplained for Terraform.

Run the [recovery oracle](terraform_hcl/recovery/main.go) on the original
source, not the temporary parser input. Use the same Go setup as above:

```sh
WORK=$(mktemp -d)
(cd benchmarks/terraform_hcl && GOWORK=off GOTOOLCHAIN=local go build -mod=readonly -trimpath -o "$WORK/recovery" ./recovery)
"$WORK/recovery" tests/fixtures/terraform/damaged.tf "$CODEGRAPH_SRC/__tests__/fixtures/kernel-parity/broken-wide.tf"
python3 tests/test_routes.py -k test_terraform
python3 benchmarks/test_terraform.py
```

Local evidence: `.build/terraform97/`. The final worker is in
`warnings/dist/`; `candidate/` retains the earlier warning failure.

## Terraform provider selections

[ADR 129](../docs/adr/129.md) · [Site inventory](terraform-providers-v98.csv) ·
[HCL oracle](terraform_hcl/providers/main.go) · [Block audit](terraform_hcl/providers/audit/main.go)

On the [two-file fixture](../tests/fixtures/terraform/providers/use.tf),
format 97 found **0/5** explicit selections. Format 98 and both pins
found **5/5** with no extras: a resource, a data source and three child
slots, including two uses of one alias. The first repair also connected
an invalid mixed-case address. The revised build rejected it. Two tests
compare 24 states against clean builds. The earlier 12-address control
and conflict results did not change.

The [211-file matrix](depth-v97.csv) and directed differences are byte
identical to format 97. **None** of the eight reference-only provider
links per pin is a recovered positive. Both pins used the same development
fixture copy. HCL v2.23.0 parsed individual unmodified blocks so that
damage elsewhere couldn't hide the declaration under review.

- Five links select broken-shapes.tf:7 despite a second aws.east at
  torture.tf:18. [CodeGraph takes the first local candidate](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/src/resolution/frameworks/terraform.ts#L78).
  Bloodgraph doesn't choose between duplicate configurations.
- At torture.tf:110 both the selection and destination repeat an
  attribute. HCL rejects both blocks. Taking the first is a different
  error recovery policy. These six cases are semantic differences.
- The other two destinations aren't defaults. The alias at torture.tf:28
  needs a variable and the one at broken-shapes.tf:12 has no expression.
  Both pins linked these invalid configurations as defaults. The latter
  selection is also in a map with a computed value. Bloodgraph doesn't
  infer an alternative target. Raw symbol labels can still mislead.

See Terraform v1.12.2 on [alias decoding](https://github.com/hashicorp/terraform/blob/v1.12.2/internal/configs/provider.go#L75-L85),
[provider references](https://github.com/hashicorp/terraform/blob/v1.12.2/internal/configs/resource.go#L737-L800),
[local name normalization](https://github.com/hashicorp/terraform/blob/v1.12.2/internal/addrs/provider.go#L144-L191)
and [module mappings](https://github.com/hashicorp/terraform/blob/v1.12.2/internal/configs/module_call.go#L210-L240).
These are static controls, not Terraform plan or OpenTofu validation.

The strict ledger still fails: 783 release and 773 development differences
lack evidence, plus five unsupported relationships each. No unexplained
Terraform pair remains in this particular comparison.

```sh
WORK=$(mktemp -d)
(cd benchmarks/terraform_hcl && GOWORK=off GOTOOLCHAIN=local go build -mod=readonly -trimpath -o "$WORK/providers" ./providers)
(cd benchmarks/terraform_hcl && GOWORK=off GOTOOLCHAIN=local go build -mod=readonly -trimpath -o "$WORK/audit" ./providers/audit)
"$WORK/audit" "$CODEGRAPH_SRC/__tests__/fixtures/kernel-parity"
python3 benchmarks/terraform_addresses.py --oracle "$WORK/providers" --bin-dir dist --builds "$BUILDS" --node "$NODE24" --providers
python3 tests/test_routes.py -k provider
python3 benchmarks/test_terraform.py
```

Local evidence: `.build/provider98/` (old, attempt and candidate).

## Dart function values

[Matrix](depth-v99.csv) · [Analyzer spans](dart-values-v99.csv) ·
[Roles](dart-roles-v99.csv) · [ADR 130](../docs/adr/130.md)

The [two-file test](../tests/fixtures/dart/values/values.dart) separates
passing a callback from invoking it. It checks paths, declaration kinds,
declaration and use lines, and repeated occurrences. The other file has
unrelated namesakes. The Dart 3.14.5 analyzer accepted the originals.
Renaming each target independently identified five click uses and three
other uses. Neither the shadowing parameter nor the local function lost
a binding. No project code ran.

| Engine | Value references | Extra references | Calls |
|---|---:|---:|---:|
| Bloodgraph 98 | 0/8 | 0 | 5/5 |
| Bloodgraph 99 | 8/8 | 0 | 5/5 |
| CodeGraph release | 5/8 | 3 | 5/5 |
| CodeGraph development | 5/8 | 3 | 5/5 |

Each pin missed a repeated list entry, a named callback and a second
argument site. It added a file-level duplicate, a link from a shadowed
local and a reference for an invocation. The first format-99 build also
missed a callback sharing its name with the [argument label](../tests/fixtures/dart/labels.dart).
The revised build distinguishes the label, value, invocation and parameter.
Ten states across both tests matched clean rebuilds. The separate Dart
library control remained 11/11.

On the 211-file comparison, 19 added occurrences form 14 endpoint pairs.
No earlier Dart site was lost. Twelve pairs now agree with each pin.
Both pins missed the two named arguments at TortureFnrefDart.dart:23–24.
An [analyzer check](dart_value_sites.py) renamed the relevant declarations
in disposable copies of three files. All 19 newly linked identifiers lost
their bindings at distinct positions. Counting spelling alone failed on a
quoted map key with the same spelling as its value. Only a new diagnostic
at a whole token's UTF-16 position counts. Unrelated diagnostics remain.
This test does not show whether any callback executes.

For each pin, three file-level references duplicate a function owner.
Seven others also have a call with the same endpoints and line in all
three graphs. These ten are differences in representation. The ledger
still blocks release: of 1,940 directed differences, 761 release and 751
development remain unexplained, including 110 Dart differences per pin.
Five unsupported relationships per pin remain open as well.

Use the absolute Dart executable path and the pinned builds from above.
Set BEFORE to a build of 4b14d10, AFTER to format 99, and CODEGRAPH_SRC
to the development pin. Use the same pinned fixture tree for both.

```sh
WORK=$(mktemp -d)
python3 benchmarks/dart_values.py --dart "$DART" --bin-dir "$AFTER" --builds "$BUILDS" --node "$NODE24"
python3 benchmarks/language_depth.py --oracle "$CODEGRAPH_SRC" --bin-dir "$BEFORE" --release-dist "$BUILDS/release/dist" --node "$NODE24" --dart-uses > "$WORK/before.csv"
python3 benchmarks/language_depth.py --oracle "$CODEGRAPH_SRC" --bin-dir "$AFTER" --release-dist "$BUILDS/release/dist" --node "$NODE24" --dart-uses > "$WORK/after.csv"
python3 benchmarks/dart_value_sites.py "$DART" "$CODEGRAPH_SRC/__tests__/fixtures/kernel-parity" "$WORK/before.csv" "$WORK/after.csv"
python3 tests/test_routes.py -k test_dart
python3 benchmarks/test_dart_evidence.py
```

Local evidence: `.build/dart99/`. Use final for the corrected worker,
not candidate, which predates the label correction.

## Dart typedef scope

[Matrix](depth-v100.csv) · [Affected sites](dart-aliases-v100.csv) ·
[Analyzer control](dart_aliases.py) · [ADR 131](../docs/adr/131.md)

The [two-file control](../tests/fixtures/dart/aliases/types.dart) gives
two libraries identically named classes. Renaming each of four class
declarations independently established ten analyzer positions, including
two uses of the same imported type on one line. The unchanged fixture
passed Dart 3.14.5 analysis before mutation.

| Engine | Local | Prefixed | Extra targets |
|---|---:|---:|---:|
| Bloodgraph 99 | 0/6 | 0/4 | 0 |
| Bloodgraph 100 | 6/6 | 4/4 | 0 |
| CodeGraph release | 6/6 | 0/4 | 4 |
| CodeGraph development | 6/6 | 0/4 | 4 |

Both pins linked prefixed names to local classes. The first format-100
worker passed the positive control but linked an imported type through
a shadowed prefix. The analyzer rejected both the typedef parameter and
the nested function-type parameter cases. The revised worker rejected
both. Thirteen states across two tests matched clean rebuilds.

In the 211-file comparison, one more directed pair per pin now agrees:
TortureTypedefs.dart:44 refers to the local class T at line 13. Five
previously collapsed second occurrences also returned. No earlier Dart
occurrence disappeared. Line 58 still has invalid modifiers. The analyzer
confirmed its type positions, not the validity of the declaration.

The pinned input has no model.dart. Five reference-only pairs per pin
(six occurrences) point to the wrong class: four pairs to local Report
and one to Box in an unrelated file. Renaming local classes did not
affect the prefixed sites. In a separate disposable copy, adding a
synthetic model and then removing its Report or Box produced diagnostics
at the prefixed uses. The overlay never entered a graph comparison.
Bloodgraph leaves those sites unresolved on the actual inputs.

Strict review still fails: 755 release and 745 development differences
are unexplained, including 104 Dart differences per pin. Five unsupported
relationships per pin remain. Of the 31 groups with different graphs,
29 still have unresolved or unsupported pairs. The largest open counts
per pin are Dart (104), Scala (59), Pascal/Delphi (49, including one
unsupported), Kotlin (48) and C++ (47). This ranks the review workload,
not language accuracy. Twenty-two of 211 files still have diagnostics.

Use the same setup as the function-value test, with format 100 in AFTER
and 37f85b4 for the expected failure:

```sh
python3 benchmarks/dart_aliases.py --dart "$DART" --bin-dir "$AFTER" --builds "$BUILDS" --node "$NODE24" --typedef-source "$CODEGRAPH_SRC/__tests__/fixtures/kernel-parity/TortureTypedefs.dart"
python3 tests/test_routes.py -k test_dart_typedef
python3 benchmarks/test_dart_evidence.py
```

Local evidence: `.build/typedef100/corrected/`. The directory named
final contains the first worker, which failed the prefix test.

## Dart class member calls

[Matrix](depth-v101.csv) · [Changed endpoints by site](dart-members-v101.csv) ·
[Analyzer control](dart_members.py) · [ADR 132](../docs/adr/132.md)

Dart 3.14.5 accepted the [two-file fixture](../tests/fixtures/dart/members/main.dart).
Renaming five declarations independently located the affected uses.
Count one call to the member and one reference to the class per use,
including two calls on line 18. Extra targets are incorrect edges to
those declarations, not other relations like instantiation.

| Engine | Calls | Class references | Extra calls / references |
|---|---:|---:|---:|
| Bloodgraph 100 | 0/12 | 0/12 | 0 / 0 |
| Bloodgraph 101 | 12/12 | 12/12 | 0 / 0 |
| CodeGraph release | 11/12 | 10/12 | 2 / 2 |
| CodeGraph development | 11/12 | 10/12 | 2 / 2 |

Both pins linked a parameter and a local variable to the library class.
The first candidate passed this fixture but made the same kind of
mistake for a field and getter in [a separate control](../tests/fixtures/dart/masked.dart).
The initial test also incorrectly excluded line 12. Renaming each of the
two count methods showed that the inherited field did not mask the
class. The corrected test keeps lines 12 and 21 and excludes 9 and 16
from static dispatch. This does not resolve those two instance calls.
The next candidate missed two standalone generic constructions and a
[call beside a closure](../tests/fixtures/dart/adjacent.dart). The final
worker passed all three tests across 8 + 5 + 4 rebuild-equivalent states.

On 211 files, 11 more call pairs and ten more reference pairs agree per
pin. The site comparison added 15 calls and 15 class references with no
earlier Dart occurrence lost. Two uses of ProviderT on line 41 are a
return type and a constructor qualifier. The two FactoryT calls have
class tokens on lines 44 and 46 and method tokens on 44 and 47. Pair
agreement hides two missing ConfigT static field reads on lines 63
and 67. No new directed differences appeared. Agreement on the pinned
fixtures does not establish that all their source is valid Dart.

Strict review still fails: 734 release and 724 development differences
are unexplained, including 83 Dart differences per pin. Five unsupported
relationships remain per pin. Graphs differ in 31/35 groups. The same
22 files have diagnostics. No performance conclusion follows.

Use the function-value setup with format 101 in AFTER and d5bbd2c for
the expected failure. The analyzer needs a disposable home.

```sh
python3 benchmarks/dart_members.py --dart "$DART" --bin-dir "$AFTER" --builds "$BUILDS" --node "$NODE24"
python3 tests/test_routes.py -k test_dart
python3 benchmarks/test_dart_evidence.py
```

Local evidence: `.build/construct101/verified/`, macOS ARM64, worker
SHA-256 `e327bf6e305a197e6f9bb88d0a76dd5850390dbd213d5fab522a65375a432ad0`.
The first and scoped workers are failed experiments, not this binary.

## Dart static reads

[Matrix](depth-v102.csv) · [Changed endpoints by site](dart-reads-v102.csv) ·
[Analyzer control](dart_reads.py) · [ADR 133](../docs/adr/133.md)

The [fixture](../tests/fixtures/dart/reads/reads.dart) has nine qualified
uses. Five are field reads, two execute declared getters, one takes a
method as a value and one invokes it. Each also refers to the class.
Dart 3.14.5 accepted the input. Four independent declaration renames
identified the source positions. Two shadowed uses must not link to
the class. This is a development control, not a held-out score.

| Engine | Calls | References | Extra calls / references |
|---|---:|---:|---:|
| Bloodgraph 101 | 1/3 | 1/15 | 0 / 0 |
| Bloodgraph 102 | 3/3 | 15/15 | 0 / 0 |
| CodeGraph release | 3/3 | 9/15 | 1 / 2 |
| CodeGraph development | 3/3 | 9/15 | 1 / 2 |

The first worker passed this control but duplicated a qualified
uppercase constant through a locationless fallback. It also linked two
unrelated receivers to that constant and dropped a getter and a call
next to a local function. The corrected worker passed the [constant](../tests/fixtures/dart/caps.dart)
and [local function](../tests/fixtures/dart/nested.dart) tests. Across
the three tests, 9 + 3 + 3 incremental states matched clean rebuilds.

The 211-file comparison gained 14 positioned occurrences and removed
one locationless row. The same owner and COL_LIMIT target are now at
line 13 instead of the unsigned missing-line sentinel. No endpoint was
lost. ConfigT now has references at 63, 65 and 67 in the reads method.
Five additional pairs match each pin. Both pins exclude lowercase
field names without underscores in captureValueRefScope in
src/extraction/tree-sitter.ts. Three additional pairs per pin point
to two such declarations. The four corresponding reads produced new
UNDEFINED_GETTER diagnostics when the declarations were renamed.
The [ledger](depth-reviews.csv) records the granularity difference.
Renaming the explicit getter in TortureReadsTypes also confirmed both
calls. These checks isolate diagnostic changes, not whole-file validity.

Strict review still fails: 729 release and 719 development differences
are unexplained, including 78 Dart differences per pin. Five unsupported
relationships remain per pin, 31/35 graphs differ and 22 files still
have diagnostics. Results do not establish instance receiver inference,
write analysis or performance superiority.

Use the function-value setup with format 102 in AFTER and b08c331
for the expected failure:

```sh
python3 benchmarks/dart_reads.py --dart "$DART" --bin-dir "$AFTER" --builds "$BUILDS" --node "$NODE24"
python3 tests/test_routes.py -k test_dart
python3 benchmarks/test_dart_evidence.py
```

Local evidence: `.build/reads102/corrected/`, macOS ARM64, worker
SHA-256 `0739eb7d1a4cc41e44d762ab9ffb47ef2ee7073aed1ad3eb108fdf6be81b4475`.
The directory named verified is the rejected first worker.

## Dart unbound receivers

[Reviewed sites](dart-qualifiers-v102.csv) · [Diagnostic join](dart_qualifiers.py) ·
[Decisions](depth-reviews.csv)

The earlier Dart span check tests the target name. For a qualified
invocation the analyzer may instead reject the root of the expression.
On the unchanged 21 files, Dart 3.14.5 rejected eight such roots across
five files. Both pins assigned nine calls to declarations in unrelated
libraries. The difference is FactoryT.create().run(): the unresolved
FactoryT on line 77 underlies two distinct calls.

Require one occurrence per pair, one member token on the reported line
and an exact UNDEFINED_IDENTIFIER diagnostic at the receiver in UTF-16
coordinates. Exclude files with syntax errors. Then inspect the source
and destination manually. The source directives provide no route to
the claimed destinations. For example, TortureInitializers imports a
missing package model, not TortureMini. Its Widget.named references
cannot identify TortureMini's constructor. The result is about these
specific edges, not how a complete application might run.

Use the [pinned Dart setup](#reviewing-the-pinned-dart-differences) with
format 102 for uses.csv and diff.csv. The v92 comparison is historical.

```sh
python3 benchmarks/dart_qualifiers.py dart-only analyzer.log uses.csv diff.csv > roots.csv
cmp roots.csv benchmarks/dart-qualifiers-v102.csv
python3 benchmarks/dart_arity.py --dart "$DART" --pinned dart-only
python3 benchmarks/depth_review.py diff.csv --strict > review.csv
```

Local evidence: `.build/qualifiers102/`. The diagnostic positions and
codes match the earlier 641 records, including warnings. A missing URI
message contains the new disposable path. No binary or graph changed.

Two further cross-file calls per pin have incompatible argument counts.
The [arity check](dart_arity.py) verifies the exact source fragments,
then gives the claimed declarations every advantage: an explicit import
and an explicit Holder receiver in a [separate probe](../tests/fixtures/dart/receiver/check.dart).
The analyzer rejects one argument for a two-argument method and one for
a zero-argument function. Correcting both calls removes both errors.
This does not infer a runtime type for the original callback.

Format 102 rejects both invalid calls but only recovers the imported
helper in the positive control. The missing typed method is a separate
Bloodgraph defect. Strict review remains open: 718/708 unexplained
and five unsupported per pin. Of 67 unexplained Dart pairs per pin,
four cross-file calls originate in files with syntax errors. Keep those
open. These eleven decisions per pin do not change the graph.

## Dart imported receivers

[Paired fixture](../tests/fixtures/dart/receiver/check.dart) ·
[Analyzer and graph check](dart_arity.py) · [ADR 134](../docs/adr/134.md)

Follow the [pinned Dart setup](#reviewing-the-pinned-dart-differences).
Use the directory containing the format-103 executables for AFTER,
and 2954aeb for the expected failure.

```sh
python3 benchmarks/dart_arity.py --dart "$DART" --pinned dart-only --bin-dir "$AFTER" --builds "$BUILDS" --node "$NODE24"
python3 tests/test_routes.py -k test_dart_imported_parameter
```

Dart 3.14.5 rejected both original argument counts and accepted the
corrected probe. Compare caller file, kind and declaration, use line,
target file, kind, declaration and multiplicity. Score method and
function calls only. Class calls are reported separately.

| Engine | Correct valid calls | Extra valid-case calls | Incorrect links on invalid input |
|---|---:|---:|---:|
| Bloodgraph 102 | 1/2 | 0 | 0 |
| Bloodgraph 103 | 2/2 | 0 | 0 |
| CodeGraph release | 2/2 | 0 | 2 |
| CodeGraph development | 2/2 | 0 | 2 |

The class is visible through a relative import. Its public method has
a body and two required positional parameters. A different library with
a same-named class does not participate unless imported. Sixteen edit
states matched clean rebuilds, including a conflicting import, a hidden
class, an empty target, re-export, restoration and static, private and
incompatible replacements. These tests check declarations, not runtime
dispatch, argument types or arbitrary class hierarchies.

The [format-102 matrix](depth-v102.csv), directed differences, Dart
occurrences, diagnostics, basic and advanced controls were byte-identical.
The new case is outside that matrix. Strict review remains open at
718 release and 708 development differences without explanations, plus
five unsupported per pin. The 67 unexplained Dart pairs per pin remain.

Local evidence: `.build/receiver103/corrected/`, macOS ARM64, worker
SHA-256 `4c4927de0d8b2805fb9f3d983bc18b92f466e498aebb35cf7a14568192965cfd`.

## Cross-file typed receivers

[Five-language probe](typed_receivers.py) · [Format 103 results](typed-receivers-v103.csv)

Each case declares two methods called score with the same signature in a
second file. Change only the parameter type from Alpha to Beta. Each
compiler accepts both variants and rejects renaming just the method
selected by the parameter. Compare caller file, query name, use line,
destination file, name, declaration line and occurrence count. Each
engine extracted both declarations. This tests static binding, not
runtime dispatch, indexing speed or whole-language quality.

| Language | Bloodgraph 103 | Release | Development |
|---|---:|---:|---:|
| Dart | 2/2 | 2/2 | 2/2 |
| Go | 0/2 | 2/2 | 2/2 |
| Java | 0/2 | 2/2 | 2/2 |
| Rust | 0/2 | 2/2 | 2/2 |
| Swift | 0/2 | 2/2 | 2/2 |

The eight missing links had call references and no incomplete file.
Two runs gave the same CSV. This is separate from the 18 same-file
dispatch controls and the 211-file review. Local evidence: `.build/typed103/`.
With javac, go, rustc and swiftc on PATH and the pinned setup above:

```sh
python3 benchmarks/typed_receivers.py --dart "$DART" --bin-dir "$AFTER" --builds "$BUILDS" --node "$NODE24" > typed.csv 2> typed.log
```

Check the exact column. The command succeeds when the audit runs,
even if a graph is wrong. Keep compiler diagnostics in the log.

## Package parameter calls

On the same [ten inputs](typed-receivers-v103.csv), [format 104](typed-receivers-v104.csv)
recovered both Java and both Go calls. Dart stayed 2/2; Rust and Swift
remain 0/2 each. Both CodeGraph pins stayed 10/10. Compare target identities
and source hashes with `python3 -B -m unittest benchmarks.test_typed_receivers`.

Run `python3 -B benchmarks/package_compilers.py --bin-dir dist` with Go
and a JDK. The expanded control improved from 5/9 to 9/9 with no extras.
Go assembly confirms three instance calls, including a repeated target.
Java bytecode confirms an instance call through a parameter that shadows
a class name. See [ADR 135](../docs/adr/135.md).

Run `python3 -B tests/test_typed_dispatch.py` for the incremental checks.
Ten Java and thirteen Go states matched clean builds, including conflicts,
owner changes and removals. The 211-file matrix, differences, diagnostics,
basic and advanced controls were unchanged from format 103. Strict review
still fails with 718/708 unexplained and five unsupported per pin.
Local logs and binary identities: `.build/package104/`. No performance claim.

## Rust child receivers

[Format 105](typed-receivers-v105.csv) recovered both Rust calls from
[format 104](typed-receivers-v104.csv), reaching 8/10 on identical
sources. Swift still misses both. Both pins remained at 10/10.
Run the [five-compiler control](#cross-file-typed-receivers) and
`python3 -B -m unittest benchmarks.test_typed_receivers`.

The first attempt incorrectly linked an inherent method when a trait
method took the receiver by value. Run `python3 -B tests/rust_compiler.py`
for the MIR proof and add/remove transition. The corrected worker
abstains from that inherent link. It does not claim general trait dispatch.
[ADR 136](../docs/adr/136.md) describes the scope. Seventeen states in
`python3 -B tests/test_typed_dispatch.py` matched clean rebuilds, including
visibility changes, duplicate modules, shadowing and missing providers.

The 211-file matrix, diagnostics and differences were unchanged.
Strict review remains blocked: 718/708 unexplained, five unsupported
per pin. Local measurements and failure evidence: `.build/parameter105/`.

## Swift package receivers

The [seven-call fixture](swift_targets.py) gives every engine the same
four files, including a literal package manifest and a second target
with the same types and method names. SwiftPM described which files
belong to each target. Apple Swift 6.4.4's typed AST identified the
declaration for each call. The benchmark evaluates only its own fixed,
generated manifest in a temporary directory. Bloodgraph never executes it.

| Engine | Correct calls | Missing | Extra |
|---|---:|---:|---:|
| Bloodgraph 105 | 0/7 | 7 | 0 |
| Bloodgraph 106 | 7/7 | 0 | 0 |
| CodeGraph release | 4/7 | 3 | 3 |
| CodeGraph development | 4/7 | 3 | 3 |

[Observed and expected destinations](swift-targets-v106.csv).
Both pins selected the outer parameter inside an optional binding, after
a guard and inside a loop. The first Bloodgraph experiment also chose
the wrong receiver in two optional-binding cases and missed the loop.
The [scope-aware implementation](../docs/adr/137.md) matched the compiler
on this fixture. This is not a language-wide accuracy or performance claim.

With SwiftPM, swiftc, the pinned builds and the two Bloodgraph pairs:

```sh
python3 -B benchmarks/swift_targets.py --node "$NODE24" --builds "$BUILDS" \
  --bin-dir dist --baseline-dir "$FORMAT105_DIST"
python3 -B tests/test_typed_dispatch.py -k swift
```

Omit `--baseline-dir` to skip the historical pair. The three incremental
tests compare 36 states with clean rebuilds, including manifest edits,
removals, competing declarations, unsupported layouts and shadowing.
An isolated package generated by SwiftPM's library template also linked
one cross-file method. The [flat two-file control](#cross-file-typed-receivers)
remains a separate question: no manifest means no target proof.
Local raw evidence: `.build/swift106/`.

## Swift extension ownership

The compiler-accepted [isolated class](swift_type_scope.py) has one
nominal declaration at line 1 and an extension at line 5. Format 106
returned 0/4 selected references. Format 107 returned 4/4 to line 1,
including both optional returns, with none to line 5. Both symbols
remain. Nine sync states matched rebuilds. The [SwiftPM comparison](#swift-package-receivers)
was byte-identical across builds.

On macOS with Swift and a matched pair, run:

```sh
python3 -B benchmarks/swift_type_scope.py --bin-dir dist --baseline-dir "$FORMAT106_DIST"
python3 -B tests/test_routes.py -k swift_extension
```

Omit the baseline option for a candidate-only run. The first harness
attempt failed opening a temporary SQLite index read-only. Like the
language audit, it now opens only its own disposable index in existing-file
mode and enables query-only SQL. No SDK or installed reader change.

**The 211-file comparison did not gain four answers.** The current
`--swift-uses` replay matched [the recorded sites](swift-uses-v91.csv)
byte for byte. Of seven outstanding differences per pin:

- At torture.swift:87 the receiver of `y!.forced()` has no declaration
  in the Swift inputs. The pins linked it to a nested field in another
  file. The compiler rejects the unbound receiver in isolation. Classify
  this as a reference-engine defect.
- The pins record a reference at broken-shapes.swift:76. Swift rejects
  a global function as a selector, but still identifies the function
  in its diagnostic. Recovering a value reference in this damaged
  expression remains unsupported and blocks release. This is not a call.
- Two fixtures independently declare a top-level class named Session.
  The compiler accepts the isolated class and rejects a second class
  in the same module. Without the module boundary or reliable recovery
  of the damaged declaration, five Session uses per pin remain unresolved.
  These include an operator header and a static member qualifier.

These are checks of reduced examples, not successful compilation of the
damaged corpus. The ledger now has 716/706 unresolved differences plus
six unsupported per pin. Strict review fails. Local evidence:
`.build/swift106-recheck/` and `.build/extension107/`.

## Swift sibling targets

Two independent SwiftPM targets declare identical `Session` classes.
An extension adds `Alpha.extra` without changing `Alpha.score`. SwiftPM
reported the expected file membership. The Swift compiler identified
both `ready` calls and seven `score` destinations. Each optional return
names the only class in its module, not the extension.

| Engine | [Local calls and type references](swift-siblings-v108.json) | [Parameter calls](swift-siblings-v108.csv) | Extra parameter calls |
|---|---:|---:|---:|
| Format 107 | 0/6 | 4/7 | 0 |
| Format 108 | 6/6 | 7/7 | 0 |
| CodeGraph release pin | 6/6 | 4/7 | 3 |
| CodeGraph development pin | 6/6 | 4/7 | 3 |

The six local sites are two calls and four references. The extra calls
in each pin still select the outer parameter instead of the inner
binding. The input hash differs from the original SwiftPM comparison.
That comparison still matched the [format 106 table](swift-targets-v106.csv)
byte for byte with the original format 105 baseline.

On macOS with Swift, both pinned builds and matched Bloodgraph pairs,
choose a new output directory. The harness evaluates only its own fixed
manifest. It will not overwrite the local site JSON.

```sh
out=$(mktemp -d)
python3 -B benchmarks/swift_targets.py --siblings "$out/local.json" \
  --bin-dir dist --baseline-dir "$FORMAT107_DIST" --node "$NODE24" \
  --builds "$K/builds" > "$out/targets.csv"
cmp "$out/targets.csv" benchmarks/swift-siblings-v108.csv
cmp "$out/local.json" benchmarks/swift-siblings-v108.json
python3 -B tests/test_routes.py -k swift_sibling
python3 -B tests/test_typed_dispatch.py -k swift_parameters
```

All 14 sibling edit states matched clean rebuilds, including manifest
removal, target changes, dependencies, alternate manifests, a nested
package, an unowned file and a competing overload. The missing local
references in the source-only corpus still lack target evidence.

## Pascal implicit statements

[Matrix](depth-v109.csv) · [Sites](pascal-uses-v109.csv) ·
[Recovered pairs](pascal-resolved-v109.csv) · [ADR 140](../docs/adr/140.md)

On macOS ARM64, Free Pascal 3.2.4 in Delphi mode emitted five direct
calls for the [original fixture](../tests/fixtures/pascal/implicit/sample.lpr)
and five for its nested-procedure variant. Two calls share one source
line. A callback parameter produced an indirect branch in each variant,
not a call to the method with the same name.

| Selected direct calls | Format 108 | Format 109 | Release pin | Development pin |
|---|---:|---:|---:|---:|
| Class and free routines | 0/5 | 5/5 | 5/5 | 5/5 |
| Nested routine shadows method | 0/5 | 5/5 | 5/5 | 5/5 |

No extra calls on either compiler fixture. The first implementation
misbound line 19 in the nested variant. A second withheld it. The final
one matched the branch to line 16 instead of the method on line 23.
All 13 edit states matched rebuilds. The direct helper, callback and
inherited controls remained exact (4/4, 3/3 and 6/6).

The separate corpus gained five call pairs per pin: DoChange, Fire and
Value in Torture.pas, Area and Twice2 in TortureMore.pas. All five
matched caller, destination, relation, site and count. No site vanished.
The .pas group still has 36 reference-only calls per pin, plus two in
.dpr. The five recovered pairs are source comparisons, not a claim that
the entire corpus compiles. In particular all three graphs link a call
with five arguments to a parameterless Area2. See [the issue register](../docs/BLOCKERS.md#pascal-arity--29--incompatible-direct-call).

Use the [inherited-call prerequisites](#pascal-inherited-calls) and an
unused assembly directory. The harness compiles our fixtures to assembly
only. Repeat with format 108 for the expected failing baseline.

```sh
python3 -B benchmarks/pascal_types.py --compiler "$FPC/ppca64" --rtl "$FPC/units/aarch64-darwin/rtl" --bin-dir dist --builds "$BUILDS" --node "$NODE24" --assembly implicit109
python3 -B tests/test_routes.py -k pascal_implicit
python3 -B benchmarks/language_depth.py --node "$NODE24" --oracle "$CODEGRAPH_SRC" --release-dist "$BUILDS/release/dist" --pascal-uses > implicit109.csv
cmp implicit109.csv benchmarks/pascal-uses-v109.csv
```

## Linux review of format 108

The supplied 1 January Linux review is separate from our pinned comparisons.
All 529 SHA-256 entries matched, including the supplied Markdown (archive
SHA-256 `5caa37e579a6c8cc9abc1690f03610f1d51b5edc0eb0136405bca9f15b0a3d42`).
This checks internal consistency, not authenticity. The reviewer found
45,743/45,890 selected JS/TS sites, 1,023/1,024 CPython imports and
18/18 external targets, but only 13/40 complete competing-name projects.
The 35 basic controls cannot substitute for these projects.

We replayed the six source variants in `b108/quick/isolate.json` on macOS
ARM64 without running archive scripts. Formats 108 and 109 both returned
12/12 exact CLI directions before the edits, **0/12** with the unrelated
lines, then 12/12 after removal, on sync and rebuild. See
[EDIT-GUARDS](../docs/BLOCKERS.md#edit-guards--29--unrelated-edits-hide-six-calls).
The review also reports 0/8 global C/C++ header calls and 0/8 explicitly
qualified C++ calls, 0/8 mixed-package Java/Go and 9/12 Python alias cases.
Verify each separately. The review's SDK targets (0/12 ID, 7/20 path)
use different peer distributions and do not replace our qualification.

## Pascal explicit calls

[ADR 141](../docs/adr/141.md) · [Results](pascal-arity-v110.jsonl) ·
[Corpus sites](pascal-uses-v110.csv) · [Recovered pairs](pascal-resolved-v110.csv)
· [211 files](depth-v110.csv).

On ARM64 macOS, Free Pascal 3.2.4 assembly identifies the direct branches,
including two identical calls on one line. The callback is indirect.
Format 109 found 4/8 and 4/7 with one extra each. Format 110 found
8/8 and 7/7 without extras. Both CodeGraph pins found all selected calls
but added the callback. Four invalid variants each produced a compiler
diagnostic. Compare the remaining calls to the valid control, not to
assembly for a failed build. Format 110 preserved 8, 7, 7 and 7 with
no extras. All 21 edit states matched rebuilds.

The first prototypes missed grouped arguments or selected a global
overload over a nested declaration. Two later attempts dropped a valid
Normalize call. Preserve the existing lexical route for a single
uncontested compatible nested name. Relative to 109 the only changes
are new calls at Torture.pas:307 and TortureMore.pas:173 and removal
of the invalid five-argument Area2 call at TortureMore.pas:184. Both
pins still emit it. This is a source comparison backed by a smaller
compiler rejection, not a successful build of the corpus.

Use disposable indexes, the same references as above, and a fresh output directory:

```sh
python3 benchmarks/pascal_arity.py --compiler "$FPC/ppca64" \
  --rtl "$FPC/units/aarch64-darwin/rtl" --bin-dir dist --baseline-dir "$V109" \
  --node "$NODE24" --builds "$BUILDS" --evidence "$OUT/compiler"
```

The depth reviewer now selects the highest numbered matrix by default.
Use `--matrix` for older inputs. Strict review remains blocked.

## Unrelated edits

[ADR 142](../docs/adr/142.md) · [Results and worker identities](edit-guards-v111.jsonl).
On macOS ARM64, javac 27.0.1.1, Go 1.27.5 and rustc 1.101.0 accepted
eight source sets. In 20 separate mutations, removing the intended name
broke compilation at the caller despite decoys. Both pinned CodeGraph
builds matched all selected calls. No extra selected destinations were
observed for any engine.

| Selected targets | 110 | 111 | Each pin |
|---|---:|---:|---:|
| Original Java, Go, Rust | 6/6 | 6/6 | 6/6 |
| Unrelated import or lint added | 0/6 | 6/6 | 6/6 |
| Mixed Java and Go, same package | 0/4 | 4/4 | 4/4 |
| Mixed Java and Go, imported package | 0/4 | 0/4 | 4/4 |

Separate CLI replay on the reviewer's input: 12/12 directions before,
after and on removal, including clean rebuilds, versus 12 → 0 → 12
on 110. These are six calls, not twelve independent targets. All five
110→111 upgrades matched rebuilds. The 211-file comparison was unchanged
from [110](depth-v110.csv), including diagnostics. These inputs do not
establish an updated 40-project score.

Run from the checkout with both pinned builds and the original local ZIP.
The harness checks the reviewed archive digest, reads only the two JSON
inputs and compiles the synthetic fixtures without executing them.

```sh
python3 benchmarks/edit_guards.py --archive "$HOME/Downloads/Bloodgraph-108-Evidence.zip" \
  --baseline-dir "$V110" --bin-dir dist --builds "$BUILDS" --node "$NODE24"
python3 tests/test_typed_dispatch.py -k unrelated
```

## Package imports

[Format 112](edit-guards-v112.jsonl) · [Decision](../docs/adr/143.md).
Repeat the [edit command](#unrelated-edits) with a 111 baseline and 112
candidate. The mixed Java and Go results improved **4/8 → 8/8** (4/4
each), matching both original CodeGraph pins without extra selected
destinations. The six other calls stayed exact before and after the
unrelated edits, including all 12 CLI directions on removal. All eight
synthetic projects compiled. All 20 declaration mutations failed at the
expected caller. An earlier build gave both false Java and false Go
targets when owners conflicted. The new tests check that adding a
conflict retracts calls and removing it restores them. The 211-file
inventory, diagnostics, 35 basic and 18 dispatch controls did not change.

### Breadth against the independent development set

We regenerated the four reviewed fixture groups from the 108 ZIP in
disposable workspaces, checking all 80 file manifests against the
reviewer's hashes. Indexed the same bytes with [108](breadth-v108.csv)
and [112](breadth-v112.csv) on macOS ARM64, without executing the
projects. Unlike the Linux run these directories had no Git history.
The 108 scores matched the supplied matrix for every project and layout.
A complete project needs three exact selected destinations and a clear
non-call. Missing declarations do not earn negative credit.

| Each layout, scored separately | 108 | 112 | Minimum breadth goal |
|---|---:|---:|---:|
| Eight expected definitions | 29/40 | 29/40 | 39/40 |
| Exact selected calls | 55/120 | 57/120 | — |
| Complete projects | 13/40 | 14/40 | 29/40 |

Only Rust changed, in both competing-name and distinct-name layouts.
This gain comes from the lint fix in 111. Neither layout exercises the
new package paths. Do not pool the two layouts or count this as an
independent release evaluation. Run `cd benchmarks && python3 -m unittest
test_edit_guards` to check the retained score identities.

## Header visibility

[Decision](../docs/adr/144.md) · [Per-case comparison](header-calls-v113.jsonl)
· [Breadth results](breadth-v113.csv).

We compiled and linked the 12 synthetic review cases on ARM64 macOS
with Apple Clang 21.0.0. LLVM IR confirmed the callee of each direct call.
The local test did not run the executables. The reviewer's Linux execution
is separate evidence. We checked every caller's destination name, path
and multiplicity, including the competing static function.

| Two targets per program | 112 | 113 | Each pinned CG |
|---|---:|---:|---:|
| Global inline prototypes | 8/8 | 8/8 | 8/8 |
| Global declarations in a header | 0/8 | 8/8 | 8/8 |
| Explicit C++ namespace, both placements | 0/8 | 8/8 | 8/8 |

No extra selected destinations. All 12 upgrades matched clean builds.
The first candidate missed cases where the provider included the header.
A qualified name inside sizeof also incorrectly suppressed two evaluated
calls. The final candidate passed 64 edit states across C, C++ and a
named namespace, including header removal, conflicting signatures,
shadowing, repeated calls, mismatched includes and duplicate providers.
The 211-file comparison and diagnostics remain unchanged.

On the same 80 manifests as the [112 replay](#breadth-against-the-independent-development-set),
each layout rose from 14 to **16/40** complete projects and from 57 to
**61/120** exact calls. Only C and C++ changed. Symbol coverage is
still 29/40. The improvement does not establish parity with CBM.

```sh
python3 benchmarks/header_calls.py --archive "$HOME/Downloads/Bloodgraph-108-Evidence.zip" \
  --baseline-dir "$V112" --bin-dir dist --builds "$BUILDS" --node "$NODE24" \
  --evidence "$OUT/ir"
python3 tests/test_contracts.py -k header_linkage
```

## PHP function imports

On macOS ARM64, PHP 8.6.1 OPcache compiled the review's three files
individually without executing them. Pre-optimization instructions
identify the required file, the local function and both names under
`Tariff`. The parameter read contains no call. The [harness](php_calls.py)
checks the archive hash and all six input hashes, verifies the compiler
output, then counts every call row by caller and destination in the
three files. [Raw comparison](php-calls-v115.jsonl):

| Engine | Duplicate name | Distinct names | Extra calls |
| --- | ---: | ---: | ---: |
| Bloodgraph 114 | 1/3 | 1/3 | 0 |
| Bloodgraph 115 | 3/3 | 3/3 | 0 |
| CodeGraph release pin | 2/3 | 3/3 | 1 |
| CodeGraph development pin | 2/3 | 3/3 | 1 |

Both pins linked `ask_shared` to `Other\zone_rate` in the duplicate
layout. PHP selected `Tariff\zone_rate`. The [80-row replay](breadth-v115.csv)
changed only PHP against 114, whose scores were identical to
[113](breadth-v113.csv). Each layout rose from 16 to 17 complete projects
and 61 to 63 exact calls out of 120. Full symbol coverage stayed at 29/40.

The first candidate passed this comparison but missed a comma-list
alias and a fully qualified local call. It linked a call before its load
and another despite a conflicting declaration rejected by PHP. All four
now have regression checks. Four isolated 114→115 upgrades, covering
both file orders in each layout, added exactly the two expected calls
and matched clean builds. The CLI, MCP and live SDK checked the real
provider and a namesake, including deletion. CLI and MCP checked
restoration. These checks do not qualify arbitrary PHP dependency graphs.

To reproduce with the format 108 archive, PHP CLI with OPcache under
`-n`, Node 24, pinned builds and the two binary pairs, use a new
evidence directory:

```sh
python3 -B benchmarks/php_calls.py --archive "$ARCHIVE" --node "$NODE24" \
  --builds "$BUILDS" --baseline-dir "$V114" --bin-dir "$V115" \
  --evidence "$OUTPUT/php-ir"
python3 -B tests/php_clients.py --node "$NODE24"
```

The comparison emits observations including misses. The client test
uses the current checkout's built binaries and matching Node SDK.

## Objective-C class messages

The [Clang replay](objc_calls.py) checks the format 108 archive hash
and individual hashes of all four files in both layouts. It parses
each translation unit without executing any program. The AST identifies
the class receiver, selector, visible declaration and corresponding
implementation body. The negative control reads a same-named integer.
The [full call multisets](objc-calls-v116.jsonl) include path, caller,
destination and multiplicity.

| Engine | Duplicate selector | Distinct selectors | Extra calls |
| --- | ---: | ---: | ---: |
| Bloodgraph 115 | 1/3 | 1/3 | 0 |
| Bloodgraph 116 | 3/3 | 3/3 | 0 |
| CodeGraph release pin | 3/3 | 3/3 | 0 |
| CodeGraph development pin | 3/3 | 3/3 | 0 |

All four isolated upgrades (two layouts × two creation orders) added
only the expected two calls and matched clean indexes. In the
[80-row matrix](breadth-v116.csv), only Objective-C changed from
[115](breadth-v115.csv). Each layout rose from 17 to 18 complete
projects and 63 to 65 exact calls out of 120. Full symbol coverage
stayed at 29/40. The shared comparison runner also reproduced the
previous PHP results byte for byte with the same binaries.

The first candidate misread two instance receivers in a loop and
a catch block as classes. It also missed a valid class message after
an inner binding went out of scope. The next candidate linked
`rate::` to `rate:` because the second parameter had no label.
Clang distinguished the receivers and selectors. Four permanent
contracts now check 22 graph states against rebuilds, including
header removal, selector arity, categories, ambiguous implementations,
signature conflicts, shadowing and separate directories. An isolated
CLI, MCP and live SDK check also exercised class selection and removal.
These results do not prove which method runs after dynamic replacement.

Use the original format 108 archive, Clang, Node 24, both pinned builds
and the 115/116 development binary pairs. Choose a new evidence path:

```sh
python3 -B benchmarks/objc_calls.py --archive "$ARCHIVE" --node "$NODE24" \
  --builds "$BUILDS" --baseline-dir "$V115" --bin-dir "$V116" \
  --evidence "$OUTPUT/objc-ast"
python3 -B tests/test_contracts.py -k test_objc
```

The first command reports observations for all builds, including misses.
The second tests the built pair in this checkout.

### Selector identity in depth-v116.csv

[The 116 matrix](depth-v116.csv) has four more differences per pin
than 115. All four are opposite sides of two relationships in
`__tests__/fixtures/kernel-parity/torture.m`. At lines 89 and 184 the
second parameter has no label. Clang parsed the isolated declaration
and body as `setValue::`. Both pins and 115 used `setValue:`.
The method ID changed from `49fe5a67…` to `6948d990…`. A separate
one-file replay confirmed the same containing class, `TortureObject`,
and the same call to `handlerA` at line 185 on all four builds.

The [ledger](depth-reviews.csv) records these as reference selector
errors, not recovered or lost calls. The 1,888 differences include
709/699 unresolved against release/development and six unsupported
per pin. Strict review remains blocked. Recreate the matrix and
differences with the pinned development fixtures, then run
`python3 benchmarks/depth_review.py differences.csv --matrix benchmarks/depth-v116.csv --strict`.
Use the ledger from the matching revision for previous matrices.

## OCaml compilation units

The [replay](ocaml-calls-v117.jsonl) checks every directed call in each
three-file project. OCaml 5.5.2 identified one application of the local
function and two of functions in `Paints`. The last function reads its
parameter, not the same-named local function. The second provider has
either a duplicate name or a distinct name.

| Engine | Files per layout | Definitions | Duplicate calls | Distinct calls | Extra calls |
|---|---:|---:|---:|---:|---:|
| Bloodgraph 116 | 0/3 | 0/8 | N/A | N/A | N/A |
| CodeGraph release | 0/3 | 0/8 | N/A | N/A | N/A |
| CodeGraph development | 0/3 | 0/8 | N/A | N/A | N/A |
| Bloodgraph 117 | 3/3 | 8/8 | 3/3 | 3/3 | 0 |

No discovery is a coverage failure, not a measured zero false-positive
rate or a comparable timing. In the [80 rows](breadth-v117.csv), only
OCaml changed [since 116](breadth-v116.csv). Each layout improved from
18 to 19 complete projects, 29 to 30 full symbol sets and 65 to 68
exact calls. The CBM targets are 29 complete and 39 full symbol sets,
not a claim of equivalent behavior on the other projects.

Reproduce with Node 24, both pinned builds, matching Bloodgraph pairs,
OCaml 5.5.2 and a fresh evidence directory. The harness verifies the
archive hash and each source hash, reads literal data without running
the archive scripts and typechecks copies outside the indexed trees.

```sh
python3 -B benchmarks/ocaml_calls.py --archive "$ARCHIVE" --node "$NODE24" \
  --builds "$BUILDS" --baseline-dir "$V116" --bin-dir "$V117" \
  --evidence "$OUT/typed" > "$OUT/ocaml.jsonl"
python3 -B tests/test_contracts.py -k test_ocaml
```

The first working build passed both layouts but failed a new scope
control. It attributed an uncalled nested function's call to its parent
and missed four valid sites involving parentheses and module scope.
The final worker passed the corrected control, including provider rename
and restoration. This does not establish support for nested functions
as independent callers. [ADR 148](../docs/adr/148.md) records the costs
and boundaries.

## Tcl script visibility

[Format 118](tcl-calls-v118.jsonl) found 8/8 definitions and 3/3
expected calls with no extras on each layout. Format 117 and both
CodeGraph pins indexed 0/3 files on each. Missing discovery is a
coverage failure. It does not yield comparable call latency or precision.

The caller sources `paints.tcl`, not `archive.tcl`. Tcl 8.5.9's
`Tcl_ParseCommand` identified a local command substitution, two absolute
commands in `::paints`, and the variable read `$amber`. The latter
must not generate a call. The [parser control](tcl_tokens.c) checks
tokens without evaluating code. The expected destinations are based
on literal source and namespace declarations, not runtime traces.

Only Tcl changed in the [80 rows](breadth-v118.csv) versus
[117](breadth-v117.csv). Per layout, complete projects rose 19→20,
full symbol sets 30→31 and exact calls 68→71. The remaining CBM breadth
gaps are nine complete projects and eight full symbol sets.

Use the hash-matched format 108 archive, Node 24, both pinned builds,
and both Bloodgraph pairs. The parser check requires a C compiler, Tcl
headers and `-ltcl` (tested on macOS ARM64). Use a new output directory.

```sh
python3 -B benchmarks/tcl_calls.py --archive "$ARCHIVE" --node "$NODE24" \
  --builds "$BUILDS" --baseline-dir "$V117" --bin-dir "$V118" \
  --evidence "$OUT/tokens" > "$OUT/tcl.jsonl"
python3 -B tests/test_contracts.py -k test_tcl
```

The first working build passed both layouts but rejected three valid
files in a separate CLI/MCP/SDK replay. They lacked final newlines.
The second fixed EOF but still rejected semicolons next to command
words. The final candidate passed the client replay (including provider
removal and restoration) and four contracts covering these failures,
physical positions, ambiguity and damaged input. The [worker](../docs/adr/149.md)
grew from 102,471,584 to 102,591,616 bytes (+120,032). These are macOS
development executables, not RSS, index storage or distribution sizes.

## Bash script visibility

[Format 119](bash-calls-v119.jsonl) recovers all 8 definitions and
3 directed calls per layout without extras. 118 and both CodeGraph pins
discover 0/3 files. That is a coverage gap, not a comparable speed result.
Only Bash changed in the [80 rows](breadth-v119.csv) versus
[118](breadth-v118.csv). Each layout improved from 20 to 21 complete
projects, 31 to 32 full symbol sets and 71 to 74 exact calls.

The script sources `./tariff.sh`, not `other.sh`. A variable named
`zone_rate` is not a call. The review files were parsed with
`/bin/bash --noprofile --norc -n` in an empty environment, not run.
The expected targets come from the source. A separate hand-written
runtime control exercised local calls, command substitution, an explicit
provider, an unloaded duplicate and a variable read. The shell trace
selected the provider and printed the variable without another call.

Use the format 108 archive, Node 24, both pinned builds and the two
development pairs. Choose a new evidence path.

```sh
python3 -B benchmarks/bash_calls.py --archive "$ARCHIVE" --node "$NODE24" \
  --builds "$BUILDS" --baseline-dir "$V118" --bin-dir "$V119" \
  --evidence "$OUT/syntax" > "$OUT/bash.jsonl"
python3 -B tests/test_contracts.py -k test_bash
```

The measured worker grew from 102,591,616 to 103,987,600 bytes.
This measures executable size only. See [ADR 150](../docs/adr/150.md)
for resolution limits and the [114 Quickcheck replay](QUICKCHECK.md)
for a separate check on the same fixtures.

## Lua and Luau tables

Format 121, macOS ARM64. The [full call comparison](lua-calls-v121.jsonl)
uses the same three files per language as each format-108 review
layout. It checks caller and destination paths and names with
multiplicity. Each row holds separately in both layouts.

| Language | 120 | 121 | CodeGraph release pin | CodeGraph development pin |
|---|---:|---:|---:|---:|
| Lua | 1/3 | 3/3 | 1/3 | 1/3 |
| Luau | 1/3 | 3/3 | 1/3 | 1/3 |

No extra calls. All engines found the local call. Only 121 matched
the two exported functions in each language, including the duplicate
name with a different provider. A value read remained a noncall.
The [breadth panel](breadth-v121.csv) gained two projects and four
calls in each layout. All other rows matched 120, which matched 119.
The [portable kit](QUICKCHECK.md) confirmed the same changes.

The [harness](lua_calls.py) reads literal fixture data from the
hash-checked ZIP and checks every file hash. It compiles, but does not
execute, the samples. Lua 5.5.1 shows two field reads followed by
`TAILCALL` and one without a call. [Luau 0.703](https://github.com/luau-lang/luau/tree/c33adf13ed76302c293c442ab13fc84874c53ea5)
shows `GETTABLEKS` then `CALL` for the two calls and `RETURN` for the
value. Provider listings store the two closures in table fields.
This checks call syntax and exports. It does **not** prove which file
a particular runtime loads. See [module assumptions](../docs/adr/152.md).

With both compilers on PATH, Node 24, matching pairs and both built
pins, use a fresh evidence directory. The first nine lines of JSONL
are Lua and the next nine are Luau. Each group starts with its hashes.

```sh
python3 -B benchmarks/lua_calls.py --archive "$REVIEW108" \
  --baseline-dir "$V120" --bin-dir "$V121" --builds "$BUILDS" \
  --node "$NODE24" --evidence "$OUT/ir" > "$OUT/lua.jsonl"
python3 -B tests/test_contracts.py -k test_lua_
```

Set `REVIEW108` to the 108 evidence ZIP. Run contracts from a checkout
with the 121 pair in `dist/`. The initial worker passed these small
projects but mislinked three additional Luau sites. [The regression
record](../docs/BLOCKERS.md#luau-path--29--ambiguous-sibling-modules)
covers the rejected worker. Retained local evidence: `.build/lua121/`.

## Kotlin and Scala objects

Format 122 on macOS ARM64. Each format-108 project contains a local
call, two object calls and a noncall. In each layout both languages
went from **1/3 to 3/3** with no extra calls, matching both CodeGraph
pins. The second layout renames the decoy. [Full directed call
multisets](jvm-objects-v122.jsonl) and the [40-project panel](breadth-v122.csv)
preserve the other rows. Four upgrades matched clean rebuilds.

The [separate scope projects](../tests/fixtures/jvm) incorporate a
commented argument list, an overload, an import alias and three
instance receivers. The compiler invokes the object for the first
three and `Tariff.rate` for the parameter, local binding and implicit
receiver. These are JVM bytecode destinations, not runtime traces.

| [Exact targets / 6, extra rows](jvm-scope-v122.jsonl) | 121 | 122 | Release pin | Development pin |
|---|---:|---:|---:|---:|
| Kotlin alone | 0, 0 | 3, 0 | 3, 3 | 3, 3 |
| Scala alone | 0, 0 | 3, 0 | 2, 3 | 2, 3 |
| Kotlin in combined tree | 0, 0 | 3, 0 | 3, 3 | 3, 3 |
| Scala in combined tree | 0, 0 | 3, 0 | 1, 4 | 1, 4 |

In the combined tree both pins linked Scala's `shadow` to a Kotlin
method. The two compilations are independent; putting the files
together tests collisions, **not** working mixed-JVM interop.
Bloodgraph still misses all three instance targets in each language.
Do not score these omissions as correct negatives. Both pins and the
first 122 candidate picked the wrong overload for a comment inside
empty parentheses. [The regression](../docs/BLOCKERS.md#jvm-arity--29--comments-counted-as-arguments)
now checks the exact declaration line.

### Reproduce the JVM checks

Use a disposable build area, JDK 27 (`java` and `javap` on PATH),
Node 24, built pins and paired binaries. Download the [listed Maven
artifacts](jvm-compilers.urls) into `$JVM_TOOLS/jars/` and verify
[SHA-256](jvm-compilers.sha256) before using them. The diagnostic
uses Kotlin 2.3.20 and Scala 2.13.18. Nothing is installed. Run the
following offline. Use the 108 review ZIP and a new output directory.

```sh
export JVM_TOOLS
mkdir "$OUT"
python3 -B benchmarks/jvm_objects.py --archive "$REVIEW108" --evidence "$OUT/ir" \
  --baseline-dir "$V121" --bin-dir "$V122" --node "$NODE24" --builds "$BUILDS" > "$OUT/objects.jsonl"
python3 -B benchmarks/jvm_scope.py --baseline-dir "$V121" --bin-dir "$V122" \
  --node "$NODE24" --builds "$BUILDS" > "$OUT/scope.jsonl"
python3 -B tests/test_contracts.py -k test_jvm_objects
```

[The compiler check](jvm_objects.py) accepts only the pinned ZIP and
the local fixtures. It disassembles compiled methods without running
the Kotlin or Scala programs. An early harness grouped the last method
of one class with the first of the next. The corrected parser separates
method headers. [The graph comparison](jvm_scope.py) checks caller,
destination, declaration line and multiplicity. For the contracts,
put the 122 pair in the test checkout's `dist/`. Raw local evidence:
`.build/jvm122/{verified,mixed,check}/`.

## Declared JVM receivers

The [format-123 scope comparison](jvm-scope-v123.jsonl) uses the same
source hashes and verified Kotlin and Scala disassembly as the
[format-122 controls](#kotlin-and-scala-objects). No expectation was
regenerated from Bloodgraph output. Both pins were rerun. Cells show
matched targets out of six and extra calls.

| Layout | 122 | 123 | Release pin | Development pin |
|---|---:|---:|---:|---:|
| Kotlin alone | 3, 0 | 6, 0 | 3, 3 | 3, 3 |
| Scala alone | 3, 0 | 6, 0 | 2, 3 | 2, 3 |
| Kotlin in combined tree | 3, 0 | 6, 0 | 3, 3 | 3, 3 |
| Scala in combined tree | 3, 0 | 6, 0 | 1, 4 | 1, 4 |

In each language `shadow`, `masked` and `bill` now select the declared
instance method on line 7, not the object overload on line 3 or 4.
The combined tree repeats the same cases to detect collisions. It does
not double the sample or verify JVM interop. Six upgrades across these
three trees and two creation orders preserved all earlier edges and
matched clean rebuilds. The 80 breadth rows did not change. Six
language-depth exports still matched 122; strict review remains open.

To reproduce, use the [JVM compiler check](#reproduce-the-jvm-checks)
on unchanged fixtures. Then run offline in disposable storage:

```sh
python3 -B benchmarks/jvm_scope.py --baseline-dir "$V122" --bin-dir "$V123" \
  --node "$NODE24" --builds "$BUILDS" > "$OUT/scope123.jsonl"
python3 -B tests/test_contracts.py -k test_jvm_objects
```

Use the format-123 pair in the contract checkout. The tests switch
class providers, remove and restore fields, introduce a competing
owner, and check mutable and ambiguous receivers. Some negative
inputs deliberately lack a valid binding; they are not positive
compiler evidence. Raw local evidence: `.build/instances123/`.

## Perl package calls

[Decision](../docs/adr/155.md) · [Directed comparisons](perl-calls-v124.jsonl) ·
[Breadth](breadth-v124.csv) · [Audit](perl_calls.py)

On macOS ARM64, format 123 and both pinned CodeGraph builds discovered
none of the three Perl files. Format 124 found all eight declarations
and exactly three calls, including both destinations in the loaded
module. The scalar read produced no call. Results held with and without
a duplicate function name. These are two layouts of one project, not
six independent questions. No reference latency is comparable here.

An independent [fixture](../tests/fixtures/perl/basket.pl) uses package
blocks, a nested module, a quoted name and a saved reference. System
Perl 5.34.1 traced six calls within the tested bodies, including two
identical destinations on one line. The four contract tests also cover
load cycles, lexical masking, competing packages, changed roots, malformed
input, provider deletion and recovery. Each edit was checked against a
clean index. Three tests failed on 123. A fourth caught a missing explicit
ampersand call through a literal library directory on the first attempt.
An unintended Cargo lockfile refresh changed unrelated pins in that build.
It was discarded. Only the new grammar was added to the retained lockfile.

With the reviewed 108 archive, pinned builds, matching binary pairs,
Node 24 and system Perl on macOS, use disposable output paths:

```sh
python3 -B benchmarks/perl_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V123" --bin-dir "$V124" \
  --evidence "$OUT/perl" > "$OUT/perl.jsonl"
python3 -B tests/test_contracts.py -k test_perl_
```

The audit executes only hash-checked in-tree Perl fixtures and its own
probe. Review inputs are parsed as data. It reports differences; inspect
each output row. Both layouts of the 40-project panel gained just Perl.
The six separate depth exports stayed byte-identical to 123. Strict
review still blocks release: 709/699 unresolved and six unsupported per
pin. Evidence: `.build/perl124/evidence.json`, measured pair `second`.

## Clojure namespace calls

[Decision](../docs/adr/156.md) · [Directed comparison](clojure-calls-v125.jsonl) ·
[Breadth](breadth-v125.csv) · [Trace](clojure-trace.out)

On macOS ARM64, format 124 and both pinned CodeGraph builds discovered
none of the three Clojure files. Format 125 found eight definitions and
3/3 expected calls with no extras in each layout. A parameter read is
not a call. The decoy rename tests collision handling, not independent
coverage. Do not compare elapsed time against an empty index.

A separate [cart fixture](../tests/fixtures/clojure/src/ledger/cart.clj)
exercises two arities, private and public functions, a referred name,
duplicate calls on one line, sequential binding and quoted data.
Clojure 1.12.2 on OpenJDK 27.0.1.1 traced eight nested invocations from
five entries. These correspond to seven static sites: the tax call in
charge executes twice. The graph preserved both calls to floor-price.
Four upgrades matched rebuilds and retained existing Python facts.

To repeat, use the reviewed 108 archive, pinned references, Node 24,
matching pairs and a new output directory. In a separate disposable
directory copy `tests/fixtures/clojure/src`, the [probe](clojure_trace.clj)
and the [hash list](clojure-trace.sha256). Put the three named Maven
Central jars under `jars/` and no other files on the classpath. Verify
the inputs before running the probe. Never run unrelated project code.

```sh
python3 -B benchmarks/clojure_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V124" --bin-dir "$V125" \
  --evidence "$OUT/clojure" > "$OUT/clojure.jsonl"
python3 -B tests/test_contracts.py -k test_clojure_
(cd "$TRACE" && shasum -a 256 -c clojure-trace.sha256 && \
  java -Xmx128m -cp 'jars/*:src' clojure.main clojure_trace.clj >actual)
cmp "$TRACE/actual" benchmarks/clojure-trace.out
```

The archive is data only. Review each comparison row. The first
candidate read nested value fields at the root and failed both
contracts. The retained build walks named root children. All six
separate depth exports stayed byte-identical to 124. Strict review
still fails. Local evidence: `.build/clj125/evidence.json`, pair `second`.

## Zig module calls

[Decision](../docs/adr/157.md) · [Directed comparison](zig-calls-v126.jsonl) ·
[Breadth](breadth-v126.csv) · [Audit](zig_calls.py)

On macOS ARM64, format 125 and both pinned CodeGraph builds discovered
none of the three reviewer files. Format 126 found all eight expected
declarations, the three expected calls and no extras in each layout.
The local value read produced no call. A decoy rename tests one form
of collision, not a second independent sample. There is no comparable
speed measurement against empty indexes.

For a separate [four-file project](../tests/fixtures/zig/main.zig),
Zig 0.15.2 emitted nine direct application calls in debug LLVM IR.
Bloodgraph matched the directed multiset exactly. This includes two
calls on one line, two different price modules, a local import, an
inline import and a public forwarded function. A saved value is not a call.
Making the provider private caused Zig to reject the forwarding alias.
The contracts check line numbers, conflicts, cycles, scope, arity,
provider removal, diagnostics and recovery against fresh indexes.

To reproduce, copy only the trusted fixture to a disposable directory.
Use matching binary pairs, both pinned builds, Node 24, the reviewed
108 archive, absolute paths and an empty output directory. We checked
the [macOS ARM64 compiler](https://ziglang.org/download/0.15.2/zig-aarch64-macos-0.15.2.tar.xz)
archive against SHA-256 `3cc2bab367e185cdfb27501c4b30b1b0653c28d9f73df8dc91488e66ece5fa6b`.
Run the compiler offline, without building any other project.

```sh
cp -R tests/fixtures/zig "$OUT/src"
(cd "$OUT/src" && ZIG_GLOBAL_CACHE_DIR="$OUT/cache" ZIG_LOCAL_CACHE_DIR="$OUT/local" \
  "$ZIG" build-obj main.zig -O Debug -fllvm -fno-emit-bin -femit-llvm-ir=out.ll)
gzip -c "$OUT/src/out.ll" > "$OUT/out.ll.gz"
python3 -B benchmarks/zig_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V125" --bin-dir "$V126" \
  --ir "$OUT/out.ll.gz" --evidence "$OUT/zig" > "$OUT/zig.jsonl"
python3 -B tests/test_contracts.py -k test_zig_
```

The audit compares named fixture calls, not compiler runtime helpers.
Inspect all output rows. The first build failed on an untyped SQLite
value. A test then used invalid C-style block comment syntax. The
parser correctly diagnosed it. The corrected test uses a Zig line
comment. All six depth exports stayed byte-identical to 125.
Local evidence: `.build/zig126/evidence.json`, measured pair `second`.
The first local scan flagged a fixture digest beside `billing/api.zig`.
The [report](zig-calls-v126.jsonl) now labels paths and SHA-256 values
separately. A rerun retained all hashes and answers. Supplemental
evidence: `.build/zig126-report/evidence.json`.

## Fortran module calls

On macOS ARM64, [format 128](fortran-calls-v128.jsonl) recovered
3/3 calls without extras in each archived layout. Format 127 and both
CodeGraph pins indexed zero Fortran files. The [80 rows](breadth-v128.csv)
changed only for Fortran, including a correctly recognized noncall.
All six separate CodeGraph depth exports were unchanged.

The independent [cart](../tests/fixtures/fortran/cart.f90) and
[rates](../tests/fixtures/fortran/rates.f90) fixture checks eight
procedure calls. GNU Fortran 15.3 lowered two same-line aliases to
Fee, retained the subroutine call and nested argument, treated the
dummy array as data and selected the internal fee in nested.
Removing Fee from the public list rejected all three imports.
The first worker incorrectly chose the module function inside nested.
The corrected worker matched all eight sites, with no extras.
Nine fixture states matched clean rebuilds, including duplicate
providers, missing and malformed source, privacy and restoration.

Reproduce with a disposable output directory and only these trusted
compiler inputs. The local run used the GNU front end f951 from
conda-forge osx-arm64 gfortran_impl_osx-arm64-15.3.0-hc97e033_10
(package SHA-256 `5844de4295f2df37521e91b5de6580abb19201194a07aa42c1b999ff33789882`).
The LFortran alternative lacked a required xeus library and supplied
no evidence. Use the same input archive and pins as for Zig.

```sh
cp tests/fixtures/fortran/*.f90 "$OUT/"
(cd "$OUT" && for unit in rates cart; do
  "$F951" "$unit.f90" -quiet -ffree-form -fdump-tree-original="$unit.tree" -o /dev/null || exit 1
done)
python3 -B benchmarks/fortran_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V127" --bin-dir "$V128" \
  --evidence "$OUT/fortran" > "$OUT/fortran.jsonl"
python3 -B tests/test_contracts.py -k test_fortran_
```

Inspect the compiler dumps and compare call identities, not just totals.
The adapter handles free-form module procedures in .f90, .f95, .f03,
.f08 and .f18 files and uppercase equivalents. Preprocessor directives
or syntax errors trigger a partial-result warning. Main programs,
fixed form, generic interfaces, re-exports, optional arguments and
type-bound dispatch are not qualified. Never infer absence of callers
from successful parsing. Local evidence: `.build/fortran128/evidence.json`
(measured pair `second`, compiler dumps in `refine`).

## Elixir module calls

On macOS ARM64, [format 129](elixir-calls-v129.jsonl) recovered
3/3 calls without extras in each archived layout. Format 128 and
both CodeGraph pins indexed zero Elixir files. Only Elixir changed
in the [80-row panel](breadth-v129.csv).

The [trusted cart](../tests/fixtures/elixir/cart.ex) and
[rates](../tests/fixtures/elixir/rates.ex) control matched nine direct
calls, including overloads, imports, repeated sites and pipeline inputs.
Compare compiler events **and** the [BEAM instructions](elixir-trace.out).
The line 11 capture appears in a remote compiler event, but there is
no direct invocation. Ignore compiler-generated metadata functions.
An initial disassembler assumed every instruction was a tuple. The
corrected probe skips atoms such as `:return`. All ten edit states
matched clean rebuilds, including alias redirection, privacy, malformed
input, provider loss, duplicate modules and restoration.

Use only the trusted fixture in a new disposable directory with a
separate home, no network and the pinned tools. Compiling Elixir can
execute code. Never compile the review ZIP. The macOS ARM64 replay used
[Erlang/OTP 29.2.1](https://github.com/erlef/otp_builds/releases/tag/OTP-29.2.1)
(SHA-256 `2b72de90a233f581f3abd9da0d2e3688b4adcbd43933a49cf6c129b8c7212c9e`)
and [Elixir 1.20.5 for OTP 29](https://github.com/elixir-lang/elixir/releases/tag/v1.20.5)
(SHA-256 `f424d6f0bb710a1d4898f2645d8ad6cab3f5eab8d71848c0dda2579d3a8e8a06`).
Use the same archive and reference builds as the Fortran comparison.

```sh
cp tests/fixtures/elixir/*.ex "$OUT/"
cp benchmarks/elixir_trace.exs "$OUT/trace.exs"
(cd "$OUT" && ERL_FLAGS="+S 2:2" elixir trace.exs > trace.out)
diff benchmarks/elixir-trace.out "$OUT/trace.out"
python3 -B benchmarks/elixir_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V128" --bin-dir "$V129" \
  --evidence "$OUT/elixir" > "$OUT/elixir.jsonl"
python3 -B tests/test_contracts.py -k test_elixir_
```

This checks direct calls inside explicit top-level modules. Macro
expansion, default arguments, multiple clauses, dynamic receivers,
nested modules and local import changes can leave missing edges.
Local evidence: `.build/elixir129/evidence.json` (measured pair `first`).

## Julia module calls

On macOS ARM64, [format 130](julia-calls-v130.jsonl) recovered
3/3 relationships per layout, with no extras. Neither 129 nor the
CodeGraph pins indexed these Julia files. Only the two Julia rows
changed in the [80-row panel](breadth-v130.csv).

The [trusted cart](../tests/fixtures/julia/cart.jl) and included
provider yielded eight exact call sites. Compare the [typed compiler
output](julia-trace.out) with the source, including repeated calls.
Parameters and a local assignment resolved to identity in the
controls, not Rates.fee. In the [conflict control](../tests/fixtures/julia/conflict.jl),
Julia accepted A.cost(5) and rejected the unqualified call. The first
worker incorrectly matched by arity. Checking exports first fixed it.
Fourteen edit states matched rebuilds, including alias redirection,
conflicting modules, missing or malformed source and export changes.

Use only the [trusted inputs](julia-trace.sha256) for execution. The
offline oracle ran [Julia 1.10.10 for macOS ARM64](https://julialang-s3.julialang.org/bin/mac/aarch64/1.10/julia-1.10.10-macaarch64.tar.gz)
(SHA-256 `52d3f82c50d9402e42298b52edc3d36e0f73e59f81fc8609d22fa094fbad18be`).
Use a new empty directory, an absolute compiler path, an isolated
home and no network. Do not run reviewer source. Use the same review
archive and reference builds as the Elixir control.

```sh
cp -R tests/fixtures/julia "$OUT/src"
cp benchmarks/julia_trace.jl "$OUT/src/trace.jl"
(cd "$OUT/src" && HOME="$PWD" JULIA_DEPOT_PATH="$PWD/depot" JULIA_LOAD_PATH="@stdlib" \
  JULIA_NUM_THREADS=1 "$JULIA" --startup-file=no --history-file=no trace.jl > trace.out)
diff benchmarks/julia-trace.out "$OUT/src/trace.out"
python3 -B benchmarks/julia_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V129" --bin-dir "$V130" \
  --evidence "$OUT/julia" > "$OUT/julia.jsonl"
python3 -B tests/test_contracts.py -k test_julia_
```

The conflict warning on stderr is expected. This verifies selected
direct calls, not general Julia dispatch. Local evidence:
`.build/julia130/evidence.json` (pair `second`, oracle `confirm`).

## Haskell module calls

On macOS ARM64, [format 131](haskell-calls-v131.jsonl) recovered
3/3 calls without extras in each archived layout. Format 130 and both
CodeGraph pins indexed zero Haskell files. Only Haskell changed on
the [80-row panel](breadth-v131.csv).

The [trusted Cart fixture](../tests/fixtures/haskell/Cart.hs) and
[provider](../tests/fixtures/haskell/Billing/Rates.hs) matched eight
fully supplied applications. GHC's [renamed variables](haskell-names-v131.json)
also include a ninth reference: line 8 supplies only one argument to
combine. Its inferred result is a function. The four shadowed uses of
fee on lines 9–11 and 14 refer to locals, not Billing.Rates.fee.
Neither the partial application nor those four names produced a
false call. Nine edit states matched clean rebuilds, including
visibility changes, duplicate modules, syntax damage and recovery.

Only compile the trusted control, never the archive. Run offline in a
disposable directory with an isolated home and GHC 9.10.3. The local
[macOS ARM64 archive](https://downloads.haskell.org/~ghc/9.10.3/ghc-9.10.3-aarch64-apple-darwin.tar.xz)
had SHA-256 `9f50ddd87be5cb994c719402778d6c7fdd341934fd4fbc0fcc3ecb40d49f860c`.
Use the same reference builds and archive as the Julia control.

```sh
cp -R tests/fixtures/haskell "$OUT/src"
(cd "$OUT/src" && GHC_ENVIRONMENT=- "$GHC" -B"$GHC_LIB" --make -fforce-recomp -O0 \
  -fno-code -v0 -ddump-rn -ddump-rn-ast -ddump-tc -dsuppress-uniques Cart.hs > dump)
python3 -B benchmarks/haskell_names.py "$OUT/src/dump" > "$OUT/names.json"
diff benchmarks/haskell-names-v131.json "$OUT/names.json"
python3 -B benchmarks/haskell_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V130" --bin-dir "$V131" \
  --evidence "$OUT/haskell" > "$OUT/haskell.jsonl"
python3 -B tests/test_contracts.py -k test_haskell_
```

This is static binding evidence. No claim is made for runtime demand,
operators, guards, do notation, package resolution or re-exports.
Local evidence: `.build/haskell131/evidence.json` (pair `first`).

## Fsharp module calls

On macOS ARM64, [format 132](fsharp-calls-v132.jsonl) recovered
3/3 expected calls per archived layout without extras. Neither
131 nor either CodeGraph pin indexed these files. Only F# changed
in the [80-row panel](breadth-v132.csv).

The [trusted Cart fixture](../tests/fixtures/fsharp/Cart.fs) and
[provider](../tests/fixtures/fsharp/Fees.fs) matched eight direct
calls. The [.NET instruction trace](fsharp-trace.out) counts direct
calls from the two module types only. It preserves two pipeline
calls and excludes partial application, callback invocation and
local closures. The first worker missed a short module abbreviation.
Ten states now match rebuilds, including alias redirection with a
decoy module, private declarations, duplicates and damaged input.

Use the [macOS ARM64 .NET 8.0.416 SDK](https://builds.dotnet.microsoft.com/dotnet/Sdk/8.0.416/dotnet-sdk-8.0.416-osx-arm64.tar.gz)
(SHA-512 `0ec6b51625e8c3238174e1b2e8759ce1d64c06688aee9680662ffe2cdd2b0898e8c81d25c9d134a8995fb53ab2c3431270087fb079cf327ba8045091fbf19614`).
Use a new empty directory, isolated home and no network. Compile
only these trusted files in the stated order, never reviewer projects.
Use the archive and reference builds from the Haskell comparison.

```sh
cp -R tests/fixtures/fsharp "$OUT/src"
cp benchmarks/fsharp_inspect.fsx "$OUT/src/inspect.fsx"
fs="$DOTNET_ROOT/sdk/8.0.416/FSharp"
(cd "$OUT/src" && "$DOTNET_ROOT/dotnet" "$fs/fsc.dll" --target:library --targetprofile:netcore \
  --optimize- --out:Billing.dll Fees.fs Cart.fs && \
  "$DOTNET_ROOT/dotnet" "$fs/fsi.dll" --exec inspect.fsx > trace.out)
diff benchmarks/fsharp-trace.out "$OUT/src/trace.out"
python3 -B benchmarks/fsharp_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V131" --bin-dir "$V132" \
  --evidence "$OUT/fsharp" > "$OUT/fsharp.jsonl"
python3 -B tests/test_contracts.py -k test_fsharp_
```

This does not prove compile order or general project resolution.
Local evidence: `.build/fsharp132/evidence.json` (pair `second`).

## Erlang module calls

On macOS ARM64, [format 133 and both CodeGraph pins](erlang-calls-v133.jsonl)
matched 3/3 direct calls with no extras in each layout. Format 132
matched only the local call. Only Erlang changed in the [panel](breadth-v133.csv).

A separate [cart](../tests/fixtures/erlang/cart.erl) and
[rates](../tests/fixtures/erlang/rates.erl) control produced five
[direct BEAM calls](erlang-trace.out) with OTP 29.2.1. Format 132 found
one. Format 133 found all five. Neither the captured function nor the
variable receiver justified a direct call. Seven index states matched
rebuilds, including export removal, module rename, deletion, duplicate
provider and recovery. A conflicting-import fixture checks abstention,
not a valid program. The first disassembly script tried to read tuple
fields on the atom return; the corrected filter below excludes atoms.

With OTP 29.2.1 on PATH, use an empty disposable output directory.
Compile only the checked-in fixtures, not the supplied archive.

```sh
mkdir "$OUT/src"
cp tests/fixtures/erlang/*.erl "$OUT/src/"
(cd "$OUT/src" && erlc -Werror *.erl && erl -noshell -eval '
{beam_file,cart,_,_,_,Fs}=beam_disasm:file("cart.beam"),
[io:format("~p/~p ~p~n",[F,A,I]) || {function,F,A,_,Is} <- Fs, F =/= module_info, I <- Is, is_tuple(I), lists:prefix("call",atom_to_list(element(1,I)))],
halt().' > trace.out)
diff benchmarks/erlang-trace.out "$OUT/src/trace.out"
python3 -B benchmarks/erlang_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V132" --bin-dir "$V133" \
  --evidence "$OUT/erlang" > "$OUT/erlang.jsonl"
python3 -B tests/test_contracts.py -k test_erlang_
```

[ADR 164](../docs/adr/164.md) describes the scope. The six depth
exports did not change. Local evidence: `.build/erlang133/evidence.json`
(pair `first`).

## Pascal empty argument lists

On macOS ARM64, [format 134](pascal-mode-calls-v134.jsonl) matched
3/3 calls per layout. Format 133 and both CodeGraph pins matched
1/3. None added a wrong target. Only Pascal changed across the
[80 panel rows](breadth-v134.csv). The [replay](pascal_mode_calls.py)
reconstructs the units from literal inputs and checks all six hashes
without running the supplied helper.

The [separate orders unit](../tests/fixtures/pascal/mode/orders.pas)
exposed two independent problems. Format 133 missed all four
[compiler branches](pascal-mode-trace.out). Allowing the initial
ObjFPC mode directive recovered only the one-argument call.
The Pascal grammar omits the argument list node inside empty
parentheses. Counting that case as zero recovered all four calls,
including both calls on line 14. In the [inheritance control](pascal-inherited-trace.out),
the mode-only worker found 3/6 and the final worker 6/6.

Seven unit states test visibility, a conditional, a misspelled mode,
case, whitespace, removal of an import and restoration. The compiler
accepted the whitespace variant and rejected the misspelled-mode
fixture. The negative controls are abstention tests, not proofs that
all directives invalidate all calls.

Use the [Free Pascal 3.2.4 backend](#pascal-unit-visibility) and its matching
ARM64 RTL. Set FPC to the absolute directory containing ppca64, OUT to
an empty disposable directory and V133 and V134 to built pair directories.

```sh
cp tests/fixtures/pascal/mode/*.pas "$OUT/"
sed 's/inherited Step;/inherited Step();/g;s/inherited Size;/inherited Size();/' \
  tests/fixtures/pascal/dispatch/sample.lpr > "$OUT/sample.lpr"
(cd "$OUT" && "$FPC/ppca64" -n -Fu"$FPC/units/aarch64-darwin/rtl" -B -al -s orders.pas && \
  "$FPC/ppca64" -n -Fu"$FPC/units/aarch64-darwin/rtl" -Mdelphi -B -al -s sample.lpr)
grep -Ei '([[:space:]]bl[[:space:]]|^_ORDERS)' "$OUT/orders.s" | diff benchmarks/pascal-mode-trace.out -
grep -Ei '([[:space:]]bl[[:space:]].*TBASE|^_P.*TCHILD.*(STEP|SIZE))' "$OUT/sample.s" | diff benchmarks/pascal-inherited-trace.out -
python3 -B benchmarks/pascal_mode_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V133" --bin-dir "$V134" \
  --evidence "$OUT/pascal" > "$OUT/pascal.jsonl"
python3 -B tests/test_contracts.py -k test_pascal_mode_
python3 -B tests/test_routes.py -k test_pascal
```

[ADR 165](../docs/adr/165.md) records the limits. Local evidence:
`.build/pascal134/evidence.json` (pair `second`). The unsuccessful
mode-only build retains its source, logs and hashes, not its executables.

## C# and VB module calls

On macOS ARM64, format 134 and [format 135](dotnet-calls-v135.jsonl)
indexed the same three files per project. For C# and VB.NET separately,
134 found 1/3 and 135 found 3/3 in each layout, with no extras. Both
CodeGraph pins found 3/3. Only these two languages changed across
[80 panel rows](breadth-v135.csv).

### Separate compiler controls

Roslyn from .NET SDK 8.0.416 compiled two small libraries per language.
The [IL trace](dotnet-il.out) records call and callvirt targets, not
execution. A virtual call's declaration is not its runtime destination.

| Source + matching Rates file | Static calls recovered | Other compiler targets still missing |
|---|---:|---|
| Cart.cs | 4/4 | IPrice.Fee × 1 |
| Cart.vb | 4/4 | IPrice.Fee × 1 |
| Hidden.cs | 0 expected, 0 added | IPrice.Fee × 3, Provider.Fee × 1 |
| Hidden.vb | 0 expected, 0 added | IPrice.Fee × 2 |

Format 134 missed all eight static calls. Format 135 matched all eight,
not all sixteen call instructions. Both repeated calls in each Twice
method survived. Capturing a method value did not count as a call.
Seven mixed-language edit states and four upgrades matched fresh graphs.

The first worker passed the panel but promoted four escaped local
receivers to static calls. It also lost six Razor containment edges
and added two diagnostics. The apparent improvement to 703/693
unresolved differences was a regression. The corrected worker
retains all six exports byte for byte against 134, including the
709/699 unresolved counts. [Decision and limits](../docs/adr/166.md).

### Reproduction

Use an absolute DOTNET_ROOT with SDK 8.0.416 and one .NET 8 reference
pack. The [script](dotnet_il.sh) builds and loads only these checked-in
fixtures in disposable storage. Do not substitute project assemblies.
Use a fresh OUT directory and the pinned reference builds.

```sh
bash benchmarks/dotnet_il.sh > "$OUT/dotnet-il.out"
diff benchmarks/dotnet-il.out "$OUT/dotnet-il.out"
python3 -B benchmarks/dotnet_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V134" --bin-dir "$V135" \
  --evidence "$OUT/net" > "$OUT/net.jsonl"
python3 -B tests/test_contracts.py -k test_dotnet_
```

Local evidence: `.build/dotnet135/evidence.json` (pair `second`).
The first Quickcheck wrapper stopped before execution because a
version substitution changed a digit in the expected archive hash.
The corrected runs used the original pinned checksum.

## Solidity named imports

On macOS ARM64, [the matched replay](solidity-calls-v136.jsonl)
went from 1/3 in format 135 to 3/3 in 136 in each layout, matching
both pins. The two recovered calls go to `Paints.sol`, not the decoy.
[All 80 rows](breadth-v136.csv) preserve the earlier positives and
noncalls. Both layouts use the same projects.

The separate [solc AST](solidity-oracle.json) identifies seven calls:
five library sites, including two identical calls on one line, and two
calls to a declared interface. The first worker still linked a provider
with a broken return expression. The second reported the error but
both workers incorrectly bound a named result to the library. Neither
failure was visible in the panel. The third matches all seven sites.
The three [contracts](../tests/test_contracts.py) compare 17 states
to rebuilds, including provider removal, alias and visibility edits,
ambiguous imports, shadowing, partial syntax trees and repairs.

The [depth matrix](depth-v136.csv) changes only the diagnostic count
from [v116](depth-v116.csv). Both pins report no warnings on the two
[affected files](diagnostics-v136.csv). In `broken-shapes.sol` the
import has no source; `broken-wide.sol` has non-ASCII identifiers.
Bloodgraph now warns on both while preserving 31 and 7 shared nodes,
respectively. The warning describes parser recovery, not compiler
rejection of every construct. The relationship inventory is unchanged:
709/699 unresolved and six unsupported per pin. [Scope and limits](../docs/adr/167.md).

To reproduce, use the format 108 evidence ZIP as `ARCHIVE`, the pinned
reference builds as `BUILDS`, both Bloodgraph binary directories, Node
24 and a fresh absolute output directory. The oracle verifies the pinned
compiler digest before loading it. Only the two checked-in sources go
to the compiler. No import callback, execution or deployment is needed.

```sh
curl -fsSL 'https://raw.githubusercontent.com/ethereum/solc-bin/gh-pages/bin/soljson-v0.8.30+commit.73712a01.js' -o "$OUT/soljson.cjs"
"$NODE24" benchmarks/solidity_oracle.cjs "$OUT/soljson.cjs" > "$OUT/oracle.json"
cmp "$OUT/oracle.json" benchmarks/solidity-oracle.json
python3 -B benchmarks/solidity_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V135" --bin-dir "$V136" \
  --evidence "$OUT/solidity" > "$OUT/solidity.jsonl"
python3 -B tests/test_contracts.py -k test_solidity_
```

Local evidence: `.build/solidity136/evidence.json` (pair `third`).

## R source environments

[Directed panel results](r-calls-v137.jsonl) on macOS ARM64, per
layout: 136 and each pinned CodeGraph build found 1/3; 137 found
3/3 with no extra targets. The two recovered calls went to
`tariff.R` in both layouts, even when another file defined the same
name. [All 80 rows](breadth-v137.csv) retain the earlier positives
and noncalls. This is a result for explicit environments, not a
general R comparison.

A separate [runtime control](r-environment-oracle.json) uses R 4.4.2
in WebR 0.4.4. It checks where functions were defined, observes five
return values, and checks quoted code, an exact member read and a
missing partial name. Two identical calls on one line produce 22;
the two possible tax functions return 9 and 102 on the same input.
A local alias selects the backup provider. The static graph has five
known call occurrences across four functions. It does **not** link
`hidden(bill)`: calling it with `other` demonstrates one possible
destination, not the only one. The runtime control does not measure
graph multiplicity. The [contracts](../tests/test_contracts.py) do.

Format 136 failed all three contracts. The first worker recovered
the panel calls but missed the local alias and still bound earlier
script calls to later assignments. The second withdrew three edges
after a provider broke without reporting incomplete input. The third
passes the 24 script, source and provider states, each compared with
a rebuild. General dynamic scope remains open. See [ADR 168](../docs/adr/168.md).

Use a disposable absolute `OUT` directory, the format 108 evidence
ZIP as `ARCHIVE`, both pinned builds and the two Bloodgraph binary
directories. The graph replay never evaluates archive code. The optional
runtime step uses only the three digest-checked synthetic sources
in a virtual filesystem. Run the latter offline after download; no
package installation or project startup scripts are needed.

```sh
python3 -B benchmarks/r_environment_calls.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V136" --bin-dir "$V137" \
  --evidence "$OUT/r" > "$OUT/r.jsonl"
python3 -B tests/test_contracts.py -k test_r_
curl -fsSL https://registry.npmjs.org/webr/-/webr-0.4.4.tgz -o "$OUT/webr.tgz"
echo "dd6a89863cdcb138b6125a8443a995e9e895401dc210ab0124c069dd5a4cfb75  $OUT/webr.tgz" | shasum -a 256 -c - &&
  tar -xzf "$OUT/webr.tgz" -C "$OUT" package/dist &&
  "$NODE24" benchmarks/r_environment_oracle.cjs "$OUT/package/dist" > "$OUT/oracle.json" &&
  cmp "$OUT/oracle.json" benchmarks/r-environment-oracle.json
```

Local evidence: `.build/r137/evidence.json` (pair `third`).

Only one warning per pin changes in the [depth matrix](depth-v137.csv).
The pinned `broken-shapes.R` contains stray closing brackets after
calls. Bloodgraph now [warns](diagnostics-v137.csv) but retains all 25
shared nodes and 25 outgoing relationships. The strict gate still has
709/699 unresolved differences and six unsupported per pin.

## Swift static receivers

Apple Swift 6.4.4 on macOS ARM64. Each cell shows **matching calls /
expected calls (+extra calls)**. The [site ledger](swift-static-v138.jsonl)
records caller, line, destination file, name and declaration line. Both
pins had identical results. These are development controls, not timing
or release measurements.

| Input | Format 137 | Format 138 | Each CodeGraph pin |
|---|---:|---:|---:|
| [Parameter, branch and type receivers](../tests/fixtures/swift-static) | 4/13 (+0) | 13/13 (+0) | 7/13 (+3) |
| [Same type, two roles](../tests/fixtures/swift-dual) | 0/4 (+0) | 4/4 (+0) | 2/4 (+1) |
| Original review, per layout | 1/3 (+0) | 1/3 (+0) | 3/3 (+0) |
| Package variant, per layout | 1/3 (+0) | 3/3 (+0) | 3/3 (+0) |

The two pins selected the static method instead of a shadowing value
inside the optional, guard and loop cases. In the dual fixture, they
sent `byValue` to the static method and missed a same-line instance
call. The Swift AST also shows an unapplied reference in `read`, not
a call. We compare multisets: the two identical calls in `twice` must
both survive.

The first candidate missed the last call in an arithmetic expression.
The second recovered that site but merged static and instance names.
The third [keeps separate roles](../docs/adr/169.md). Across 21 states,
including visibility changes, duplicate names, aliases, overloads and
manifest removal, incremental results matched clean rebuilds.

The original 108 review inputs retain their paths and hashes. The
package variant moves the caller and provider to `Sources/Core` and
the decoy to `Sources/Other` under a fixed literal manifest. File contents
are identical. Swift's compiler receives an explicit module list for
type checking. The bare indexers do not, so the two missing calls remain
a real gap. Do not substitute the enriched score in [Quickcheck](QUICKCHECK.md).

Use a fresh absolute output directory, the 108 evidence ZIP, both
pinned builds and matching binary pairs. The harness extracts only
hash-checked fixture text from the archive and never runs its scripts.
The compiler dumps typed ASTs into the evidence directory without
executing the Swift sources.

```sh
python3 -B benchmarks/swift_static.py --archive "$ARCHIVE" --builds "$BUILDS" \
  --node "$NODE24" --baseline-dir "$V137" --bin-dir "$V138" \
  --evidence "$OUT/swift" > "$OUT/swift.jsonl"
python3 -B tests/test_typed_dispatch.py -k test_swift_static
```

Local evidence: `.build/swift138/evidence.json` (pair `third`).

## Swift tuple invocations

Apple Swift 6.4.4 identifies the [two callees](fixtures/upstream135/slots.swift)
as tuple elements 0 and 1. They are values, not functions named
`.0` or `(operations().1)`. The [site ledger](swift-tuple-v139.jsonl)
shows those two names on format 138 and both CodeGraph pins. Format
139 preserves the two positional facts separately. **All four engines
resolve the same four direct calls** to `operations` and `input`.
Neither new edge resolution nor a speed gain follows from this fix.
Compare individual names, not raw table sizes: Bloodgraph keeps all
named references while CodeGraph's unresolved table omits resolved calls.

The extended test adds nested parentheses, a call on the result, a
method chain and a read. Four bad names on 138 became four positional
facts, with no change to the graph in either LF or CRLF upgrades.
Switching a slot, replacing it with a named call and restoring it all
matched clean builds. Eight other SwiftPM upgrades retained their rows.

Use fresh absolute evidence paths and the two pinned builds on a Mac
with Swift. The compiler type-checks only the fixed project fixture.

```sh
python3 -B benchmarks/swift_tuple.py --node "$NODE24" --builds "$BUILDS" \
  --baseline-dir "$V138" --bin-dir "$V139" --evidence "$OUT/tuple" > "$OUT/tuple.jsonl"
python3 -B tests/test_typed_dispatch.py -k test_swift_tuple
```

Local measurement: `.build/tuple139/evidence.json` (pair `first`).

## Cpp linkage aliases

On macOS ARM64, Clang 21 identifies seven aliases in the
[extended fixture](../tests/fixtures/linkage-aliases/aliases.cpp).
The [four-engine comparison](cpp-linkage-v140.jsonl) checks name,
kind and line. Both CodeGraph pins and format 139 recognized 3/7.
They missed Ticket and Other and treated Counter and Count as variables.
Format 140 recognizes 7/7 without false aliases. All four keep
`forward → serve` and the two variables with keyword-like names.
Nobody indexed the prototype `process` or the pointer `text` as a
symbol. This is not a full declaration coverage test.

On the [original fixture](fixtures/upstream135/aliases.cpp), 139 found
1/3 aliases, 140 found 3/3 and both found 3/3 with braces. Editing,
renaming and restoring a declaration matched clean rebuilds. Four
upgrades covered .cpp and .hpp with LF and CRLF. The first comparison
incorrectly required identical containment edges even for the new and
reclassified symbols. The corrected check requires exactly one file
edge for each declaration, the exact four alias corrections and no
change to any non-containment edge. No binary change was involved.

Use absolute paths to both native pairs and pinned CodeGraph builds.
Clang type-checks only the fixed fixture. Use a fresh output directory.

```sh
python3 -B benchmarks/cpp_linkage.py --node "$NODE24" --builds "$BUILDS" \
  --baseline-dir "$V139" --bin-dir "$V140" --evidence "$OUT/ir" > "$OUT/aliases.jsonl"
python3 -B tests/test_typed_dispatch.py -k test_cpp_linkage_aliases
```

Local evidence: `.build/aliases140/evidence.json` (pair `first`).

## Cpp file variables

On macOS ARM64, Apple Clang 21 reports eight direct file variables in
[forms.cpp](../tests/fixtures/cpp-variables/forms.cpp), including two on
one line. The [matched run](cpp-variables-v141.jsonl) found 0/8 on
format 140 and each CodeGraph pin, 8/8 on 141. All four resolved
`run → compute` at line 11 to the definition on line 10. Neither
prototype became a duplicate target. A prototype with no definition
still lacks a searchable declaration.

The [alias replay](cpp-linkage-v141.jsonl) added only the missing
pointer `text`. All seven aliases and the call on line 17 survived.
Changing a pointer into a prototype removed the variable. Tests also
covered an array, a reference, a local, a pointer-returning function,
a parameter hiding a file variable and a function-pointer call. No
edge to a variable was credited as runtime dispatch.

Four upgrades from 140 (.cpp and .hpp, LF and CRLF) added exactly nine
variables across both fixtures, their nine containment edges and nine
value markers. No old rows disappeared. Sync matched rebuild. Use
absolute paths to the binary pairs and pinned builds. Clang parses
only the fixed controls, without running the projects.

```sh
for check in cpp_variables cpp_linkage; do
  python3 -B "benchmarks/$check.py" --node "$NODE24" --builds "$BUILDS" \
    --baseline-dir "$V140" --bin-dir "$V141" --evidence "$OUT/$check" > "$OUT/$check.jsonl"
done
python3 -B tests/test_typed_dispatch.py -k test_cpp_file_variables
```

Local evidence: `.build/variables141/evidence.json` (pair `first`).

### Why agreement fell

The [141 matrix](depth-v141.csv) differs in **32/35** languages, up
from 31. The new family is CUDA: the candidate alone records the
file-scope `kScale` array on line 3 of `preparse-cpp.cu`. The two
new C++ relations are containment of `kRaw` and `build_number`.

The other change is Objective-C++. The splitter uses C++ declarations
to decide which items to leave to the Objective-C grammar. Without
the variables, 140 and both pins interpreted a vector on line 66 of
`objcpp-shapes.mm` as a function ending at line 155. It swallowed
unrelated top-level declarations. The pins assigned both construction
on line 138 and the message on 143 to that vector. Format 141 recovers
the three Bridge methods. Construction now belongs to `initWithValue:`.
It still misses `increment` in `record:forKey:` and two direct calls to
`shapes::detail::twice`. See [the issue and subsequent fix](../docs/BLOCKERS.md#objcpp-calls--29--missing-qualified-and-pointer-calls).

A separate [Clang-checked reduction](../tests/fixtures/cpp-variables/owner.mm)
reproduces the wrong owner on 140. Format 141 assigns the constructor
call to `Cart::reset` and keeps the following function at file scope
before and after renaming the variable. Full fixtures are source
evidence at the development pin, not standalone compiler projects.

Per pin the comparison added 26 differences and retired three. The
[ledger](depth-reviews.csv) reviews all 26 additions and two existing
misses. It counts 25 pin defects, a class-call versus instantiation
distinction and two Bloodgraph defects in these 28. The missing
`increment` edge has no correctly attributed counterpart in either
graph and is tracked separately. Strict review **fails**: 704/694
unresolved against release/development, two Bloodgraph defects and
six unsupported per pin. The raw comparison before adjudication
reported 732/722 unresolved. No performance credit is assigned.

## Cpp qualified calls

The [Clang control](cpp_calls.py) indexes [calc.cpp](fixtures/qualified141/calc.cpp)
and [calc.mm](fixtures/qualified141/calc.mm) in separate projects. It
follows Clang's declaration IDs from each call expression and checks
source locations. The [recorded rows](cpp-calls-v142.jsonl) include
every stored call in each file, not just the hits.

| Isolated input | Format 141 | Format 142 | Release | Development |
|---|---:|---:|---:|---:|
| C++ | 0/3 | 3/3 | 3/3 | 3/3 |
| Objective-C++ | 0/4 | 4/4 | 3/4 | 3/4 |

No extra calls on these fixtures. The two namespace calls target line 3;
the pointer parameter and the instance variable target line 7. Both
references miss the call from `Cart::cost`. Four upgrades (both extensions
with LF and CRLF) added only the expected calls and matched fresh indexes.

In the [142 matrix](depth-v142.csv), only the Objective-C++ rows changed.
The development fixture now has both calls to `shapes::detail::twice` and
the `increment` call inside `Bridge::record:forKey:` at line 143. The pins
attach the latter to the vector at 66. The constructor at 138 stays with
`initWithValue:`. The full fixture is source evidence, not a standalone
Clang project. See [ADR 173](../docs/adr/173.md) for the limits.

The first candidate lost 43 declarations in a content-detected C++ header.
The corrected worker restored all 43. Diagnostic files returned from 26
to 25. Compared with 141 the final run lost no declaration or call on the
reviewed fixtures. Graph differences remain in 32/35 languages.
Strict review still **fails**: 704/694 unresolved differences against
release/development and six unsupported per pin. The two previously
classified Bloodgraph defects per pin no longer appear in this ledger.
That does not establish zero defects in the unreviewed rows.

Run on a disposable host with Clang++, Node 24, both pinned builds and
the two worker pairs. Set V141 and V142 to the respective binary directories.
OUT must exist and its clang subdirectory must be new.

```sh
python3 -B benchmarks/cpp_calls.py --baseline-dir "$V141" --bin-dir "$V142" \
  --node "$NODE24" --builds "$BUILDS" --evidence "$OUT/clang" > "$OUT/calls.jsonl"
python3 -B tests/test_typed_dispatch.py -k test_cpp_
```

Local evidence: `.build/qualified142/`, pair `second`. No speed inference.

## Java record calls

Format 143, macOS ARM64. Each [fixture](fixtures/java143) compiled in a
separate directory with annotation processing disabled. The [runner](java_records.py)
checks virtual invocation descriptors and source lines from Java 17
bytecode, then compares the full multiset of caller, line, destination,
declaration line and destination kind. The fixtures have unique names
per caller and unique name/line pairs per destination method.

| Compilation unit | 142 | 143 | CG release | CG development |
|---|---:|---:|---:|---:|
| Plain sibling | 0/2 | 2/2 | 2/2 | 2/2 |
| Record sibling | 0/2 | 2/2 | 2/2 | 2/2 |
| Plain sibling plus unrelated record | 0/2 | 2/2 | 2/2 | 2/2 |
| Overloads and varargs | 2/6 | 6/6 | 4/6 | 4/6 |
| Extra calls across all four | 0 | 0 | 1 | 1 |

Both pins linked both percent calls to the one-argument overload and
missed the array accessor. The first 143 worker found 4/6 in the last
row's fixture. Correcting synthesis recovered both implicit methods.
[Recorded identities and worker hashes](java-records-v143.jsonl).
These are small development cases, not four independent projects.

With JDK 27 on PATH, both [reference builds](LOOKUPS.md), Node 24 and
separate CLI/worker pairs, use a new output directory:

```sh
python3 -B benchmarks/java_records.py --node "$NODE24" --builds "$BUILDS" \
  --baseline-dir "$BG142/dist" --bin-dir "$BG143/dist" \
  --evidence "$OUT/bytecode" > "$OUT/java.jsonl"
python3 -B benchmarks/package_compilers.py --bin-dir "$BG143/dist"
```

The [35-language matrix](depth-v143.csv) gained one shared Java call
per pin: Client.use at 43 calls Point.y at 7 from line 47 of
TortureRecord.java. Thirteen Java calls remain reference-only per pin.
To verify the two new containment rows per pin, save just line 36
of that fixture as Config.java without the preceding Lombok annotation.
Compile with `javac --release 17 -proc:none Config.java`. Running
`javap -p -s Config` shows both a private final String[] field named
rest and a public String[] rest() method. Both pins omit them. This
does not validate the builder or the full file.

Strict [review](depth-reviews.csv) remains blocked: 703 release and
693 development relationships lack evidence, with another six
unsupported per pin. Diagnostics, 35 basic cases and 18 dispatch cases
were unchanged from 142. See [ADR 174](../docs/adr/174.md).

## Java parameterized receivers

Format 144, macOS ARM64. In [Client.java](fixtures/java144/Client.java),
`javac --release 17 -proc:none -g` and `javap -c -l` identify two
calls through Pair<String,Integer> and one through Pair<?,?>. The array
length read adds no call. [Recorded identities](java-parameters-v144.jsonl):

| Cases | 143 | 144 | CG release | CG development |
|---|---:|---:|---:|---:|
| Parameterized record | 0/3 | 3/3 | 3/3 | 3/3 |
| Retained sibling calls | 12/12 | 12/12 | 10/12 | 10/12 |
| Extra calls across both | 0 | 0 | 1 | 1 |

Use the same reference builds, Node and JDK as the [sibling control](#java-record-calls).
With a fresh output directory and separate binary pairs:

```sh
python3 -B benchmarks/java_parameters.py --node "$NODE24" --builds "$BUILDS" \
  --baseline-dir "$BG143/dist" --bin-dir "$BG144/dist" \
  --evidence "$OUT/bytecode" > "$OUT/java.jsonl"
```

All four 143 → 144 upgrades (one or two files, LF or CRLF) added only
the expected calls and matched clean indexes. Tests vary the provider's
type parameter count, remove and restore providers, introduce conflicts,
and check nested type arguments, comments, explicit imports and arrays.
They do not establish Java type substitution or general overload resolution.

In the [new matrix](depth-v144.csv), Client.use at line 43 of
TortureRecord.java now reaches Pair.left at 32 via the call on line 47.
It was the only change in the relationship inventory per reference.
Twelve Java calls remain reference-only per pin. Strict review is still
blocked: 702 release and 692 development differences need evidence,
plus six unsupported relationships per pin. Diagnostics were unchanged.

## Java local and nested types

Format 145, macOS ARM64. Three [independent compilations](fixtures/java145)
use namesakes in the same source file. Each virtual invocation is
checked against the class name, descriptor and instruction offset from
`javap -c -l`. A local record and a package record can expose the same
method. The declaration line, not just its name, must match. Two calls
on the same line count twice. [Full measurements](java-locals-v145.jsonl).

| Fixture | 144 | 145 | CG release | CG development |
|---|---:|---:|---:|---:|
| Locals | 0/5 | 5/5 | 1/5 | 1/5 |
| Nested | 0/6 | 6/6 | 5/6 | 5/6 |
| Choice | 0/1 | 1/1 | 0/1 | 0/1 |
| Extra or wrong calls on these fixtures | 0 | 0 | 6 | 6 |
| Earlier Java controls retained | 15/15 | 15/15 | 13/15 | 13/15 |

The earlier controls still show one extra overload per reference. The
first candidate selected the top-level Item for host.new Item(). The
second chose it for a local record in a switch case. Both were rejected.
The initial scoring script also mixed line tables across classes.
It now resets offsets per method and class and rejects missing or extra
invocations. The two-file Entry reduction confirmed that both a parameter
and a local variable named Service call Other.load, not Service.load.

Use the [Java prerequisites](#java-record-calls), a fresh output directory
and matched checkout pairs:

```sh
python3 -B benchmarks/java_locals.py --node "$NODE24" --builds "$BUILDS" \
  --baseline-dir "$BG144/dist" --bin-dir "$BG145/dist" \
  --evidence "$OUT/bytecode" > "$OUT/java.jsonl"
```

Four upgrades on Locals (one or two files, LF or CRLF) matched clean
rebuilds. In the [depth audit](depth-v145.csv), Client.use in
TortureRecord.java now reaches Inner.first, Local.twice and Config.host.
The last follows a declared Config variable, not an inferred builder.
Nine Java calls are still reference-only per pin. Strict review remains
blocked by 699/689 unresolved relationships and six unsupported per pin.
Diagnostics, basic links, dispatch and uses were unchanged. This is
declaration evidence, not proof of general classpath or runtime behavior.

## Java static field receivers

Format 146, macOS ARM64. In [Constants.java](fixtures/java146/Constants.java)
the compiler emits two calls to Unit.size and one to Unit.n on line 9.
Each follows a static field read. [Results](java-fields-v146.jsonl):

| Engine | Correct calls | Extra calls |
|---|---:|---:|
| Bloodgraph 145 | 0/3 | 0 |
| Bloodgraph 146 | 3/3 | 0 |
| CodeGraph release | 3/3 | 1 |
| CodeGraph development | 3/3 | 1 |

Both pins add a call from Measure.size to Unit.size. The abstract
declaration has no body. This also explains the reference-only call
from Shape.norm to Point.norm in TortureRecord.java (38 → 21).
In Torture.java, shadowed invokes log at line 71, not a field of an
unrelated class at line 123. The [review ledger](depth-reviews.csv)
records these two decisions per pin. Neither counts as a recovered call.

The [depth matrix](depth-v146.csv) gains one shared Java call per pin:
Client.use → Point.norm via Point.ORIGIN. Eight reference-only Java
calls remain per pin. Strict review still fails with 696/686 unresolved
relationships and six unsupported per pin. The new comparison preserves
all 27 earlier Java invocation identities. Four upgrades (LF and CRLF,
decoy in the same or another file) preserved old facts and matched
rebuilds. This does not test cross-file field lookup or runtime dispatch.

Use the [Java prerequisites](#java-record-calls) and a fresh output directory:

```sh
python3 -B benchmarks/java_fields.py --node "$NODE24" --builds "$BUILDS" \
  --baseline-dir "$BG145/dist" --bin-dir "$BG146/dist" \
  --evidence "$OUT/bytecode" > "$OUT/java.jsonl"
```

## Format 146 diagnostic recovery

At 077120c the earlier recovery harness lacked six probes for the current
warning inventory. [The refreshed comparison](recovery-v146.csv) covers
26 paths in the 211-file corpus, including the peer-only Delphi package.
Both pinned CodeGraph builds went from four warnings to zero. Bloodgraph
went from 25 to three. A smaller warning count is not evidence of better
resolution. The edits test parser behavior, not compilation.

R, Terraform and the wide Solidity case cleared their warnings. The
modern Solidity example still warned despite recovering five declarations.
Swift and Pascal still warned after independent sibling renames. The
Swift method and Pascal field changed without stale names or displaced
siblings. The first Pascal probe failed: the original index did not contain
`Folding` at line 98. Testing `Count` at line 33 instead checks a surviving
field, **not** recovery of that missing procedure. Keep #32 open.

The harness now pins the six new inputs by SHA-256 and checks incremental
changes both ways against clean rebuilds, including Python coverage.
Run `python3 -B benchmarks/diagnostic_recovery.py --node "$NODE24" --oracle "$BUILDS/development" --release-dist "$BUILDS/release/dist" --bin-dir dist`
with the pinned release CLI on PATH. Local failed and accepted runs:
`.build/diagnostics146/`.

## CPP constructor bodies

Format 147, macOS ARM64. Each match requires the caller, call line,
qualified constructor body and definition line, counting repetitions.
Clang C++17 supplied the selected signatures. Format 146 revision 8
found none of the expected constructor targets.

| Control | 146 r8 | 147 |
|---|---:|---:|
| Review: single Fare | 0/3 | 3/3 |
| Review: int/double overloads | 0/6 | 6/6 |
| Review: corrected Widget and Box | 0/10 | 10/10 |
| Independent local fixture | 0/11 | 11/11 |

[Review site records](cpp-review-v147.jsonl) include the local positive
control once; [local results](cpp-local-v147.jsonl) also include the
abstention fixture. The first attempt mistook a macro and a free
function for constructors. The corrected build emitted no constructor
edges on [shadows.cpp](fixtures/cpp147/shadows.cpp). This fixture also
includes real but unsupported constructions with defaults or unknown
arguments. Abstention is intentional, not evidence that no call exists.

Run with Clang and a built binary pair, or use the [portable ZIP](portable/README.md):

```sh
python3 -B benchmarks/cpp_constructors.py --bin-dir dist
```

LF and CRLF upgrades from 146 matched fresh indexes. Changing an int
argument to double redirected the call to the other body. That edit,
removal and restoration matched six clean rebuilds across both layouts.
Existing qualified C++ and Objective-C++ controls retained 3/3 and 4/4.
[ADR 183](../docs/adr/183.md) describes the scope.

The [211-file matrix](depth-v147.csv) gained one shared call per pin
in `torture-macros-ctors.cpp` (line 37 to 33), with no new unmatched
endpoints. That source differs from the corrected Clang fixture. Strict
review still fails: 695/685 unresolved against release/development,
six unsupported per pin, 32/35 families differing and 25 files with
Bloodgraph diagnostics. No timing comparison.

## Mixed-language site review

Format 147 on macOS ARM64. The [site export](cross-sites-v147.csv)
retains direction, owner, destination, declaration start, occurrence line
and multiplicity. On the 211-file matrix both pins produced 61 occurrences
across 57 cross-family relationships. Bloodgraph produced none. The
[ledger](depth-reviews.csv) already explained 21 pairs per pin. Source
review and reduced compiler checks account for the remaining 36 (38
occurrences) per pin. These are incorrect endpoints on these inputs,
not a reason to discard mixed-language edges in general.

For example, a JSX import from `./helper` is another consumer, not the
module required by the Vue script. The Scala calls to `Registry.register`
lack the receiver required by the Kotlin object. Three Svelte calls to
`format` share one endpoint; their source imports from `$lib/utils`,
not the local function in a Vue component. The review does not infer a
correct replacement target for an unbound name or a damaged expression.

Strict review remains **blocked**: 659 release and 649 development
relationships lack evidence, plus six unsupported per pin. There was
no change to production behavior or the matrix. The following separate
controls test whether the engine can actually follow genuine bindings.

| Independent fixture | Bloodgraph 147 | Release | Development |
|---|---:|---:|---:|
| JS/TS imported calls, initial | 4/4 | 4/4 | 4/4 |
| JS/TS false calls to unimported names | 0 | 4 | 4 |
| JVM valid relationships | 0/4 | 4/4 | 4/4 |
| JVM valid relationships alongside damaged files | 0/4 | 4/4 | 4/4 |
| JVM extra relationships in that second layout | 0 | 2 | 2 |

[TypeScript 5.9.3](mixed-sites-v147.jsonl) checked imports in both
directions, including JSX and TSX. The four unbound expressions had
diagnostic 2304. Changing the imported provider, binding the missing
names and restoring the original files gave exact call lists and 3/3
syncs equal to fresh indexes across nine tables. Only the initial state
compares all engines. Use the [portable depth command](portable/README.md)
to reproduce both site CSV and JS/TS controls.

[JVM compiler evidence](mixed-jvm-v147.jsonl) uses reduced, independently
compiled examples, not a build of the damaged upstream fixtures. Kotlin
2.3.20 accepts the Java annotation on a class but rejects extending it.
Scala 2.13.18 rejects the bare object calls. Bytecode confirms access
through `Registry.INSTANCE`, construction of `WidgetK`, the call and the
annotation. The annotated class starts at line 2. The first scorer used
the class keyword on line 3; that incorrectly rejected one valid target
per reference. We also corrected the javac output package directory.
With both fixes, the Bloodgraph failure remains.

After [reference setup](LOOKUPS.md), place the [pinned JARs](jvm-compilers.urls)
in `$JVM_TOOLS/jars`. The script verifies their hashes, compiles only fixed
fixtures with annotation processing disabled for javac and does not run
their bytecode. The last two commands **should fail** on format 147.

```sh
python3 -B benchmarks/language_depth.py --node "$NODE24" --cross-sites
python3 -B benchmarks/language_depth.py --node "$NODE24" --differences > differences.csv
python3 -B benchmarks/depth_review.py differences.csv --strict
python3 -B benchmarks/mixed_jvm.py --node "$NODE24" --tools "$JVM_TOOLS"
```

Local logs: `.build/cross147/`. This is a development diagnosis, not a
release evaluation, a general precision estimate or a throughput test.

## JVM interop control

[Format 148 results](mixed-jvm-v148.jsonl) supersede the **JVM** portion
of the [format 147 diagnosis](#mixed-language-site-review). The same
compiler oracle accepted four edges in both layouts. The two CodeGraph
pins retained 4/4 and two invalid implementation edges in the damaged
layout. Bloodgraph went from 0/4 to 4/4 in both with no extras.

Rerun the previously failing `mixed_jvm.py` command above without
`--diagnose`. [The regression](../tests/test_contracts.py) changes package,
visibility, parameter and constructor types, duplicates an owner, adds an
overload, replaces the annotation, removes a provider and restores it.
All 11 syncs matched rebuilds. [ADR 184](../docs/adr/184.md) limits the
bridge to explicit evidence. This does not update the full depth matrix.
