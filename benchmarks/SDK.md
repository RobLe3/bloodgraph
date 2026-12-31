# Node reader diagnostics

Local issue drafts for [#34](https://github.com/RobLe3/bloodgraph/issues/34) and [#35](https://github.com/RobLe3/bloodgraph/issues/35). No remote status change. macOS ARM64, Node 24.20.0, format 57. See the [original kit](LANGUAGE-KIT.md) for historical results.

## P0: simultaneous opens

On the 2180164 adapter, one-file readers failed at the first user-version read with SQLite extended error 261. This is consistent with concurrent WAL recovery, not an invalid format. Reproduce in a disposable workspace after building:

```bash
"$NODE24" benchmarks/sdk-open.cjs > .build/open-check.jsonl
"$NODE24" tests/sdk_lifecycle.cjs
```

All clients reach the open phase before anyone searches or closes. Twelve rounds per load exercise a committed, quiescent index. Every valid open must succeed and every query must return the expected name and path. Skipped queries fail the test. The diagnostic exits 2 on any failure.

| Clients | Original successful opens | After fix, three repeats |
|---:|---:|---:|
| 1 | 12/12 | 36/36 |
| 8 | 74/96 | 288/288 |
| 32 | 382/384 | 1,152/1,152 |

Use SQLite's 100 ms connection-local busy handler before touching the schema. No application retry loop, immutable mode, change to lock ownership or new writer. Every available query was correct. The independent lifecycle test checks the committed view during a writer transaction, rejects a committed wrong format, recovers after repair, sees an updated ranking after sync and rejects a replaced database. A persistent busy database must still fail explicitly. Keep this blocker under observation pending sustained, cross-platform tests.

## P1: SDK search latency

On the clean TS/Rust scan the original adapter spent 6.27 ms per median search versus 0.188 ms for the faster peer at one client. Each call started the Blood CLI. Measure startup separately from ordering and hydration. Require exact ordered nodes, scores and error behavior before accepting speed, and at most half the stronger peer's elapsed time at each load. See [the diagnostic record](LANGUAGE-KIT.md).

## Investigation: mixed-language refresh

The 2180164 trace changed branches on 18/18 non-JS-family substitutions. Neither an exactness failure nor a repeatable slowdown was established. Keep the existing guard. Before changing it, reproduce a cost increase in reversed order, demonstrate the affected work on real inputs and compare full rebuilds including duplicate edges. See [the ring control](LANGUAGE-KIT.md#what-one-unrelated-file-changes).

### Phase probes and implementation

Run `"$NODE24" benchmarks/sdk-profile.cjs > .build/sdk-profile.jsonl`. This creates 1,000 temporary declarations. Twenty warmed measurements per probe reverse the probe order every round. The boundaries overlap; do not subtract them to infer pure ranking or IPC costs. On d77ccf0, median microseconds were 1,763 for a CLI version process, 3,050 for a direct worker query, 4,834 for CLI ranking including worker and transport, 8.8 for a prepared ID, 6.5 for a format snapshot, 54 for checked node hydration, 3.0/3.7 for JSON decoding/encoding and 5,302 for SDK search.

The first single-result shortcut scanned the symbol table (272 µs). The indexed row-ID union instead used the name, qualified name and FTS indexes. Streaming the union permits early exit on a second distinct symbol. The [chosen design](../docs/adr/076.md) measured **74 µs** for a unique query and **118 µs** for a repeated broad prefix (previously 5,609 µs). The latter reuses a ranked order. This excludes the first ambiguous lookup and is not a comparison with CodeGraph.

`"$NODE24" tests/sdk_ranking.cjs` failed the original implementation's no-spawn check (20 launches). It now checks actual CLI identities and scores, truncation, duplicate names, punctuation, Unicode, case, prefix matches, caller mutation and cache invalidation after edits. The lifecycle test also replaces the database with a populated rank cache. The latest one-file run passed all 492 opens and searches.
