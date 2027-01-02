# Task context costs

Format 146 revision 6 versus [64f93da](https://github.com/RobLe3/bloodgraph/commit/64f93da44cdf1cd5aca8879fe17881326622ad51),
macOS ARM64, Blood 0.0.28. [ADR 182](../docs/adr/182.md) splits output
formatting without changing graph selection. These are internal comparisons.

## Reproduction

Use two trusted checkouts with built pairs, the pinned compiler and
cached packages. Run serially. OLD and NEW are absolute checkout paths.

```sh
python3 -B benchmarks/context_render.py "$OLD" "$NEW" > render.jsonl
python3 -B benchmarks/context_cost.py "$OLD/dist" "$NEW/dist" > cli.jsonl
```

[Renderer probe](context_render.py): compile just the formatting section
from each checkout with the same driver. Compare full bytes once, then
verify aggregate lengths in each timed process. Alternate order over
12 paired batches. Divide elapsed and child CPU by calls per process
(32 for ordinary rows, four for wide). Medians in µs include amortized
startup and input decoding. Synthetic rows include callbacks and Unicode.
The 45-block stress input deliberately exceeds the CLI's five-block selection
limit. It is not typical daily use.

| Input | Format | Elapsed before → after | CPU before → after |
|---|---|---:|---:|
| 60 nodes, 45 blocks | JSON | 161 → 135 | 112 → 87 |
| 60 nodes, 45 blocks | Markdown | 176 → 182 | 116 → 115 |
| 60 nodes, no code | JSON | 111 → 97 | 66 → 56 |
| 60 nodes, no code | Markdown | 106 → 102 | 60 → 59 |
| 100 nodes, long names | JSON | 1,251 → 1,112 | 792 → 661 |
| 100 nodes, long names | Markdown | 1,152 → 1,052 | 702 → 635 |

JSON CPU fell in all three cases on both runs. Markdown varied:
45-block elapsed reversed direction and no-code CPU rose 72 → 76 µs
in the first run. No general Markdown improvement established.

## End to end

[CLI probe](context_cost.py): one real index per graph. Two warm-up pairs
then 20 alternating pairs per cell, 320 measured processes. Verify all
stdout bytes, including truncation and Unicode. Median milliseconds:

| Callers | Format | Code | Elapsed before → after | CPU before → after |
|---:|---|---|---:|---:|
| 24 | Markdown | yes | 8.40 → 8.39 | 5.83 → 5.63 |
| 24 | Markdown | no | 7.74 → 7.78 | 5.26 → 5.21 |
| 24 | JSON | yes | 8.25 → 8.07 | 5.58 → 5.63 |
| 24 | JSON | no | 7.68 → 7.98 | 5.45 → 5.57 |
| 110 | Markdown | yes | 9.44 → 9.39 | 6.96 → 6.95 |
| 110 | Markdown | no | 8.70 → 8.91 | 6.30 → 6.29 |
| 110 | JSON | yes | 9.51 → 9.47 | 7.12 → 6.96 |
| 110 | JSON | no | 8.75 → 8.62 | 6.38 → 6.43 |

Output matched in every case. The largest median increase was 0.30 ms
for ordinary no-code JSON. Its isolated renderer improved, so profile
startup and worker costs separately before assigning cause. Do not claim
end-to-end acceleration, lower peak memory or a competitive win.

Local evidence: `.build/context146/`. The diagnostic driver initially
lacked Env, an early wrapper looked for a result before scratch cleanup,
and lint did not accept the build-only offline flag. A smoke fixture
omitted sources needed for self-indexing. Corrected runs passed.
