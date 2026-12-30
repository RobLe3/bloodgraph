# M2 development replay, 2026-12-30

**Not a replacement pass.** In the first two runs, Bloodgraph lost one Excalidraw caller question relative to each reference, and its TypeScript source median missed the 20% improvement target. Output detail, graph page limits and vendor coverage differed. The [third run](#repeated-source-verification-at-b86efea) improved source latency but did not clear the eight-client tail gate. The protected 100 questions have not been opened.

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

## Repeated source verification at b86efea

A third 54,000-reply replay used the same frozen inputs and a bounded verified-source cache. Each hit reread the entire file. The cache retains up to 8 MiB of text per worker. No tool errors. For both client counts, Bloodgraph returned 66/75 exact caller sets, 66/75 callee sets, 75/75 first locations and 75/75 located declarations. Both references returned 64, 63, 74 and 74 respectively. The raw inclusion caveat above still applies. These figures predate the structural field resolver.

TypeScript source latency in ms, using the same per-question aggregation:

| Clients | Bloodgraph median / p95 | Release | Development |
|---|---:|---:|---:|
| 1 | .229 / .322 | .769 / .924 | .813 / 1.046 |
| 8 | .471 / 2.334 | 2.101 / 2.940 | 2.193 / 2.915 |

The one-client median and p95 ratios both stayed below 0.8 throughout the paired intervals. The eight-client p95 point ratio against development was 0.8005, with a 95% interval of 0.4274–1.1001. **The tail target remains unverified.** Builds and tests ran during this shared-host replay. Repeat without concurrent work, measure retained memory and compare equal output and freshness settings before claiming a win.

## Repeat at 7260304

This replay used the current receiver and scanner changes, without another Bloodgraph build during the run. The shared host was not reserved. All 54,000 responses completed without tool errors. Both loads produced 283/300 always-exact Bloodgraph answers (67 callers, 66 callees, 75 first locations, 75 source). The separate located-source measure remained at 75/75 versus 74/75 for each reference.

On the TypeScript snapshot all eight task/load combinations had upper paired 95% ratio bounds below 0.8 for median and p95 against both references. The largest upper bounds were 0.650 and 0.576 respectively. Source at eight clients measured 0.516/1.015 ms median/p95 versus 2.127/3.289 and 2.597/3.770 ms. The p95 ratio interval against release was 0.247–0.516. This clears the 20% timing target **in this development run**, not the stricter competitive gate. The prior tail miss, differing reply details and caps, shared host, disabled watching, and untested holdout still matter.

## Repeat at 625d89a

All 54,000 replies completed without tool errors. At each load Bloodgraph returned 68/75 exact caller sets, 66/75 callee sets, 75/75 first locations and 75/75 source answers. Located source was 75/75 versus 74/75 per reference. TypeScript callers were 27/30 versus 25/30 and callees 25/30 versus 24/30. The highest TypeScript upper ratio bounds were 0.663 for median and 0.597 for p95. These are native defaults on unchanged files, not a comparison of equal page sizes, output details or active-write costs. Do not extrapolate to the protected sample.

## Matched compatibility replay at cd61121

Both orders completed all 54,000 replies without tool errors. The [180 scored cells](matched.csv) separate the two orders, loads, projects, languages, vendor status, tasks and engines. In all four order/load combinations Bloodgraph gained eight exact answers and lost none compared with either reference. No question changed pass/fail across its 30 repetitions. The source row below uses the independent location and content check, not raw inclusion.

| Task | Bloodgraph | Release | Development |
|---|---:|---:|---:|
| Callers | 67/75 | 64/75 | 64/75 |
| Callees | 66/75 | 63/75 | 63/75 |
| First location | 75/75 | 74/75 | 74/75 |
| Located source | 75/75 | 74/75 | 74/75 |
| Total | 283/300 | 275/300 | 275/300 |

The first-location gain came from application TypeScript and the located-source gain from vendor JavaScript. Compared with native defaults the 20-neighbor cap lost three expected callers on one Excalidraw question. Each pass missed three graph items and returned 18 extras versus 11 misses and 37 extras per reference. These counts apply only inside the eligible partition, not to all graph edges.

On the TypeScript repository the largest upper paired ratio bounds for median/p95 were 0.627/0.542 forward and 0.701/0.622 reverse. Both orders clear the development 20% timing hurdle; neither demonstrates the competitive 50% target across cells. This measures fixed-tree warm requests on a shared host. Diagnostic builds overlapped part of reference indexing, which was not timed here. Matched arguments do not guarantee equivalent evidence, automatic freshness or equal index coverage. The protected sample remains unused.
