# M2 second sample: commitments before comparison

The [first attempt failed](M2.md). Its protected cases stay retired. This sample uses different repositories, not another partition of the same files. No Bloodgraph or CodeGraph results were used to select the projects, files, questions or quotas.

| Project | Source | Files | Development / protected per task |
|---|---|---:|---:|
| Vite | `vitejs/vite`, plus `sindresorhus/ky` under `vendor/ky` | 138 + 31 | 30 / 10 |
| Vue | `vuejs/core` | 234 | 30 / 10 |
| TanStack Router | `TanStack/router` | 630 | 15 / 5 |

[Preparation](refresh.py) pins the four Git revisions, reads ordinary source blobs without executing them, and excludes files matching any previous snapshot by SHA-256. No file digest occurs in two projects. Within a project the compiler excludes duplicate function names. The [same compiler, random file partition and four tasks](SEMANTIC.md) yield 300 development and 100 protected questions. Vendor files are present, not guaranteed to be sampled. Report empty cells as unmeasured.

| SHA-256 | Commitment |
|---|---|
| Source manifest | `47c72f50490ee02f73853b3fcf99a19a804c122a45e632f1815ff57ca96c4f14` |
| Development | `7e000be365aed62a8c737422ed4378082bb62583cd20d4258bcc9eb16b0a74cb` |
| Protected | `911b24be0ecd07d282d4aa314d4ed1e798a09b8f726a70f8ba5e676ba7083cc9` |

For a new experiment, clone the four repositories under `.build/round2/repos/` using the final component of each name, with the pinned commits available. Prepare M1 inputs and the compiler as before. Run `python3 benchmarks/refresh.py`, then `python3 benchmarks/round2.py freeze --node "$NODE24"` **once**. A new random split is a different experiment; it cannot substitute for these commitments. Keep the private keys and responses outside Git. The preparation and freeze steps refuse to overwrite existing directories.

Run `python3 benchmarks/round2.py development --paired --node "$NODE24"` on the committed split. Add `--load` for 30 repetitions each at one and eight clients; repeat with `--reverse`. Use matching compatibility requests, located source and per-cell scoring. Require no lost exact answers, no unstable answers or tool errors, and no precision or recall regression in any comparable cell. For each project's application TypeScript tasks require upper 95% timing ratios of at most 0.8 for both p50 and p95 in both orders and loads. Report unmeasurable intervals separately, never as passes. Retain the original development comparison, freshness and rebuild checks.

Do not run protected cases until a separate reviewed candidate registration binds the build, scoring code, two complete development runs and these commitments. A failed or interrupted evaluation consumes its single attempt. The original evaluation directory is not used for this experiment.

## Development observations

Single pass with the compatibility limits. Located source checks the path, first line and declaration text; it does not demand identical presentation. Each CodeGraph build scored the same counts.

| Task | Bloodgraph, v18 index | Bloodgraph, v20 index | Bloodgraph, v21 index | CodeGraph 1.6.7 and development, each |
|---|---:|---:|---:|---:|
| Callers | 65/75 | 73/75 | 74/75 | 61/75 |
| Callees | 65/75 | 70/75 | 70/75 | 60/75 |
| First location | 71/75 | 74/75 | 74/75 | 72/75 |
| Located source | 68/75 | 75/75 | 75/75 | 67/75 |
| Total | 269/300 | 292/300 | 293/300 | 260/300 |

The first run lost three exact answers despite a higher total. After the object-method, default import and ranking changes at `5b90cca`, one Vite caller still failed. It invoked a method on a nullable service with a fallback. The v21 worker links the call when both alternatives resolve to one declaration, not if the subclass overrides it. No exact losses remain on this development pass. The seven misses were one location and six graph answers with seven extra endpoints. These measurements do not establish warm latency, protected accuracy or general TypeScript completeness.

## Candidate verification

Run the two load orders into new private JSONL files on the same clean revision. Use `python3 benchmarks/matched.py --round2 FORWARD REVERSE` to audit aggregates. Then run `python3 benchmarks/qualification.py plan --round2 FORWARD REVERSE --node "$NODE24"` outside the registration file. If it succeeds and separate freshness checks pass, review the output and commit it as `benchmarks/M2-second-candidate.json` in a dedicated registration commit. Only the progress note may accompany it.

Only after recording that registration in #26, replace `plan` with `evaluate-once` on the same inputs. The command consumes the attempt before reading the private sample, including on failure. Review only aggregate cells. Never feed an individual withheld answer back into development. The CLI refuses evaluation on the retired first corpus.

## 1e5d550: development passed, freshness failed

[Matched development cells](m2-second-1e5d550-development.csv) · [Edit matrix](m2-second-1e5d550-edits.csv)

All four combinations of order and load scored 293/300 versus 260/300 on both references: 33 gains, no exact losses, no tool errors and no varying pass/fail results. The 108,000 answers cover two orders, one and eight clients, 30 rounds and three engines. No measured cell lost precision or recall. The largest upper bounds of the application TypeScript timing ratios were 0.369 (p50) and 0.336 (p95). A single-question group cannot support a paired interval.

The 180 linked edits passed. All 90 high fan-in answers were correct and all nine sampled rebuilds agreed, but one TypeScript rename took 2,115 ms. **No registration or protected run.** The previous worker's 30/30 on this workload cannot qualify this binary. The host was shared.

Use `python3 benchmarks/edit_score.py --bin-dir DIR LOGS...` with the nine complete JSONL edit files. This checks the binaries, M1 source manifest, per-client locations on the linked workload, ordered edit sequence, rebuild controls and time limit. The high fan-in log records the runner's all-client verdict, not each raw reply. A timing miss produces the aggregate report and a nonzero exit.

### Why the development answers differ

A review of the **development** sources and indexed edges explains the seven extra graph endpoints. It does not change any score.

| Count | Cause | Next test |
|---:|---|---|
| 3 | Calls inside explicitly marked callback arguments are included in compatibility answers. The compiler key stops at nested functions. | Compare inclusive callers and the separate native direct-only view. |
| 3 | Calls inside arrow-valued object fields are attributed to the enclosing function (one Vue caller and two Router callees). These lack the callback marker. | Give function-valued fields their own scopes, including returned literals. |
| 1 | Vite has both an interface signature and an implementation with the same name and file. A typed call reaches the interface; the key selects concrete bodies. The matched scorer compares name and file, not declaration ID. | Score interface obligations separately from concrete calls and compare by declaration span. |

One first-location answer also differs. A local arrow and an object method have the same name in separate files. The engine includes both in the index, but the key only admits declarations and methods with bodies. Preserve the alternatives and address ranking separately. Do not remove symbols or change the registered scoring rules to improve the result.

## 815c281: M2 passed on the second sample

[Registration](M2-second-candidate.json) · [Prior notice](https://github.com/RobLe3/bloodgraph/issues/26#issuecomment-8225024054) · [Development](m2-second-development.csv) · [Withheld](m2-second-holdout.csv) · [Edits](m2-second-edits.csv)

Each column below holds independently in both orders, at one and eight clients. Each question had to pass all 30 repetitions. Each reference scored the same counts. The 144,000 replies are repeated observations, not 144,000 independent questions.

| Task | Development | CodeGraph, each | Protected | CodeGraph, each |
|---|---:|---:|---:|---:|
| Callers | 74/75 | 61/75 | 25/25 | 24/25 |
| Callees | 70/75 | 60/75 | 21/25 | 16/25 |
| First location | 74/75 | 72/75 | 24/25 | 24/25 |
| Located source | 75/75 | 67/75 | 25/25 | 24/25 |
| Total | 293/300 | 260/300 | 95/100 | 88/100 |

Bloodgraph gained 33 development and seven protected answers without losing any exact answer. Across the 50 withheld graph questions it returned 96 correct endpoints and four extras. Each reference returned 91 correct endpoints, missed five and added 21. No comparable group regressed in graph precision or recall. No tool errors or varying pass/fail results were recorded. Located source checks declaration bytes and location, not presentation or surrounding context.

The largest upper bounds of the 95% timing ratios for application TypeScript were 0.373/0.380 (p50/p95, development) and 0.382/0.383 (protected), below 0.8. No intervals for one development vendor source question or three single-question protected TSX groups (location, source and callees). No protected vendor coverage. Shared macOS ARM64 host, fixed trees, watching disabled. Different response details prevent interpreting timing as a win at equivalent output.

On the original three projects, 180/180 linked and 90/90 high fan-in edits finished correctly within two seconds. The slowest took 1,642.176 ms. All nine sampled rebuilds agreed. Separate controls covered active replacement, refused writes, source bounds and task-context limits. These checks cover observed behavior, not all concurrent write schedules.

Retire this split as well. Keep both reservations and the first failure. Do not inspect individual protected responses or reuse them to tune the engine. A future material change needs fresh evidence. This milestone does not qualify broader language coverage, competitive resource targets or a switch from CodeGraph.
