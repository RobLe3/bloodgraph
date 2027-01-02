# Source preview measurements · 0.1.0-alpha.2

The independent Linux x64 review on 2 January 2027 used
[format 148 r2](https://github.com/RobLe3/bloodgraph/commit/bf2b7d89f4008d45df4a66f20e2fcff9eaa34e5e).
The [default-branch merge](https://github.com/RobLe3/bloodgraph/commit/f152ea3d0cf802ea199e551f7984e316e0ab6c65)
differs from that checkpoint only in two README lines. The reviewer
built from source, not a distribution artifact. The macOS ARM64
default-branch clone separately passed the preview, CLI, SDK and MCP
checks. Neither test qualifies a release platform.

## Coverage

[All 80 Quickcheck rows](breadth-v148.csv) match the earlier
[format 137 table](breadth-v137.csv) by language and naming layout.
Per layout: 40/40 full symbol sets, 39/40 complete projects, 118/120
exact calls, no wrong targets. Swift missed both external calls.
These are 40 small projects run twice, not 80 independent projects.
The Scala row does not cover Scala-to-Kotlin calls. An unrelated Scala
import hid three of four cross-language links in a separate review
fixture. Do not rely on an empty result as proof of non-use.

## Linux indexing

The [24 observations](preview-linux-v148.csv) compare **Bloodgraph
against itself** on three source snapshots. Four pairs per input with
format 147 r2 first, then 148 r2 twice, then 147 r2. Each run used a
fresh index and warm filesystem caches. Report the median of each
revision's four values. Peak RSS is the largest process measurement
from wait4 for each run, not the combined resident memory of the process
tree. Times in seconds, memory in MiB. Lower is better.

| Source | Elapsed, 147 → 148 | Faster pairs | CPU, 147 → 148 | Peak RSS, 147 → 148 |
|---|---:|---:|---:|---:|
| CodeGraph | 9.073 → 8.558 | 2/4 | 13.797 → 15.509 | 139.75 → 143.11 |
| Excalidraw | 5.202 → 4.322 | 3/4 | 8.476 → 9.021 | 59.53 → 63.39 |
| TypeScript | 11.911 → 11.381 | 2/4 | 18.487 → 18.724 | 148.57 → 152.22 |

The reviewer reported matching CLI counts and nine graph tables.
We checked the report counts and recalculated the figures from the
supplied observations. We did not independently repeat those Linux
runs. These samples do not isolate the effect of parser buffering.
The [macOS parser experiment](VEINS.md#bounded-parser-window) holds
the revision fixed. Neither comparison updates the historical Linux
launch comparison with other tools.

## Check the evidence

The owner-provided review kit passed 171/171 file checksums. The
CSV files retain the Quickcheck fields used in the matrix and the
numeric timings and CLI counts used in the chart. The input files
inside the kit have these SHA-256 digests:

- `evidence/output/quick.json`: `d71c084ff617c3a788f33a42d18900cfd5b01a4a58c985dfd7cefd1ebba1566e`
- `evidence/timing.jsonl`: `c76df5429ad7c44087ddf14fa280b2bb6cdecb27e11a01a6123053ec9e77c33a`

Run `python3 -B scripts/readme_matrix.py --check` and
`python3 -B scripts/readme_preview.py --check`. The latter checks both
SVGs and the offline explorer. Rebuild the external ZIP with
`python3 -B benchmarks/portable/pack.py` after changing the explorer.
