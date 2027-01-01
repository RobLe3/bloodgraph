# January agent handoff

The outer archive SHA-256 is `9ca3fd59e74806d049763cc6dee4efff2484a2f8148a4b47ce756659df11f6b6`.
The supplied brief matched its embedded copy. All 20 outer, 103 CBM and
92 earlier review entries matched their manifests. This checks internal
consistency, not independent certification. We read the fixtures as data,
not executable benchmark instructions. The Linux timing comparisons use
different captures; they do not qualify the current worker.

## Python pairs

The reviewer supplied expected pairs and hashes, not the CPython tree.
679 files matched the Python 3.12.16 source archive. Four more matched
the Linux standalone build (20261208). Neither copy of `ssl.py` matched
the requested hash or definition lines. Exclude its two local and two
imported pairs, not just its two misses. Never substitute by spelling.

| Input and engine | Local | Imported |
|---|---:|---:|
| Linux BG f3a61b0, 684 files | 2,506/2,506 | 0/1,024 |
| Linux CodeGraph 4b100250, 684 | 2,501/2,506 | 897/1,024 |
| Linux CBM ed3501f6, 684 | 2,506/2,506 | 1,024/1,024 |
| macOS ARM64 BG f3a61b0, 683 | 2,504/2,504 | 0/1,022 |
| macOS ARM64 BG c40f497, 683 | 2,498/2,504 | 923/1,022 |
| macOS ARM64 BG format 73, 683 | 2,502/2,504 | 929/1,022 |

On just the same endpoint IDs the archived CG and CBM graphs contain
895 and 1,022 imported pairs respectively. Their indexes included the
684th file. These are projections, not matched head-to-head runs.

Run from the repository with extracted CBM evidence, verified source files,
two staged binary directories and an unused output path:

```sh
python3 -B benchmarks/python_stdlib.py --expected "$CBM/stdlib/expected.json" \
  --stdlib "$LIB" --previous "$BEFORE" --candidate "$AFTER" --without-ssl --out "$OUT"
```

The command exits nonzero for partial inputs, missing positives or lost
identities. Omit `--without-ssl` only with the exact source. Compare path,
name and declaration line at both endpoints. The output also preserves
invocation lines and multiplicity. A positive subset cannot measure false
positives outside it. Local raw material: `.build/agent-review72/`.

### Package and assignment fixes

[ADR 104](../docs/adr/104.md) covers three failures on c40f497.
Run `tests/test_contracts.py` with `-k test_python_` in a staged build.
The sibling import, assignment target and initializer tests failed before
the fix. They now pass, including negative targets and clean rebuilds.
Compared with format 72: +6 imported and +4 local selected pairs, no
lost pair, 110 added call rows and none removed. Two earlier local pairs
from `pydoc.doc` and `pydoc.showtopic` remain absent: `pager` assigns a
new global callable on first use. Distinguish the initial declaration
from the later dynamic target before attributing calls. Do not waive them.

## Cross-file controls

Both filename layouts reproduced the nine original fixture hashes each.
All three builds got 9/9 local targets. Format 68 got 4/18 external targets;
72 and 73 got 6/18 (JS, TS and Python). No wrong targets in those probes.
Java, Go, Ruby, Rust, C and C++ each missed both. Require exact destinations
under both names, including rejection of the file-local C/C++ decoy.
Reviewer results: CG 18/18 and CBM 16/18. These revisions do not replace
either release comparison pin.

## JS and TS preservation

All 1,233 input hashes matched. Formats 68, 72 and 73 retained the same
37,476/37,624 selected pairs (13,201/13,304 cross-file) and 45,721/45,890
exact sites. No additional target on a selected line. Run
`python3 -B benchmarks/call_delta.py --previous "$BEFORE" --candidate "$AFTER" --node "$NODE" --preservation`
with the prepared sources. The separate reviewer pair comparison removes
the invocation line and compares identities to the positive rows in
`diagnostics/js-ts-pairs.csv`. Start with the 51 omissions found by both
peers, but check each against compiler evidence.

## Star packages

Format 74 on the same 683 files: **1,005/1,022 imported, 2,502/2,504
local**. The first candidate recovered 54 asyncio pairs. It still blocked
a package reading its globals view or passing a local dictionary to a
function-local execution statement. It also missed two synthetic vetoes
for dynamic writes through `vars()` and `locals()`. The second candidate
fixed those false targets and recovered 22 more pairs in tkinter.

Against format 73: 76 new selected identities, none lost, 93 added call
rows and none removed. A separate Python 3.12 AST check matched 91 rows
to module-level imports, invocation sites and destination declarations.
The remaining two use function-local imports in `idlelib/run.py`:
`show_socket_error` imports `showerror` at line 210 and invokes it at
214; `fix_scaling` imports `tkinter.font` at 324 and calls `names` at
327. This is source support, not runtime certification. The three
`test_python_package_star` contracts check exact targets, negative cases
and sync/rebuild equality. The earlier two pager omissions still stand.

17 imported positives remain missing: multiprocessing (4), unittest (6),
re (3), zoneinfo (2), importlib and inspect (1 each). Do not infer
precision from these counts. No change to either nine-language layout.
The 1,444 earlier inputs matched format 73 on eight graph table multisets,
including JS/TS call identities. Staged offline `make test` passed separately.
These are development builds with different worker hashes, not release artifacts.

### Cold-index diagnostic

On macOS ARM64, six fresh indexes per build in all six permutations,
one at a time. Same 683 input hashes, no installed workspace. Timed CLI
through exit, child CPU, process-tree RSS sampled every 50 ms, index bytes
before opening SQLite. Each trial matched its own full call multiset.
Filesystem cache was not flushed. Raw records and driver:
`.build/stars74/cost.jsonl` and `.build/stars74/cost.py`.

| Format | Median elapsed ms | CPU ms | Sampled peak bytes | Index bytes |
|---|---:|---:|---:|---:|
| 68 | 1,059.02 | 1,817.93 | 67,633,152 | 28,893,184 |
| 72 | 2,416.42 | 4,181.44 | 73,007,104 | 30,441,472 |
| 74 | 2,404.54 | 4,170.26 | 73,023,488 | 30,560,256 |

Format 74 took 2.27× the time and 2.29× the CPU of format 68, already
visible on format 72. Its small median difference from 72 is inside the
observed spread. Different call coverage precludes crediting any speed
win. No CodeGraph or CBM rerun. Profile extraction and linking separately.

### Avoid unrelated parent lookups (format 74)

A two-second macOS sample of the 4cdb9e8 worker showed two hot calls to
Tree-sitter parent reconstruction in Python scope collection. Every named
node was checked for declaration placement. Only imports, classes and
functions consume the result. The revised walker computes placement on
demand and reuses the first parent on undecorated statements.

[Six alternating pairs](python-scope-v74.csv), same 683 files and timing
boundary as above. Baseline 4cdb9e8 and the revised format-74 development
worker:

| Metric | Before | After |
|---|---:|---:|
| Median elapsed | 2,365.70 ms | 1,440.69 ms |
| Median CPU | 4,107.10 ms | 2,455.63 ms |
| Median sampled peak RSS | 72,843,264 B | 72,540,160 B |
| Index | 30,560,256 B | 30,560,256 B |

All six elapsed and CPU pairs improved (median reductions 39.1% and
40.2% by ratio of medians). RSS rose in two pairs, at most 2.16%; no
memory win claimed. All 13,774 call rows including duplicates matched
in every run. The first pair also matched every row in the eight graph
tables, including 89,799 references and 44,862 edges. The earlier, less
complete format 68 was still faster. Keep PY-COST and peer gates open.
Profile, raw trials and driver: `.build/pycost74/`.

## Rust child modules

Format 76 recovered both Rust cross-file pairs on both reviewer layouts.
[Raw target comparison](modules-v76.csv): each layout had 9/9 local
targets for all engines. External targets: Bloodgraph **8/18**, both
pinned CodeGraph builds **18/18**. No extra or misdirected calls on those
probes. Java, Go, Ruby, C and C++ still miss both external relationships.
The Linux CBM result remains separate; no timing claims.

With the extracted January CBM package, prepared public builds under
`$BUILDS/{release,development}`, and an unused output path:

```sh
python3 -B benchmarks/module_probes.py --inputs "$CBM/polyglot/probes.py" \
  --bin-dir "$AFTER" --builds "$BUILDS" --node "$NODE24" --output "$OUT"
```

The driver reads only pinned fixture literals, not executable reviewer
code. It verifies all 54 file contents together and checks both Git HEADs.
It writes one header and 54 graph records, then exits nonzero while any BG
case is not exact. The recorded run used the same 54 previously materialized
files, independently checked against the literal reader. Run
`python3 -B tests/rust_compiler.py` for the separate MIR oracle.

On 7094051 the Rust compiler expected two calls on one line; BG found
neither. The first correction introduced a false positive for a statement
removed by `cfg(any())`. The final candidate excludes it. The compiler
also confirms that a local alias points elsewhere. BG abstains on that
alias; this is a remaining omission, not a successful resolution. Tests
cover 11 module states with visibility, ambiguity, removal, both paths,
attributes and clean rebuilds. [ADR 107](../docs/adr/107.md) defines the
limits. Local evidence: `.build/rust76/`.

### Rust local aliases

On 39036b4 the root and a function-local alias disagreed on the target.
Rust MIR attributed two calls to the other child, including one above
the textual import. Both were missing from the graph. Format 77 matches
all four emitted calls in the fixture, preserving multiplicity and rejecting
the disabled statement. In ten edit states the earlier build failed five
positive transitions; format 77 matches every expected target and clean
rebuild. The original probes are unchanged. Run
`python3 -B tests/rust_compiler.py` and
`python3 -B tests/test_contracts.py -k test_rust_child_alias`.

[Six alternating pairs against 551201e](python-scope-v77.csv) checked
the subsequent format changes on 683 CPython files. Format 77 reports
5,931 unresolved import-call occurrences in all six trials. All call rows
matched in every trial and the first pair matched all eight graph tables.
Median elapsed 1,453.17→1,462.12 ms, CPU 2,496.19→2,524.16 ms, sampled RSS
73,957,376→73,375,744 bytes, storage 30,560,256→30,564,352 bytes.
CPU rose in six pairs (0.17–1.13%) and elapsed in five. RSS moved in
both directions. The added summary accounts for one page. The remaining
differences are adverse observations, not proof of their cause. Compare
the Python summary change alone before blaming the alias resolver.

### Format 77 verification

On dce240e the staged offline `make test` passed. The committed literal
reader reproduced the two layouts directly from the inner packet. All
162 per-engine outcomes matched [the recorded matrix](modules-v76.csv).
The external-call command correctly returned nonzero: ten missing external
targets per layout and no extra targets. CodeGraph release and development
both found all 18. The outputs in `.build/verify77/` include both entry point
hashes, the two pins, all observed endpoints and the test log. The staged
worker differs in hash from the performance-test worker; these builds
do not establish reproducibility or a new competitive speed result.

### Package calls

Format 78, macOS ARM64. [Per-target results](modules-v78.csv) on the same
two layouts improved from 8 to 12 of 18 external calls **per layout**.
Both pinned CodeGraph builds still recovered 18. All three kept 9/9 local
calls and returned no extra probe targets. Java and Go changed; C, C++ and
Ruby still miss both external calls each. The module gate exited nonzero.
No timing or general language-depth claim follows.

With Go and a JDK on PATH, run
`python3 -B benchmarks/package_compilers.py --bin-dir dist`. Go assembly
and Java bytecode identified five direct calls across files, including
repeated calls on one line. Format 77 got 0/5. An intermediate build
missed Java's package prefix. Format 78 got 5/5, no extra cross-file
calls. `python3 -B tests/test_typed_dispatch.py` checks name collisions,
shadowing, changed signatures, malformed files, removals and rebuilds.

The strict performance-only comparison rejected the new reference rows.
All eight graph tables matched on the 1,233 JS/TS files. On 211 language
fixtures, ten package facts were added, none removed; the other seven
tables including all 5,299 edges matched. See [ADR 108](../docs/adr/108.md).
Local logs, hashes and failed runs: `.build/packages78/`.

### Improvement kit

The kit's 32 manifest entries matched. The brief matched the standalone
copy. The 684 source hashes and 3,530 CPython identities match the earlier
packet. The original small check failed to open read-only SQLite on this
Mac. In a separate copy, after the writer exited, we required no nonempty
WAL before opening the checkpointed database immutable. No scoring edits.
Format 68 returned 0/8 imported calls, 2/2 local. Both 77 and 78 returned
8/8 imported, 2/2 local, no extras and exact CLI definitions, callers and
callees. The large original check exited 2 before indexing on all three
builds: missing exact `ssl.py`. Not a zero score or a full pass.

Recheck the joined development positives without running packet code:

```sh
python3 -B benchmarks/improvement_kit.py --kit "$HOME/Downloads/Bloodgraph-Improvement-Kit.zip" \
  --stdlib "$LIB" --bin-dir dist > improvement.json
```

Use the frozen M1 inputs and set `LIB` to the verified CPython Lib directory.
Missing `ssl.py` permits a **partial** report only. A changed input aborts.
The script exits 1 with any exclusion or missed positive. The matched
683-file result, format 78:

| Call form | Absolute | Relative |
|---|---:|---:|
| Bare | 170/170 | 161/161 |
| Module-qualified | 545/549 | 129/142 |

Total 1,005/1,022 imported (format 68: zero), 2,502/2,504 local (two
pager misses). Four excluded identities, 7,814 other observed pairs
unscored, not false positives. Do not treat this as precision evidence.

All 37,476 previously correct JS/TS pairs out of 37,624 remained present,
including 107 found only by BG in the joined comparison. All 35 pairs
found by all three competitors but missing from format 68 still need
review. Start with `recreate` → `FileLock.release` in the frozen CodeGraph
snapshot. The separate `call_delta.py --preservation` replay from format
68 retained 45,721/45,890 exact site identities across eight groups with
no added competing targets. The kit's Veins timings, storage and CLI
targets are historical comparisons, not new release gates or reruns.
Local evidence: `.build/lessons78/`.

### Lazy Python packages

Format 79, local macOS ARM64. The same [improvement kit](#improvement-kit)
command still exits 1. On the 683 matched files, relative module-qualified
calls improved from 129 to **137/142**. Absolute qualified calls stayed
545/549 and bare calls stayed 331/331. Imported pairs rose from 1,005 to
**1,013/1,022**. Nine still miss (four multiprocessing, three idlelib, one
importlib and one turtle). Local pairs remain 2,502/2,504. Four identities
still lack the exact source. The 7,816 unscored pairs are not a precision
estimate. No change to JS/TS pair results, including the 107 exclusive hits.

Two `py_lazy_key` facts permitted eleven new calls and no removals, including
multiplicity. Each addition matched a CPython AST call, caller, relative
import and sibling definition. Eight selected pairs account for nine call
occurrences. The other two are `case.skip` in a decorator and
`_common.load_tzdata` on a fallback path, not unconditional calls. Unresolved
import-call occurrences fell from 5,931 to 5,920.

Run `python3 -B tests/test_contracts.py -k test_python_package_lazy`.
The original six positive states failed on format 78. All 19 final
states matched clean rebuilds, with no decoy or masked-child targets.
Two development builds produced different database bytes in distinct
temporary roots. Their workspace identities differed as expected; all
eight graph tables and coverage matched. This is not a binary reproducibility
claim. See [ADR 109](../docs/adr/109.md) and `.build/lazy79/`.

### Python targets

Format 80, local macOS ARM64. Repeat the [kit command](#improvement-kit)
on the same sources. All 331 bare pairs remained present. Qualified
absolute improved 545→549/549, relative 137→141/142. That is **1,021/1,022**
imported pairs on 683 verified files, up from 1,013. Local pairs stayed
2,502/2,504. Four pairs touching the unavailable ssl.py are still excluded.
The kit correctly exits 1. Its JS/TS report matched format 79 exactly.

The 12 new calls all matched selected endpoints. Source ASTs and symbol
tables verified the call lines, definition lines, imports and scope.
No call or other edge was removed. The other new edge is a reference to
`Thread._bootstrap` passed as a callback at threading.py:994. The unresolved
import counter increased 5,920→5,934: 26 newly identified import calls,
12 resolved, 14 unresolved (including sys, an external module). The 7,816
unscored pairs do not establish precision.

The remaining selected import, `Loader.load_module` in importlib/_abc.py,
calls `_bootstrap._load_module_shim`. In the matched importlib/__init__.py
lines 15–31, the frozen provider takes precedence and only an ImportError
selects the source sibling. A definite source call would be misleading.
Keep that miss visible and investigate a separate conditional relation.
The two local pager sites still have a mutable target.

Run `python3 -B tests/test_contracts.py -k test_python_import_writes -k test_python_delete_subscript -k test_python_conditional_provider`.
Format 79 missed six calls and a callback reference. The candidate matched
the expected calls and blocked replacement, deletion, capture and ambiguous
fallback cases. See [ADR 110](../docs/adr/110.md). Logs and hashes are
under `.build/targets80/`.

### Catch scope on format 81

[Compiler replay](RECEIVERS.md#catch-bindings) fixed the first priority
pair, recreate → FileLock.release. The joined check now recovers
37,480/37,624 pairs (+4), including all 107 previously exclusive pairs
and 1/35 of the three-peer misses. The six exact site gains are not six
new pairs: several sites can name the same endpoints. The Python report
matched format 80. The full command still exits 1.

### Ruby relative loads

Format 82, macOS ARM64. [Same 54-file packet](modules-v82.csv), both
filename layouts: **14/18** external targets, up from 12. Both pinned
CodeGraph builds get 18. All three kept 9/9 local targets and had no
extra probe endpoints. The gate still exits 1: the two C and two C++
external calls in each layout need linkage evidence.

Run `python3 -B benchmarks/ruby_relative.py --bin-dir dist`. Ripper checked
the relative path, declaration, receiver and argument count without
loading the fixture. The repeated same-line call went from 0/2 on
format 81 to 2/2 on 82. The earlier-sorting decoy stayed unlinked.
This is a syntax check, not an independent Ruby execution trace.

Run `python3 -B tests/test_contracts.py -k test_ruby_relative` for 14
states including relative paths, decoys, wrong arity, changed visibility,
interpolation, conditional loads, damage, deletion and restoration.
The first attempt mistook Store.load for the implicit loader and missed
both calls. The final candidate passed all states against clean rebuilds.
Ruby append controls stayed 18/18 and block controls 9/9. Eight graph
tables matched on 1,444 earlier inputs. No timing requalification.
[ADR 112](../docs/adr/112.md). Local evidence: `.build/ruby82/`.

### External linkage

Format 83, macOS ARM64. The [same module replay](#rust-child-modules)
now exits zero. [Per-target results](modules-v83.csv) on both the original
and renamed layouts: **18/18 external and 9/9 local** for Bloodgraph and
both pinned CodeGraph builds. Versus [format 82](modules-v82.csv), only
the two C and two C++ external answers changed on each layout. All
eight changes recovered the intended provider, with no extra endpoints.
These are nine isolated language fixtures, not a mixed-language link test.

- `python3 -B benchmarks/linkage_compilers.py --bin-dir dist` compares
  repeated calls and source lines against Clang 21 LLVM IR, including
  a private namesake. No fixture executable runs. Format 82 missed all
  six. The first patch found six but added two false C++ calls inside
  `noexcept` and a discarded `if constexpr` branch. The revised patch
  matched 3/3 in C and 3/3 in C++, with no extras.
- `python3 -B tests/test_contracts.py -k test_external_linkage` compares
  incremental graphs with rebuilds across 24 C and 31 C++ states.
  Controls cover aliases of function pointers, conflicting definitions,
  repeated prototypes, arity, malformed input, removal and restoration.
- Strict graph equality with format 82 passed across all eight tables
  on the 1,233 JS/TS inputs. It failed on the 211-file depth corpus:
  references increased by three, none removed. All three are definition
  facts at line 1 of `plain.h`, `extension.cc` and `device.cuh` under
  `supplement/`. The other seven tables, including all 5,299 edges,
  matched. Neither header is an eligible provider.

See [ADR 113](../docs/adr/113.md). Raw diagnostics: `.build/linkage83/`.
No new timing or general language-depth claim.

### Namespace recovery on format 84

[TypeScript block ownership](RECEIVERS.md#namespace-parameter-types)
recovered nine of the 34 remaining pairs found by all three peers.
The kit now has 10/35 such recoveries, 107/107 previously exclusive
pairs preserved and 37,489/37,624 total JS/TS pairs. No previously
matched pair was lost. This endpoint-pair measure is distinct from
the eight new exact site answers. The Python results did not change.
The complete kit gate still fails. Raw comparison: `.build/tsnamespace84/kit84.json`.

### Module cache recovery on format 85

[Module declarations](RECEIVERS.md#module-cache-annotations) recover four
more of the original 35 three-peer misses. The kit now records 14/35,
with 21 still missing. Bloodgraph retained 107/107 previously exclusive
pairs and all 37,489 previously matched JS/TS pairs. The new total is
37,493/37,624. The Python report is unchanged. The full gate still fails.
See `.build/lazy-typed85/rc/kit85.json`.

### Result field recovery on format 86

The [six new calls](RECEIVERS.md#instance-fields-on-factory-results)
recover two more of the original 35 three-peer misses. The kit now
records 16/35 recovered, 19 missing. All 37,493 previous JS/TS hits
survive, including 107/107 exclusive pairs. Total: 37,495/37,624.
The Python report is unchanged and the full gate still fails. See
`.build/field86/rc/kit86.json`. These are endpoint pairs, not sites.

### Expanded package control

The original five-call result above covered direct Go functions and
static Java calls. The check now also counts three Go receiver calls
and the instance call in Java's shadowing case. [Format 104](DEPTH.md#package-parameter-calls)
matched all nine, including the original five.
