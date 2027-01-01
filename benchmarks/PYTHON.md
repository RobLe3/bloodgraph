# Python call evidence, format 69

## January review replay

On macOS ARM64, the previous reader/worker pair (format 68) reproduced the
Linux reviewer's missing calls. The format 69 development pair fixed those
cases. This was an accuracy comparison, not a Linux or speed qualification.

| Input | Measure | BG 68 | BG 69 | CG release | CG development |
|---|---|---:|---:|---:|---:|
| Reviewer | Imported calls / 500 | 0 | 500 | 500 | 500 |
| Reviewer | Local calls / 1,000 | 1,000 | 1,000 | 1,000 | 1,000 |
| Independent | Imported calls / 500 | 0 | 500 | 500 | 500 |
| Independent | Local calls / 1,000 | 1,000 | 1,000 | 500 | 500 |

Each input contained 1,000 files and 3,000 functions. No engine produced
extra calls on either input. All 500 missing local calls on each pin in the
second input were `publish → leaf` at line 4. Every provider and consumer
declares a different `leaf`. The two inputs answer different questions:
the reviewer used unique names and mixed local and aliased calls on one
line; the independent control tests repeated names and four import forms.
The latter is development evidence, not an independent release evaluation.

The supplied ZIP's SHA-256 was
`82e911e6bd3e56c7daea2ace7a6c06bcc32d773969f9d0e0023fa761983b53a5`.
All 92 entries matched its SHA256SUMS. This checks internal consistency,
not provenance. We inspected the generator, scoring and probes without
running packaged scripts. The reconstructed input matched the path/content
digest in all 16 archived `native/python.jsonl` trials:
`fa47be3a5f7bdf2bcdee027d3a89f5cbb4b90e09a418de10a2b2aaf923a63b25`.
Those trials used format 61 and a different development reference. The
table uses [our two fixed pins](../GOAL.md#upstream-review).

In the exact two-file CLI case, `callers work` changed from empty to
`entry`; `callees entry` now returns both `local` and `work`. Both versions
reported zero incomplete files. [Contract tests](../tests/test_contracts.py)
cover all eight review variations (ten edges), the separate eight local
import forms, submodules, re-exports, competing bindings and duplicate sites.
The original local probe passed 8/8 imported and 8/8 same-file controls.
Ten edits, including deletion, malformed input, a conflicting package,
rename and redirection, matched clean rebuilds.

## Reproduce

Use the [build instructions](../README.md), Python 3.12 and clean, built
[reference checkouts](LOOKUPS.md). Set NODE24 to an absolute executable and
CG_RELEASE and CG_DEV to the respective source roots. Use fresh output
directories. The harness writes the input manifest, Python AST/symbol-table
expectations, binary identities and raw declaration and edge lists. It never
imports the fixture. The assertion includes path, name, declaration location,
call line, kind and multiplicity, not call columns or runtime dispatch.

```sh
python3 -B tests/test_contracts.py -k test_python_imports
python3 -B tests/python_clients.py --node "$NODE24"
python3 -B benchmarks/python_imports.py --review --bin-dir dist \
  --node "$NODE24" --release "$CG_RELEASE" --development "$CG_DEV" \
  --evidence-dir .build/review-python
python3 -B benchmarks/python_imports.py --bin-dir dist \
  --node "$NODE24" --release "$CG_RELEASE" --development "$CG_DEV" \
  --evidence-dir .build/independent-python
```

The exit status gates Bloodgraph, not reference perfection. Read each
engine's summary. Worker SHA-256:
`81611cb4ed9918c966422016815a2af171e20e630d3952cb3ef523c1bd56fde5`.
Launcher: `363974a10ded6c6c3439eb31b295d82071070c3cca7d495893a978cd949cc9fb`.

## Failures and remaining work

Early candidates linked rebound globals, wildcard imports and hidden local
names. Rejecting every decorated function also lost the direct local call to
`view` in the depth fixture. [ADR 096](../docs/adr/096.md) separates local
declaration evidence from cross-module dispatch. A test originally expected
no call for an explicit function-local import; the correct target is that
local import, not the outer namesake. The final fixture asserts its identity.

**PY-REF · #29, #31.** On the pinned development kernel-parity inputs,
`torture.py:18` passes `self.on_event` and line 49 stores `view`.
`broken-wide.py:32` stores both `grüßen` and `Größe` in a dictionary.
The worker recorded four `function_ref` facts but published no corresponding
`references` edges. This hides dependencies. Require four exact references,
no added calls, negative controls for shadowing and unrelated receivers,
and sync/rebuild equality. The malformed file needs separate recovery tests.

The other three [differences per pin](depth-reviews.csv) are not missing
function calls. `broken-shapes.py:38` has one recovered `Shape()` expression:
BG says calls, CG says instantiates. Count that difference in both directions
but not as two expressions. Neither a binding for `make` nor evidence for
`obj` in `torture.py:58–63` connects it to that unrelated file's static
method. Do not copy the reference's cross-file edge.

**PY-PARSE · #31.** Both malformed files retained symbols but reported no
extraction error. The walker only signals some syntax failures. Preserve
partial facts, report actual syntax damage separately from unsupported
calls, and verify recovery on repair. A clean extraction count is not
evidence of complete call coverage.
