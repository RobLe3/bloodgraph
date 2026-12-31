# Workspace call evidence for #29

## Source-only control

Diagnostic, not release scoring. [Issue #29](https://github.com/RobLe3/bloodgraph/issues/29) compares public application and vendor files separately. The [inventory](call_inventory.py) verifies the M1 source manifest, CLI, SDK and kernels using the local trusted kit harness. It runs each tool once, not as a performance comparison. The indexer binaries are the frozen format-57 pair and the SDK checkout is 5debc6a. Both CodeGraph pins had identical counts per row.

| Caller → target | Raw BG / CG | Distinct line sites BG / CG | Common pairs | BG only pairs | CG only pairs |
|---|---:|---:|---:|---:|---:|
| CodeGraph TS → application | 24,591 / 25,295 | 24,246 / 24,944 | 18,494 | 426 | 849 |
| CodeGraph TS → vendor | 0 / 29 | 0 / 29 | 0 | 0 | 4 |
| Commander JS → vendor | 318 / 357 | 315 / 353 | 249 | 5 | 28 |
| Excalidraw TS | 5,386 / 8,884 | 5,339 / 8,778 | 3,930 | 87 | 2,342 |
| Excalidraw TSX | 3,071 / 5,356 | 3,059 / 5,342 | 1,846 | 295 | 2,115 |

Endpoint identities retain path, name, start line, column and kind, with ID disambiguation on collisions. The common site granularity adds the call line, not a call column. Raw records preserve duplicate multiplicity and native callback tags. Differences are not by themselves defects. For example, 25 of the 29 CodeGraph application→vendor rows point to Command.command. The frozen manifest has Commander library JS but not the package entry metadata. Do not bind these using a name-only heuristic.

## Scoped package positive control

Excalidraw's source-only snapshot omits manifests. The [compiler probe](workspace_calls.cjs) reads **metadata only** from the matching Git revision, verifies workspace membership and the TS bundler condition, and projects nine explicit package root source exports into a virtual TypeScript 5.9.3 program. No project code or installation scripts run. This is a separate development control, not a change to the original inputs or a faithful pnpm installation.

Of 4,024 direct named-import expressions considered, the compiler supplied zero supported positives without mappings and **1,540 distinct line-to-implementation positives** with mappings. Each requires a selected signature on the named imported function and one implementation body. The signature may be an overload. This does not certify receiver dispatch, runtime paths or precision. Other calls can share a line.

| Caller | Positive controls | Bloodgraph | Release | Development |
|---|---:|---:|---:|---:|
| TS | 1,386 | 0 | 1,369 | 1,369 |
| TSX | 154 | 0 | 154 | 154 |

Each peer matched 722 pointFrom sites. 108 matched lines per peer also have other targets. Do not equate any hit with an exact answer. Scope package resolution to declared dependencies and explicit exports. Reject conflicts, track metadata changes during sync, and keep type-only edges out of runtime calls. Never treat a missing package manifest as proof a same-named local folder owns the call.

## Reproduction

Set KIT to the private archive root, BG_ROOT to the prepared 5debc6a checkout, NODE24 to an absolute executable and OUT to a **new private directory**. Use only a reviewed harness. Keep application and vendor rows distinct. The development compiler and public source snapshots must match the [M1 preparation](LOOKUPS.md).

```bash
for p in codegraph excalidraw; do
  python3 -B benchmarks/call_inventory.py --project "$p" --out "$OUT/inventory-$p" \
    --kit "$KIT/harness-1.0-local3" --node "$NODE24" --bg "$BG_ROOT" \
    --release "$KIT/builds/release" --development "$KIT/builds/development"
done
"$NODE24" benchmarks/workspace_calls.cjs .build/oracle/node_modules/typescript/lib/typescript.js \
  .build/m1-src .build/inputs/excalidraw > "$OUT/workspace.jsonl"
python3 -B benchmarks/workspace_score.py "$OUT/inventory-excalidraw" "$OUT/workspace.jsonl"
```

Local-only evidence in `.build/sdk-m5/`: two inventory directories with hashes, raw endpoints, build provenance, review ledgers and summaries, plus compiler outputs. The original 31-group language-depth ledger is separate. All unadjudicated differences remain open.

## Format 58 replay

Local #29 blocker update, macOS ARM64. Format 57 did not consume the package metadata. The alias and retargeting controls failed before the change. [ADR 077](../docs/adr/077.md) describes the supported subset. The candidate must preserve every source-only call, recover the compiler positives with the additional metadata, and reproduce the rebuilt graph on remap and removal. Negative controls cover conflicting dependencies, declaration targets, type-only imports, duplicate owners, earlier defaults, path escapes and missing or malformed metadata.

Using the private evidence directory above, after building the format-58 pair:

```bash
python3 -B benchmarks/workspace_replay.py --baseline "$OUT/inventory-excalidraw" \
  --oracle "$OUT/workspace.jsonl" --bin-dir dist --out "$OUT/workspace-final" \
  > "$OUT/ws-final.log"
```

The [replay](workspace_replay.py) adds 21 Git blobs to a disposable copy of 550 files, without installing packages. The first sync reported **zero changed source files**, 22 mappings, 12,978 calls (4,521 added, zero lost) and **1,540/1,540 positives**. There were 1,474 distinct source lines; 109 had multiple targets. For example, line 1075 of bucketFill.ts contains a nested call. Multiple targets need review, not automatic rejection. The eight tracked table multisets matched after reindexing. Removing the workspace marker and syncing restored the original graph and its 8,457 calls.

The unchanged source-only inputs still yield **0/1,540**. No peer was scored on the enriched copy. The additional edges are not independently certified exact answers, and this result cannot be counted as a comparative win. Before closing #29, check extra targets against compiler evidence, compare both pins with the same metadata, and review vendor and non-workspace gaps separately. Measure mapped edit cost before narrowing invalidation.

The separate [graph comparison](graph_equivalence.py) matched format 57 on the source-only CodeGraph, Microsoft TypeScript, Excalidraw and language matrix trees (362, 321, 550 and 211 files). The new mapping table was empty. All 16 matrix diagnostics remain. This is a preservation check, not a new evaluation of language depth.

## Matched metadata and target audit

On ea296c2, macOS ARM64, both pins and Bloodgraph each found **1,540/1,540** positive sites (TS 1,386, TSX 154) on identical inputs. All three had multiple targets on 109 lines. This is a tie on a development control, not a precision or speed win.

The first run stopped at 551 versus 550 files. Both references index the extra `pnpm-workspace.yaml` supplied to all three engines. No call involved that file. The matched runner now records metadata-only files separately, still requires every manifest source, rejects other extras and stops if a metadata file participates in a call. Bloodgraph's entire call inventory was byte-identical to the earlier remapped result. Each pin yielded the same counts:

| Caller | BG rows | Peer rows | Common pairs | BG only pairs | Peer only pairs |
|---|---:|---:|---:|---:|---:|
| TS | 8,353 | 8,906 | 5,661 | 177 | 625 |
| TSX | 4,625 | 5,486 | 2,733 | 560 | 1,314 |

The [signature audit](workspace_precision.cjs) checked destination multisets per source line, preserving repeated calls and implementation columns. On 109 shared lines the compiler confirmed **246/246 observed targets**: 125 direct signatures, 69 overloads and 52 const arrows. Without the library, three other expressions remained unknown. Adding only the pinned ES5 declarations identified two Array.push calls and one Array.map. These are not missing project functions.

For all 4,521 added rows, reserve matches for existing rows first. The same limited oracle supports **4,067** additions; **454 remain unconfirmed**, not necessarily incorrect. Of 4,287 affected lines, 3,766 were fully accounted for. Non-identifier expressions and unsupported declarations need separate controls. No caller ownership, runtime dispatch, relative precision or complete recall claim. Do not use this sample for release evaluation.

Use the same environment as above, but set BG_ROOT to a clean built ea296c2 checkout. Retain the original source-only controls and the format-58 replay.

```bash
python3 -B benchmarks/call_inventory.py --project excalidraw --workspace-repo .build/inputs/excalidraw \
  --out "$OUT/enriched" --kit "$KIT/harness-1.0-local3" --node "$NODE24" --bg "$BG_ROOT" \
  --release "$KIT/builds/release" --development "$KIT/builds/development"
python3 -B benchmarks/workspace_score.py "$OUT/enriched" "$OUT/workspace.jsonl"
"$NODE24" benchmarks/workspace_precision.cjs .build/oracle/node_modules/typescript/lib/typescript.js \
  .build/m1-src "$OUT/workspace.jsonl" "$OUT/workspace-final" --with-es5
```

Append `--delta` to audit additions. Omit `--with-es5` for the no-library control. The local matched inventories and compiler traces are in `.build/m5-next/`, separate from the frozen source-only baseline.
