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
