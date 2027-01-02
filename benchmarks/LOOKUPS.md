# Reproduce the M1 lookup comparison

For a standalone run, use the [external kit](portable/README.md). It uses
the same input manifest, measurement code and scorer, but runs both pinned
source builds under Node 24 instead of selecting an installed release.
Keep the two runtime configurations separate when reporting timings.

This is a definition-location test, not the held-out semantic suite. Run it in a fresh clone after `make test`. Use Python 3.12 with `psutil==7.2.2`. Keep CodeGraph 1.6.7 on PATH (tested with the npm shim under Node 20.20.2). Set `NODE24` to the absolute path of Node 24.20.0. Build only in a disposable directory; do not install over a running CodeGraph.

## Prepare the pinned reference and inputs

Use a CodeGraph checkout containing `84428f9836c126e8fff812c0e4bb592d0bc3f13f`. The following commands only read that checkout. If your clone is elsewhere, change `CG`. The `.build` destinations below should not already exist.

```sh
CG=../codegraph
mkdir -p .build/oracle .build/inputs benchmarks/results
git -C "$CG" archive 84428f9836c126e8fff812c0e4bb592d0bc3f13f | tar -xf - -C .build/oracle
( cd .build/oracle && export PATH="$(dirname "$NODE24"):$PATH" &&
  npm ci --no-fund --no-audit && npm run build && npm run build:kernel )
snapshot() {
  git init -q "$1" &&
  git -C "$1" fetch --depth 1 --filter=blob:none "$2" "$3" &&
  git -C "$1" sparse-checkout init --cone &&
  git -C "$1" sparse-checkout set "$4" &&
  git -C "$1" checkout --detach FETCH_HEAD
}
snapshot .build/inputs/typescript https://github.com/microsoft/TypeScript.git 050880ce59e30b356b686bd3144efe24f875ebc8 src
snapshot .build/inputs/excalidraw https://github.com/excalidraw/excalidraw.git 65d0ecd9010eb5aaba3e504ca7c5bf851e36489e packages
python3 benchmarks/prepare.py --codegraph "$CG" --dest .build/m1-src --node "$NODE24"
```

`prepare.py` filters the Git archives, not working files. The CodeGraph snapshot includes six JS files from Commander 14.0.3 under `vendor/`. The compiler (TypeScript 5.9.3) parses files without executing them. It selects uniquely named function and method declarations with bodies, excludes generated `-bindings.ts` from question selection and orders eligible names by a seeded digest. Other constructs can share a name. The expected answer is the declaration's relative path and first line, not just its name.

The frozen manifest covers 362 CodeGraph, 321 TypeScript and 550 Excalidraw files. Its SHA-256 must be `e719c6eeb6c66c7099b85ec39aecdff520f2576672c67ee46c510bea4bb52880`. The runner checks it and every source digest. Don't regenerate the answer key to reward changed rankings.

## Measure

```sh
python3 tests/profile.py --node "$NODE24"
python3 benchmarks/m1.py --node "$NODE24" > benchmarks/results/lookup.jsonl
python3 benchmarks/edits.py --node "$NODE24" > benchmarks/results/edits.jsonl
python3 benchmarks/score.py benchmarks/results/lookup.jsonl --edits benchmarks/results/edits.jsonl > benchmarks/results/summary.json
```

The default is ten fresh indexes per engine and project, rotating starting order and reversing adjacent trials. Only the first trial runs warm lookups: 30 repetitions of each question at one and eight clients (21,600 scored replies). Use `--trials 1` for a preliminary run. A partial run is not a result. Keep raw logs local.

- Index time excludes copying files and inspecting the closed DB. CPU uses child usage. Peak RSS sums process-tree samples every 100 ms; it can miss short peaks or count shared pages more than once. Directory bytes include side files. Call row counts are not verified edges.
- Clients use separate stdio connections to one disposable root. References use direct mode at one client and their shared daemon at eight. The temporary daemon exits on idle. Session CPU is unavailable for the detached daemon. File watching is off. Measure request through decoded reply, not server startup or the scorer. One unscored request warms each connection. Repeated lookups may use internal caches.
- Count a question as first or top ten only if it passes on every repetition. Per group, report the median of question medians and of nearest-rank p95/p99s. Precision@1 divides correct first results by returned first results; recall@1 uses all attempts, including errors. Paired 95% intervals resample paired questions or paired index trials 2,000 times. One trial cannot establish an interval.
- The edit test times an explicit sync and the first subsequent response on an open connection. Ten add, rename and delete cycles require exact locations, explicit absence on deletion and a live control. This tiny workspace does not establish automatic freshness or large-project edit performance.
