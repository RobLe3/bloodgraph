# M1 clean-checkout replay

The independent build reproduced all 21,600 ordered top-ten location lists and error flags from the [first run](M1.md), the nine initial index audits and all 90 edit outcomes. This was a reproduction on the same host, not independent certification. **Do not replace CodeGraph.** Bloodgraph still stores fewer calls on every snapshot.

## Conditions

[Commit 37f1e1b](https://github.com/RobLe3/bloodgraph/tree/37f1e1b083b78cdd4391fb8902e2fc74958b9810) from a separate public clone, before subsequent resolver changes. The fresh build passed `make test` and the MCP profile checks. Both source preparations had the [frozen manifest](LOOKUPS.md). Release = CodeGraph 1.6.7; development = 84428f98. Host: macOS ARM64, 16 logical cores and 128 GiB RAM. Other work ran on the host. Timing intervals do not account for that load or unequal features.

## Fresh indexes

Medians across ten trials per cell, rotating order. CPU is child CPU time. RSS is sampled every 100 ms. MB includes index side files. Defs counts indexed question targets out of 40. An index audit was identical across all ten trials for each cell. Intervals are paired 95% bootstrap intervals on Bloodgraph/reference wall time.

| Project | Engine | Files | Defs | Call rows | Wall s | CPU s | RSS MiB | MB | Ratio interval |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| codegraph | bloodgraph | 362 | 40 | 20,706 | 2.59 | 2.55 | 90 | 35.3 | — |
| codegraph | release | 356 | 20 | 25,295 | 5.09 | 18.49 | 1669 | 71.6 | 0.472–0.522 |
| codegraph | development | 356 | 20 | 25,295 | 5.16 | 18.31 | 1724 | 71.6 | 0.485–0.516 |
| typescript | bloodgraph | 321 | 40 | 48,941 | 3.57 | 3.55 | 102 | 62.8 | — |
| typescript | release | 321 | 40 | 63,782 | 89.39 | 234.11 | 1801 | 99.8 | 0.038–0.041 |
| typescript | development | 321 | 40 | 63,782 | 88.65 | 232.61 | 1827 | 99.8 | 0.040–0.041 |
| excalidraw | bloodgraph | 550 | 40 | 7,445 | 1.31 | 1.30 | 28 | 22.8 | — |
| excalidraw | release | 550 | 40 | 14,240 | 3.15 | 9.16 | 827 | 43.4 | 0.378–0.434 |
| excalidraw | development | 550 | 40 | 14,240 | 3.20 | 9.21 | 870 | 43.4 | 0.390–0.430 |

Both references skipped the six vendor files. Bloodgraph had three recovery warnings on the CodeGraph snapshot. Neither call counts nor timings establish graph quality. The coverage and graph differences rule out a competitive win.

## Warm definition lookups

Thirty repetitions per question, one or eight clients. First and top ten require every repetition to succeed. P/R/F1 are precision, recall and F1 at rank one across attempts. No tool errors. Latencies (ms) are medians of question percentiles. Bytes measure reply text, not equivalent evidence. The tools differ in detail. Repeated reads may hit caches. The references used a shared daemon at eight clients after an earlier direct-mode setup failed. Daemon CPU was unavailable. Watching was off.

| Project, suffix × clients | Engine | N | First | Top ten | P/R/F1 | Bytes | p50 | p95 | p99 |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| codegraph.js vendor ×1 | bloodgraph | 20 | 19 | 20 | 0.950/0.950/0.950 | 67.5 | 0.060 | 0.082 | 0.092 |
| codegraph.js vendor ×1 | release | 20 | 0 | 0 | 0.000/0.000/0.000 | 43.0 | 1.260 | 1.504 | 1.644 |
| codegraph.js vendor ×1 | development | 20 | 0 | 0 | 0.000/0.000/0.000 | 43.0 | 1.286 | 1.539 | 1.735 |
| codegraph.ts ×1 | bloodgraph | 20 | 20 | 20 | 1.000/1.000/1.000 | 66.0 | 0.060 | 0.078 | 0.087 |
| codegraph.ts ×1 | release | 20 | 20 | 20 | 1.000/1.000/1.000 | 153.5 | 0.496 | 0.633 | 0.684 |
| codegraph.ts ×1 | development | 20 | 20 | 20 | 1.000/1.000/1.000 | 153.5 | 0.519 | 0.623 | 0.701 |
| codegraph.js vendor ×8 | bloodgraph | 20 | 19 | 20 | 0.950/0.950/0.950 | 67.5 | 0.171 | 0.304 | 0.326 |
| codegraph.js vendor ×8 | release | 20 | 0 | 0 | 0.000/0.000/0.000 | 43.0 | 2.349 | 4.457 | 8.419 |
| codegraph.js vendor ×8 | development | 20 | 0 | 0 | 0.000/0.000/0.000 | 43.0 | 2.309 | 4.392 | 8.204 |
| codegraph.ts ×8 | bloodgraph | 20 | 20 | 20 | 1.000/1.000/1.000 | 66.0 | 0.189 | 0.326 | 0.361 |
| codegraph.ts ×8 | release | 20 | 20 | 20 | 1.000/1.000/1.000 | 153.5 | 1.985 | 2.856 | 3.368 |
| codegraph.ts ×8 | development | 20 | 20 | 20 | 1.000/1.000/1.000 | 153.5 | 2.015 | 2.946 | 3.330 |
| typescript.ts ×1 | bloodgraph | 40 | 40 | 40 | 1.000/1.000/1.000 | 88.0 | 0.054 | 0.067 | 0.088 |
| typescript.ts ×1 | release | 40 | 39 | 40 | 0.975/0.975/0.975 | 220.0 | 0.537 | 0.726 | 0.826 |
| typescript.ts ×1 | development | 40 | 39 | 40 | 0.975/0.975/0.975 | 220.0 | 0.520 | 0.674 | 0.770 |
| typescript.ts ×8 | bloodgraph | 40 | 40 | 40 | 1.000/1.000/1.000 | 88.0 | 0.181 | 0.314 | 0.342 |
| typescript.ts ×8 | release | 40 | 39 | 40 | 0.975/0.975/0.975 | 220.0 | 1.981 | 3.067 | 3.786 |
| typescript.ts ×8 | development | 40 | 39 | 40 | 0.975/0.975/0.975 | 220.0 | 2.015 | 2.994 | 3.478 |
| excalidraw.ts ×1 | bloodgraph | 38 | 37 | 38 | 0.974/0.974/0.974 | 85.5 | 0.051 | 0.065 | 0.074 |
| excalidraw.ts ×1 | release | 38 | 35 | 38 | 0.921/0.921/0.921 | 252.0 | 0.513 | 0.633 | 0.690 |
| excalidraw.ts ×1 | development | 38 | 35 | 38 | 0.921/0.921/0.921 | 252.0 | 0.515 | 0.684 | 0.765 |
| excalidraw.tsx ×1 | bloodgraph | 2 | 2 | 2 | 1.000/1.000/1.000 | 77.0 | 0.053 | 0.072 | 0.115 |
| excalidraw.tsx ×1 | release | 2 | 2 | 2 | 1.000/1.000/1.000 | 190.0 | 0.508 | 0.614 | 0.729 |
| excalidraw.tsx ×1 | development | 2 | 2 | 2 | 1.000/1.000/1.000 | 190.0 | 0.512 | 0.623 | 0.811 |
| excalidraw.ts ×8 | bloodgraph | 38 | 37 | 38 | 0.974/0.974/0.974 | 85.5 | 0.174 | 0.301 | 0.342 |
| excalidraw.ts ×8 | release | 38 | 35 | 38 | 0.921/0.921/0.921 | 252.0 | 2.003 | 3.041 | 3.631 |
| excalidraw.ts ×8 | development | 38 | 35 | 38 | 0.921/0.921/0.921 | 252.0 | 2.025 | 3.189 | 3.997 |
| excalidraw.tsx ×8 | bloodgraph | 2 | 2 | 2 | 1.000/1.000/1.000 | 77.0 | 0.163 | 0.294 | 0.333 |
| excalidraw.tsx ×8 | release | 2 | 2 | 2 | 1.000/1.000/1.000 | 190.0 | 1.975 | 2.955 | 3.369 |
| excalidraw.tsx ×8 | development | 2 | 2 | 2 | 1.000/1.000/1.000 | 190.0 | 1.963 | 3.066 | 3.224 |

Application first results: 99/100 for Bloodgraph and 96/100 for each reference at both loads. Vendor coverage is not matched. Two TSX questions cannot qualify TSX; this suite has no JSX, Rust, Blood or Ruby questions.

### Paired 95% timing intervals

Bloodgraph divided by reference. Resample paired questions 2,000 times, not individual requests. Small samples and repeated cached queries limit interpretation.

| Workload | Reference | p50 ratio | p95 ratio |
|---|---|---:|---:|
| codegraph.js vendor ×1 | release | 0.043–0.054 | 0.048–0.061 |
| codegraph.js vendor ×1 | development | 0.043–0.053 | 0.049–0.064 |
| codegraph.ts ×1 | release | 0.119–0.124 | 0.120–0.133 |
| codegraph.ts ×1 | development | 0.113–0.118 | 0.121–0.133 |
| codegraph.js vendor ×8 | release | 0.070–0.084 | 0.049–0.089 |
| codegraph.js vendor ×8 | development | 0.071–0.087 | 0.050–0.099 |
| codegraph.ts ×8 | release | 0.092–0.101 | 0.104–0.118 |
| codegraph.ts ×8 | development | 0.090–0.103 | 0.100–0.117 |
| typescript.ts ×1 | release | 0.099–0.102 | 0.087–0.098 |
| typescript.ts ×1 | development | 0.101–0.106 | 0.092–0.104 |
| typescript.ts ×8 | release | 0.087–0.099 | 0.094–0.108 |
| typescript.ts ×8 | development | 0.086–0.097 | 0.097–0.112 |
| excalidraw.ts ×1 | release | 0.097–0.103 | 0.096–0.107 |
| excalidraw.ts ×1 | development | 0.096–0.103 | 0.089–0.100 |
| excalidraw.tsx ×1 | release | 0.100–0.110 | 0.104–0.129 |
| excalidraw.tsx ×1 | development | 0.100–0.108 | 0.101–0.129 |
| excalidraw.ts ×8 | release | 0.081–0.091 | 0.094–0.106 |
| excalidraw.ts ×8 | development | 0.080–0.091 | 0.088–0.103 |
| excalidraw.tsx ×8 | release | 0.068–0.098 | 0.091–0.106 |
| excalidraw.tsx ×8 | development | 0.081–0.084 | 0.084–0.107 |

## Explicit refresh

Ten cycles per engine on a control file plus one changing file. All first answers and live controls passed. Times include editing, explicit sync and the first MCP response. This does not test watching.

| Engine | Edit | Passed | Median ms | Worst ms |
|---|---|---:|---:|---:|
| bloodgraph | add | 10/10 | 8.02 | 8.53 |
| bloodgraph | rename | 10/10 | 7.84 | 9.61 |
| bloodgraph | delete | 10/10 | 6.32 | 7.25 |
| release | add | 10/10 | 249.45 | 268.19 |
| release | rename | 10/10 | 252.85 | 260.59 |
| release | delete | 10/10 | 233.58 | 255.00 |
| development | add | 10/10 | 254.50 | 267.25 |
| development | rename | 10/10 | 254.43 | 257.58 |
| development | delete | 10/10 | 240.31 | 245.23 |

Follow [the reproduction steps](LOOKUPS.md) at the measured revision. Compare independently scored call edges, source fidelity and freshness on the [M2 split](SEMANTIC.md) before drawing conclusions about newer versions. The [replacement checklist](../docs/PARITY.md) remains open.
