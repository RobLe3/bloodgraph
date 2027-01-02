# Paired benchmark protocol

## Run outside this checkout

Download the [benchmark ZIP](Bloodgraph-Benchmark.zip) and [checksum](Bloodgraph-Benchmark.zip.sha256) together. The [reviewer guide](portable/README.md) is also inside the ZIP. From the download directory:

```sh
shasum -a 256 -c Bloodgraph-Benchmark.zip.sha256 && python3 -I -B Bloodgraph-Benchmark.zip verify
```

Start with `quick` for language coverage. Use `sdk` for reader correctness, `depth` for graph differences, `prepare` and `paired` for the lookup comparison, and `fresh` for the standard edit matrix. The smoke run tests setup, not superiority. Maximum-load stress and private release evaluations are separate.

Maintainers: from the repository root, run `python3 -B benchmarks/portable/pack.py --check` to detect drift. After changing a bundled source, omit `--check` to regenerate the ZIP and checksum. The builder reuses only the digest-pinned Quickcheck archive from the previous ZIP. To bootstrap, supply `--quickcheck /path/to/Bloodgraph-Quickcheck.zip`. Never bundle results, installations or user workspaces.

## Compare matched runs

Pin CodeGraph release 1dd70eb2, development 84428f98 and the candidate. Verify the native kernel actually loads. Use identical public snapshots of CodeGraph, Microsoft TypeScript and Excalidraw with explicit manifests and filter settings. Freeze 40 independently scored questions per project (100 application, 20 vendor overall). Never count skipped subjects as passes.

Alternate A/B and B/A order on the same host. Collect ten paired fresh-index trials and 30 warm repetitions per query after warm-up, separating response caching from index warming. Run one and eight clients. Record revision, hardware, setup failures, CPU, peak RSS, index bytes, exact answers, item precision/recall/F1, definition and edge coverage, emitted source volume and p50/p95/p99 latency per project, language and condition. Test 30 edits including rename and deletion. Report counts and paired intervals, not just percentages. Store raw results locally.

Keep earlier milestone thresholds separate from [release acceptance](../GOAL.md). Against the strongest eligible reference per metric, require at most half the elapsed time, CPU and remaining accuracy, precision and recall errors. Match perfect results. Reduce memory, storage and equivalent output bytes by at least 30%. Require zero unexplained graph differences, no lost correct answers, 30/30 edits strictly below two seconds in every workload, no silent stale answers and verified isolation and rollback. Incomplete coverage cannot earn a speed win.

## Find the current evidence

Start with [PROGRESS.md](../PROGRESS.md) for the applicable build. Use [receiver checks](RECEIVERS.md) for exact identities, [language depth](DEPTH.md) for endpoint differences and parser recovery, [live edits](EDITS.md) for per-workload deadlines and [cold costs](COLD.md) for resource measurements. Keep trials from different binaries separate. A strict review failure is a result to record, not a reason to discard a row.

### Budgeted language diagnostics

[Language kit 1.0](LANGUAGE-KIT.md) separates branch tracing, small smoke controls and selected 1,000-file scans. Do not pool power settings, assume successful MCP calls prove shared execution, or count these runs toward the full paired protocol.

Use the [executable competitive matrix](SDK.md#matched-scan-at-5debc6a) to inspect existing evidence before deciding what to rerun.

[Workspace calls](WORKSPACES.md) compares normalized endpoints and checks selected package-root imports with pinned compiler metadata.

## Language coverage

Report TS, TSX, JS, JSX and Rust separately. Add a Rust module and method corpus with Cargo metadata. For Blood, run self-indexing and a compiler-checked fixture suite covering namespaces, calls, services and edits. Record unsupported reference languages as not applicable rather than awarding points. The [first pilot](PILOT.md) covers TS and Rust only and cannot satisfy these gates.

## Historical comparisons

Use the supplied Veins and Codebase Memory report as given. Their original binaries and question harness are not required for release. Keep these observations separate from live paired CodeGraph tests. Compare accuracy by task and language, not by pooled totals across different samples. For reported exact rate *r* and local sample size *n*, the stretch target is the ceiling of *n × (1 + r) / 2*. Apply the same error reduction to recall and precision, recording undefined answers separately. A shortfall is useful even when sample difficulty is unknown. A favorable result is not proof of superiority.

Generate a **private** Markdown comparison from the HTML and a completed [development load replay](SEMANTIC.md):

```sh
python3 benchmarks/historical.py /path/to/report.html benchmarks/results/load.jsonl > benchmarks/results/quality.md
```

The current mapping covers four TypeScript task families. It does not equate first locations with full name sets, declaration inclusion with full source answers, or bounded graph pages with uncapped neighborhoods. Mark every unmatched family as unmeasured. Do not mix screenshot and HTML cohorts, or compare timing across machines, client lifetimes or freshness contracts. No report contents, private revisions or local scores from this comparison belong in Git.

## Competitive target, separate from M1

A runnable port can lose its first comparison. A claim of leadership cannot. For each workload, use the best eligible reference **per metric**, including the original implementation, published alternatives and their faster earlier variants. Compete against the stronger of these targets and the existing replacement criteria:

- Halve wall time and process-tree CPU, including median and p95 latency. Reduce peak process-tree memory, total index storage and equivalent-response bytes by 30%. Do not drop evidence to save bytes.
- Halve the remaining errors for exact answers, recall and precision separately. Require no failed runs, missing cases, stale answers or silent scope differences. Round required counts up. At 100% accuracy, match it and compete on cost.
- Score each repository, language, task and caller-count band. Cover callers, callees, reach, paths, name lookup, source, outlines and text. Include Ruby in this track, even before support is complete. A missing operation or language is an open gap. Maintain separate compiler-based checks for Blood.
- Measure startup, warm sessions, process-per-query, edits through the first correct result, and cold full/fast indexes separately. Never compare a freshness lease to strict reads. Test large files, duplicate names, high fan-in, worktrees, vendor code and interface dispatch. Audit other feature gaps separately; unmeasured capabilities cannot earn wins.
- For a win, rerun pinned builds on identical hardware and trees, verify ground truth independently and use paired 95% intervals. No compensating for a regression with a pooled average. If evidence is insufficient, report the cell as unverified.

### Generate local planning targets

```sh
python3 benchmarks/targets.py /path/to/report.html
mkdir -p benchmarks/results
python3 benchmarks/targets.py /path/to/report.html --json > benchmarks/results/targets.json
```

This reader accepts the Veins/CBM embedded JSON format. It never executes the page. Keep reports, identifying revisions and generated data local. The JSON includes observed baselines and thresholds, not Bloodgraph scores. `wall` is the median of question medians. `p95` is the median of per-question p95s, **not** a pooled tail percentile. CPU and elapsed times are milliseconds, memory MiB, disk and response sizes bytes. Missing timings on failed questions count as infinite; unavailable metrics are not wins. Precision excludes undefined answers and includes its denominator. Exact requires a known answer key, no failure and zero missed or extra items as reported. Aggregate records do not supply item identities or guarantee repeat-level correctness.

See [M1 lookup reproduction](LOOKUPS.md) for the frozen questions, runner, scoring and edit controls.

The [M2 semantic split](SEMANTIC.md) uses separate development and withheld questions. Do not mix its graph-set and source scores with M1 lookup accuracy.

### Second-sample development diagnostic

For a pair of completed development replays, with the original local commitments intact:

```sh
python3 benchmarks/competition.py /path/to/report.html FORWARD.jsonl REVERSE.jsonl > benchmarks/results/competition.csv
```

This private report separates project, task, language, vendor status, load and order. The exact target uses the stronger reference, with a single rounding step. Graph metrics give equal weight to each question and track undefined precision. Source uses the registered location check. Only application TS rows have historical planning lines. A blank is unmeasured, not zero. Check reference and candidate errors, instability, lost answers, coverage and abstentions before interpreting any ratio. The code does not award passes, compare clocks to historical reports or evaluate protected data.

## Cold costs with matched vendor discovery

Prepare the [pinned snapshots and peers](LOOKUPS.md), install the same psutil dependency and build a clean committed candidate. For each of `codegraph`, `excalidraw` and `typescript`:

```sh
set -C
out=benchmarks/results/cold-$(git rev-parse --short HEAD)-codegraph.jsonl
python3 benchmarks/cold_scope.py --node "$NODE24" --project codegraph >"$out"
python3 benchmarks/cold_scope.py --score "$out"
```

Ten fresh roots per engine, rotating and reversing order. Each gets the same `!vendor/` rule. Timing starts after copying, includes process startup and ends at exit. CPU is child user plus system time. RSS sums the process tree at 100 ms intervals and can miss brief peaks or double count shared pages. Storage includes the whole index directory. Filesystem caches are not flushed. The header records the host, candidate, launcher and worker hashes, not a complete dependency attestation.

The scorer rejects partial runs, path differences, missing question declarations, native incomplete files, missing costs or unstable call counts. It reports paired 95% intervals for ratios of medians. Equal file scope and 40 declarations do not establish equal graph quality. Explain edge differences and check answer fidelity separately before claiming a performance win.
