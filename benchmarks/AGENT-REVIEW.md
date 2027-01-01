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
