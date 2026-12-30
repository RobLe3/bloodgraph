# M2 development replay, 2026-12-30

**Not a replacement pass.** Bloodgraph lost one Excalidraw caller question relative to each reference, and its TypeScript source median missed the 20% improvement target. Output detail, graph page limits and vendor coverage differed. The protected 100 questions have not been opened.

[Aggregated cells](development.csv) · [Workload and commands](SEMANTIC.md) · [Gates](README.md)

Each run used 300 development questions × 30 repetitions × two loads × three engines = 54,000 replies. The first run used `c97aaa9`; the optimized run used `9b951b8`. Both ran on the M1 host with other activity, including builds, and fixed files. These are native Bloodgraph requests versus CodeGraph 1.6.7 and 84428f98. The engine order rotated by project. This is not a counterbalanced comparison of the two Bloodgraph revisions. Neither run tested watching or subsequent resolver changes.

## Correctness

Both runs returned the same exact counts at both loads with no tool errors. All 30 attempts must pass for a question to count.

| Task | Bloodgraph | Release | Development |
|---|---:|---:|---:|
| Callers | 64/75 | 64/75 | 64/75 |
| Callees | 65/75 | 63/75 | 63/75 |
| First location | 75/75 | 74/75 | 74/75 |
| Located source, optimized run | 75/75 | 74/75 | 74/75 |

**Scoring correction:** The CSV retains the original raw source inclusion field. It recorded 0/75 for each reference because their replies prefix lines with numbers. A synthetic control reproduced the display difference. A separate single-pass check on the earlier binaries and the optimized load test both recovered 74/74 application declarations per reference after verifying locations and removing labels. The remaining vendor question concerned a file omitted by both references. This is not an application source advantage.

The pooled caller tie hides 26/30 versus 25/30 on TypeScript and 11/15 versus 12/15 on Excalidraw. Graph scoring uses bounded, in-scope name/file sets. It can count an interface as the implementation of the same name or treat a nested callback as an extra call. Those cases require independent adjudication. Bloodgraph returned up to 100 direct neighbors, the references defaulted to 20. The results describe defaults, not equal amounts of work.

## TypeScript warm reads at 9b951b8

Median of question medians / median of question p95s, in ms. Each task had 30 questions.

| Task | Clients | Bloodgraph | Release | Development |
|---|---:|---:|---:|---:|
| Callers | 1 | .142 / .207 | .423 / .640 | .426 / .586 |
| Callees | 1 | .164 / .235 | .432 / .579 | .436 / .582 |
| Lookup | 1 | .120 / .174 | .567 / .757 | .567 / .731 |
| Source | 1 | .837 / .940 | .870 / 1.415 | .918 / 1.213 |
| Callers | 8 | .280 / .345 | 2.038 / 2.751 | 2.049 / 2.802 |
| Callees | 8 | .315 / .379 | 1.979 / 2.790 | 1.956 / 2.737 |
| Lookup | 8 | .231 / .314 | 2.030 / 2.871 | 2.037 / 3.014 |
| Source | 8 | 1.042 / 1.194 | 2.119 / 2.917 | 2.128 / 3.150 |

The CSV gives p99, text bytes (`size`), attempts (`n`), item counts and ratios per task, suffix, project and load. On reference rows the latency intervals are lower:upper endpoints for Bloodgraph/reference using the paired 95% bootstrap. A blank is unavailable, not zero. Compare like outputs before crediting size. In particular, the references add line labels and navigation trails.
