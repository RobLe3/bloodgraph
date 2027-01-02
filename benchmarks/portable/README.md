# Bloodgraph external benchmark

Start with **quick** to check a candidate without installing CodeGraph. For a
head-to-head comparison, run **depth**, then **prepare** and **paired**.
**sdk** checks reader reliability. **fresh** tests automatic updates. These
are development benchmarks, not the private release evaluation.

The ZIP contains the repository's runners, scorers, dispatch fixtures and
the original reviewer-supplied Bloodgraph Quickcheck ZIP, unchanged. It does
not contain product binaries, third-party checkouts, local run logs or
retired holdouts. No runner installs software or needs a live user index.

## Verify the download and choose a candidate

Use a disposable macOS or Linux environment with Git and Python 3.12. Download
`Bloodgraph-Benchmark.zip` and `Bloodgraph-Benchmark.zip.sha256` from the
**same trusted commit**. Check the outer file before executing it. The
internal manifest detects damage, not authorship. Start in the download
directory. Use a short local path, not a synced folder.

```sh
# On Linux use: sha256sum -c Bloodgraph-Benchmark.zip.sha256
shasum -a 256 -c Bloodgraph-Benchmark.zip.sha256
KIT="$PWD/Bloodgraph-Benchmark.zip"
python3 -I -B "$KIT" verify
OUT="$(mktemp -d "$PWD/bg-results.XXXXXXXX")"
echo "Keep these results: $OUT"
```

Stop on any error. To inspect the code, unzip into an empty directory and
substitute that directory for the ZIP in the commands. Keep outputs outside
it. Each run requires a **new** output directory.

Use a clean Bloodgraph checkout with a matching `dist/bloodgraph` and
`dist/bloodgraph-worker`. For example, to reproduce the format 148 checkpoint
with the toolchain in its README (Blood 0.0.28, Rust/Cargo, Clang, Make,
Node and npm):

```sh
BG="$OUT/bloodgraph"
git clone --depth 1 --branch checkpoints/format-148 https://github.com/RobLe3/bloodgraph.git "$BG"
(cd "$BG" && make preview)
git -C "$BG" rev-parse HEAD | tee "$OUT/candidate.txt"
FORMAT=148
```

To test another build, set `BG` to its absolute checkout path and `FORMAT`
to its index version. Never mix the worker, CLI and SDK from different builds.

## C++ constructor bodies

With clang++ on PATH, run the two fixed, header-free C++17 fixtures:

```sh
python3 -I -B "$KIT" constructors --bin-dir "$BG/dist" --out "$OUT/constructors"
```

The runner compares qualified callers, selected bodies, line numbers
and duplicate counts with Clang. Expect 11 sites on the positive fixture
and no non-constant call edges on the shadowing control. Clang deliberately
warns that empty parentheses declare a function. These are development
checks, not a general overload score. This mode needs neither Node nor
CodeGraph. Retain the JSONL, compiler log and run metadata.

## Explore the source preview

Open `preview.html` offline and expand each metric for the measured
Linux x64 medians. These compare two Bloodgraph revisions, 147 r2
and 148 r2. They are not new head-to-head results against CodeGraph.

## Explore the historical results

After verifying the ZIP, extract it and open `launch.html` in a browser.
Select index time, memory or median MCP latency and switch the comparison
between CodeGraph and Codebase Memory. The chart works offline. It reads
the nine published launch measurements, not your output directory. It
does not run benchmarks. Reduced-motion mode skips the bar transitions.

## Check correctness first

```sh
python3 -I -B "$KIT" quick --bin-dir "$BG/dist" --format "$FORMAT" --out "$OUT/quick"
cat "$OUT/quick/summary.json"
```

Quickcheck runs one job, the format-114 guard, 40 projects with and without
a decoy name collision, Python scope and assignment cases, and 22 sync versus
clean-build checks. Report each layout separately. The same 40 projects
run twice, not 80 independent projects. Format 147 produced **39/40 complete
projects, 118/120 exact calls and 40/40 full symbol sets** in each layout.
The two missing calls matter. Add `--strict` to fail on incomplete coverage.
Add `--previous /absolute/path/to/older/quick/result.json` to reject lost
answers or definitions by identity. Keep both raw reports.

For the SDK and reference checks use Node 24 (tested: 24.20.0) on PATH:

```sh
NODE24="$(command -v node)"
"$NODE24" --version
python3 -I -B "$KIT" sdk --bin-dir "$BG/dist" --node "$NODE24" --out "$OUT/sdk"
```

Inspect `open.jsonl` and `live.jsonl` for all 492 opens and 984 live reads
at 1, 8 and 32 readers. This is not a warm-query latency test.

Optional macOS SDK check, format 146 revision 4 or later. In a separate
trusted checkout with Node 24 headers and the macOS SDK, build only
the local helper. The kit does not load it unless explicitly requested.

```sh
(cd "$BG" && NODE24="$NODE24" sh sdk/node/build-workspace.sh)
python3 -I -B "$KIT" sdk --bin-dir "$BG/dist" --node "$NODE24" --macos-workspace --out "$OUT/sdk-native"
```

Check the helper hash in `run.json`. Every child must confirm the
capability is active. Keep these results separate from the default SDK.

## Prepare both CodeGraph references

Build trusted public revisions in separate disposable directories. This setup
uses the network and runs third-party build scripts. Review them first. Use
Node 24, npm, Git, tar and the native build prerequisites of both pins.
The runner checks both Git revisions and tracked files, hashes the JS entry
points and uses a temporary command shim, not a global CodeGraph installation.

```sh
BUILDS="$OUT/builds"
INPUTS="$OUT/inputs"
mkdir "$BUILDS" "$INPUTS"
snapshot() {
  git init -q "$1" &&
  git -C "$1" fetch --no-tags --depth=1 "$2" "$3" &&
  git -C "$1" checkout -q --detach FETCH_HEAD
}
CG=https://github.com/colbymchenry/codegraph.git
snapshot "$BUILDS/release" "$CG" 1dd70eb2f9987e2110f8962557f467f6107a94ae
snapshot "$BUILDS/development" "$CG" 84428f9836c126e8fff812c0e4bb592d0bc3f13f
for ref in release development; do
  (cd "$BUILDS/$ref" && npm ci --no-fund --no-audit &&
    npm run build && npm run build:kernel) || break
done
python3 -I -B "$KIT" depth --node "$NODE24" --builds "$BUILDS" \
  --bin-dir "$BG/dist" --out "$OUT/depth"
```

Read `links.csv` (35 basic relationships), `dispatch.csv` (18 dispatch
sites), `matrix.csv` and `differences.csv`. A graph difference is not a
verdict. Check caller, destination, kind, site and multiplicity against
the source or compiler before attributing a defect.

`cross-sites.csv` includes the actual lines and counts of mixed-family
edges, including any shared by all engines. An engine with no such edges
has no rows in this file. Check coverage in the matrix first.
`mixed-sites.jsonl` tests four real imports and four unbound calls with
the development build’s TypeScript 5.9.3 compiler. Compare all engines on
the initial state only. The three edits compare Bloodgraph sync with
a rebuild and the compiler; the command fails on a Bloodgraph mismatch.

## Freeze the paired workload

```sh
snapshot "$INPUTS/typescript" https://github.com/microsoft/TypeScript.git 050880ce59e30b356b686bd3144efe24f875ebc8
snapshot "$INPUTS/excalidraw" https://github.com/excalidraw/excalidraw.git 65d0ecd9010eb5aaba3e504ca7c5bf851e36489e
python3 -I -B "$KIT" prepare --node "$NODE24" --builds "$BUILDS" \
  --inputs "$INPUTS" --out "$OUT/prepared"
SOURCE="$OUT/prepared/source"
```

The runner reads Git archives and the pinned development dependencies,
including Commander 14.0.3. It does not run code from the measured snapshots.
The TypeScript compiler selects 40 definition questions per project, 100
application and 20 vendor questions in total. The 362 CodeGraph, 321
TypeScript and 550 Excalidraw files must match the frozen manifest
`e719c6eeb6c66c7099b85ec39aecdff520f2576672c67ee46c510bea4bb52880`.
Do not edit it or skip a failed subject.

## Measure serially on an idle host

Use a separate Python 3.12 environment with `psutil==7.2.2` for paired
measurements. Build dependencies before timing. Use the same power mode and
storage for all engines. Do not run competing benchmarks. The kit uses
temporary homes and projects, not a security sandbox. Run offline once
dependencies and snapshots are available. Keep `TMPDIR` short (for example
`/tmp`) so the shared CodeGraph daemon can open its local socket.

```sh
python3 -m venv "$OUT/venv"
PY="$OUT/venv/bin/python"
"$PY" -m pip install psutil==7.2.2
"$PY" -I -B "$KIT" paired --smoke --node "$NODE24" --builds "$BUILDS" \
  --source "$SOURCE" --bin-dir "$BG/dist" --out "$OUT/smoke"
```

Smoke performs nine fresh indexes and 360 scored MCP replies: one trial,
one client, one round. Use it to validate setup, **not** to claim a speed win.
For the longer comparison, replace `--smoke` with `--full` and use a new
output directory. Full rotates starting order and reverses adjacent trials,
runs ten fresh indexes per engine and project, and measures 30 warm rounds
at one and eight clients on the first trial. Eight-client CodeGraph uses a
temporary shared daemon. The separate add/rename/delete test measures 30
explicit updates per engine on a small workspace.

For standard Bloodgraph automatic freshness, run separately:

```sh
python3 -I -B "$KIT" fresh --source "$SOURCE" --bin-dir "$BG/dist" --out "$OUT/fresh"
```

Check `fresh.csv` and the nine JSONL logs: three projects, linked edits
with one and eight clients, dense edits with eight. Require 30/30 correct
edits strictly below two seconds in **each** cell, live readers and nine
matching rebuilds. This does not reproduce maximum compiler and indexer load.

## Report results

- Retain the ZIP checksum, candidate commit, hardware, software versions,
  power settings, commands, `run.json`, raw logs, summaries and failures.
  An execution marker only means the command finished. Inspect errors and
  coverage. Redact local paths before sharing. Nothing is uploaded.
- Report projects, languages, vendor status and client counts separately.
  In `summary.json`, first/top-ten require success on every repetition.
  Precision@1 uses returned results; recall@1 includes all attempts. Latencies
  are medians of question-level p50/p95/p99. Paired intervals resample
  questions or index trials, not individual client requests.
- Cold time excludes copying and auditing. Child CPU, sampled process-tree
  RSS and index-directory bytes are different measures. Sampling can miss
  peaks and double-count shared pages. Row counts do not prove completeness.
  Do not credit speed or space gains from missing data or weaker answers.
- Keep the evidence before removing disposable build and input copies.
  See the repository's `benchmarks/README.md`, `LOOKUPS.md`, `EDITS.md` and
  `QUICKCHECK.md` for scope and acceptance criteria. These runs do not
  establish whole-language parity, independent release readiness or a
  direct comparison with Veins or CBM.
