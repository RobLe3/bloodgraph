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

## Value references and syntax recovery

Format 70, worker SHA-256 `7d8c8bf864ec434562353d7385b9f10c6ec3bd6bc70c180b2f4bc33c97c51828`,
same launcher. [ADR 097](../docs/adr/097.md) addresses PY-REF and PY-PARSE.
The [eight endpoint differences](python-resolved-v70.csv) describe the
format 69 defects, not open decisions. They alone disappeared from the
two-pin inventory. Passing a method or storing a class now produces a
reference, not a call. A repeated list value has two sites. Tests reject
shadowed names, unrelated objects and reassigned receivers. Both 1,500-call
controls retained their exact results and original input manifests.

The first candidate missed the receiver; the next treated a parameter as
unavailable until its function ended. The corrected lookup admits it in
the body. A first recovery test expected an edge after an unfinished
import consumed the target's entire declaration. In that case the test now
requires a warning and forbids dangling edges. A separate bounded syntax
error retains both declarations and must retain the exact reference.
Both cases must recover after repair.

[The recovery audit](recovery-v70.csv) includes three pinned Python files:
`broken-shapes.py`, `broken-template.py` and `broken-wide.py`. CPython 3.12
rejected all three and accepted their edited forms. The template uses fixed
text substitutions, not execution. Bloodgraph retained 20, 7 and 9
declarations while warning, then found 32, 10 and 14 without warnings.
Both pins returned the same declaration counts but no warnings for these
inputs. The 211-file incremental graphs matched clean builds after
reintroducing damage and again after repair.

In a separate [live MCP test](../tests/fresh.py), a damaged dependency
caused an explicit error on the same fresh connection. The transaction
kept the previous file hash. After repair that connection saw the caller
again and a new hash. Ordinary non-fresh readers still require sync.

```sh
python3 -B tests/test_contracts.py -k test_python_value
python3 -B tests/fresh.py -k test_python
python3 -B benchmarks/diagnostic_recovery.py --node "$NODE24"
```

These results do not settle namespace roots, inherited or dynamic members,
all partial-tree bindings or framework-managed registrations.

## Single-root namespace packages

**PY-NS · #29, #31.** On macOS ARM64, df4a057 indexed
`acme/jobs/tasks.py` but recorded **0/5** calls to `serve` without
package initializers. Neither the reviewer's flat modules nor the
earlier regular-package examples exposed this. Treating every
intermediate directory as a regular package hid valid callers.

[Format 71](../docs/adr/100.md) recovered **5/5** with exact caller,
destination, line and multiplicity. Python's standard `FileFinder` checked
the source-only search locations without importing any project code.
The test rejects guesses from a same-named provider, parameter shadow,
missing module, excess relative level and parent-only import. Adding
`acme.py` eliminated the five nested calls and resolved the one direct
file import. Removing the file restored the five. Adding and removing a
regular initializer preserved them. All four syncs matched clean rebuilds.

The CLI, MCP and live SDK controls now run on both layouts. The two
1,000-file fixtures still produced 1,500/1,500 with no extras apiece
and unchanged input and oracle files. All eight graph tables matched
df4a057 across the 1,233 application and 211 language files. That leaves
the language ledger unchanged. No timing or peer namespace claim.

```sh
python3 -B tests/test_contracts.py -k test_python_namespace
python3 -B tests/python_clients.py --node "$NODE24"
```

Limit: one workspace root. Additional installed packages, source roots,
loader hooks and side effects can change runtime results. Keep this
separate from [the reviewer's fixture](#january-review-replay).

## Python scope ownership

**PY-SCOPE · #29, #31.** Three fresh synthetic controls on macOS ARM64,
not part of the Linux review. On fdefc13, a comprehension hid outer
imports. A nested write left a stale target in another closure, and
`global` could select an enclosing import rather than the module. These
errors distort callers and impact in opposite directions.

| Initial graph | Format 71 correct / expected | Extra | Format 72 correct / expected | Extra |
|---|---:|---:|---:|---:|
| Comprehensions and captured imports | 0/4 | 0 | 4/4 | 0 |
| Nonlocal read, write and global lookup | 0/3 | 2 | 3/3 | 0 |
| Nested redirection and later module import | 1/2 | 1 | 2/2 | 0 |

Run `python3 -B tests/test_contracts.py -k test_python_` on a matching
build. The [fixtures](../tests/test_contracts.py) use CPython AST and
symbol tables for scope evidence, not execution. Assertions compare a
multiset of callers and destination files; the comprehension fixture
also checks the destination name and source line. Three changes to a
nested binding matched clean rebuilds, including deletion and switching
from nonlocal to global assignment. The initial prototype missed the
late import because it stopped before accounting for the enclosing
function. [ADR 103](../docs/adr/103.md) explains the conservative rule.

Both fixed 1,000-file inputs and their oracles matched the earlier
digests. Each still scored 1,500/1,500 with no extras. Eight table
multisets matched format 71 on 1,233 application and 211 language files.
No new depth classifications or performance claims. Worker SHA-256:
`aa0a7e963ab9affb87f933161768a4990401da441fd2187ca4c1b3b0be5b3e26`.

## Larger CPython control

[Formats 68, 72, 73 and 74](AGENT-REVIEW.md) use the January positive
pairs. The partial 683-file replay does not replace the two 1,000-file
controls or certify the missing file. See [ADR 105](../docs/adr/105.md)
for the boundary between explicit children and wildcard imports.

## Empty caller diagnostics

Format 75 adds `callCoverage.unresolvedPythonImportCalls` to native Python
index, sync and status JSON, including MCP status. Node readers expose the
same optional field via `getCallCoverage()`. It counts recorded import
invocations without a destination across the workspace, not distinct
functions. A zero is not proof of completeness. Snapshots omit this
native count until explicit sync. Existing neighbor arrays are unchanged.

Run `python3 -B tests/test_contracts.py -k test_python_` and
`python3 -B tests/python_clients.py --node "$NODE24"` on a staged pair.
On 551201e the new count was absent. On format 75 the mixed-line test
reported 2→0→2→0→1→0 through creation, removal, restoration and redirect,
matching clean rebuilds. An interrupted summary write preserved both
the old graph and the old count. CLI, MCP and long-lived SDK checks
covered regular and namespace providers.

On the [683-file replay](AGENT-REVIEW.md) **zero incomplete files** coexisted
with **5,931 unlinked import-call occurrences**. These include calls to
external dependencies and unsupported constructs. They are not 5,931
known errors, and do not have the same denominator as the 17 missed
imported pairs in the positive subset. All 44,862 edges and 89,799
reference rows matched format 74. [ADR 106](../docs/adr/106.md) records
the rejected per-reference design. Local evidence: `.build/coverage75/`.

## Saved Python imports

Format 114, macOS ARM64. The [scope comparison](python-aliases-v114.jsonl)
uses the same 16 files for all four builds. Both archived runtime orders
agree on the 12 targets. Python AST and symbol tables confirm that the
three assignments introduce locals. We count call rows by caller and
callee path and name, including duplicates. No reviewer script runs.

| Build | Correct | Missing | Extra |
| --- | ---: | ---: | ---: |
| Bloodgraph 113 | 9 | 3 | 0 |
| Bloodgraph 114 | 12 | 0 | 0 |
| CodeGraph release pin | 9 | 3 | 1 |
| CodeGraph development pin | 9 | 3 | 1 |

Both pins linked `ping()` to the outer import after `ping = left.ping`.
The two other misses saved a function or replaced a module alias.
In both creation orders 113→114 sync added exactly these three calls
and matched a clean index. Ten edit states cover alias changes, deletion,
provider removal, re-export and restoration. Direct and saved imports
passed CLI, MCP and live SDK checks for ordinary and namespace modules.

The first patch incorrectly retained a module target after mutation
through a closure, another alias or `setattr`. The next trial missed
mutations through tuple writes, nested unpacking and multi-target
deletion. Negative controls now reject these links without suppressing
the two unrelated-field positives. See [ADR 145](../docs/adr/145.md) for the limits.

Both 1,000-file Python controls still recover 1,500/1,500 calls each
without extras. On the [683 matched CPython files](AGENT-REVIEW.md#python-targets),
all 13,797 call rows match 113, including multiplicity. Imports remain
1,021/1,022 and locals 2,502/2,504. Sixteen more indirect calls now
reach the import resolver without a proven destination (5,934 → 5,950
unresolved), including native and chained calls. No resolved row was
lost. This is not proof of completeness or a performance comparison.

Use the original format-108 archive, paired binaries for each format
and the two pinned builds in `release` and `development`:

```sh
python3 -B benchmarks/python_aliases.py --archive "$ARCHIVE" --node "$NODE24" \
  --builds "$BUILDS" --baseline-dir "$V113" --bin-dir "$V114"
python3 -B tests/python_clients.py --node "$NODE24"
```

The first command reports observations for all builds, including failures.
The second tests the current checkout's built pair and matching SDK.

## Python rebindings

[Format 120](../docs/adr/151.md) resolves the saved value before a
reassignment separately from the value called after it. The [114
Quickcheck](QUICKCHECK.md) supplies runtime destinations. A separate
[fresh-index comparison](python_rebindings.py) reads only literal
fixture data and trace JSON from the verified ZIP. It checks all four
files, caller path and function, destination path, function and
declaration line, preserving multiplicity. There is at most one call
per function. Count calls and Bloodgraph callback calls, not references.

| Engine | Initial matches | Swapped matches | Other destinations per build |
|---|---:|---:|---:|
| Bloodgraph 119 | 7/12 | 7/12 | 0 |
| Bloodgraph 120 | 12/12 | 12/12 | 0 |
| CodeGraph release pin | 2/12 | 2/12 | 2 |
| CodeGraph development pin | 2/12 | 2/12 | 2 |

All four noncalls stayed clear. Both pins point one call at the alias
declaration instead of the function and one at the shadowed import.
This is a destination test, not a general Python ranking. [Raw rows
and hashes](python-rebindings-v120.jsonl). With Node 24, built pinned
references and matching binary pairs, run offline in disposable storage:

```sh
python3 -B benchmarks/python_rebindings.py --archive "$REVIEW114" \
  --baseline-dir "$V119" --bin-dir "$V120" --builds "$BUILDS" --node "$NODE24"
```

Set `REVIEW114` to the evidence ZIP, not the standalone Quickcheck ZIP.
The two fresh builds do not test incremental invalidation. The separate
contracts switch providers, compare rebuilds, restore bindings and reject
unproven dynamic, deferred and conditional writes.

On the same 683 verified CPython files, call rows rose from 13,797 to
13,804 with no losses. AST and symbol-table checks support six calls
through `asyncio.futures.isfuture` and one through
`multiprocessing.dummy.current_process`. These are static checks.
Selected pairs stayed at 1,021/1,022 imported and 2,502/2,504 local.
The missing matching `ssl.py` prevents a full-corpus claim. There were
24 newly recognized import-call sites. Seven resolved; the other 17
raised the unresolved count from 5,950 to 5,967. Examples include
`Charset` construction and `ForkingPickler` methods. No old import-call
site disappeared. Local replay: `.build/pyrebind120/{refs,identity-final}/`.
