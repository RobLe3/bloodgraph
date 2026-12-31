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
