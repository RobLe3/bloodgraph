# Local production blocker register

[Release tracker #26](https://github.com/RobLe3/bloodgraph/issues/26) remains open. The read-only review on 2026-12-31 found 14 open children and one closed (#39). No remote updates are authorized. The IDs below are local drafts, not GitHub numbers. Check for duplicates and use the [production gap template](../.github/ISSUE_TEMPLATE/production-gap.md) after authorization. Keep CodeGraph primary. Do not start a live pilot on the strength of these diagnostics.

## Local issue drafts

These findings concern macOS ARM64 and the pinned language kit on Node 24.20.0. The evidence links contain the reproductions, sample sizes and failed attempts.

| Draft and parent | Expected vs observed | Diagnosis and action | Acceptance and status |
|---|---|---|---|
| P0 SDK-OPEN · #34 | Valid readers must open. At 2180164, 24/492 failed with SQLite 261. | [WAL initialization](../benchmarks/SDK.md#p0-simultaneous-opens): bound the SQLite busy handler before the first schema read. | All readers at 1/8/32, zero unavailable or stale. Local reproducer passes. Repeat under sustained contention and recovery before closing. |
| P0 SDK-ROOT · #34 | At d83616a a displaced reader still accepted the same database in a different project directory. | [Workspace identity](../benchmarks/SDK.md#p0-local-draft-reader-follows-a-relocated-index): bind directory identities as well as file identity on each read. | c05671c rejects the swap and accepts the restored original. Require independent platform and long-lived reader checks. |
| P1 SDK-RANK · #35 | One process per search at 2180164; 6.27 ms versus 0.188 ms on TS/Rust. | [Ranking](../benchmarks/SDK.md#identity-guard-scan-at-c05671c): use the indexed candidate stream, keep ambiguous ordering in Blood. Isolate bridge and scheduling cost next. | Same ordered answers and errors, at most half the fastest eligible time by load and percentile. Four median wins but none at target; two pure TS losses at eight clients. Open. |
| Investigation MIX-REFRESH · #35 | At 2180164 a non-JS file selected ordinary resolution on 18/18 substitutions. Cost regression unconfirmed. | [Refresh control](../benchmarks/SDK.md#investigation-mixed-language-refresh): test reversed order with identical components, then check real dependencies. | No guard change without repeatable cost, full graph equivalence and safe dependency handling. Not a confirmed defect. |
| P0 SDK-PREOPEN · #34 | ea296c2 accepted a relocated database before any handle existed. | [Format 59](../benchmarks/SDK.md#format-59-reader-ownership) persists local workspace identity. | Require foreign-root rejection plus successful restore and independent root lookup. Passed locally, platform coverage open. |
| P0 SDK-SCHEMA · #34 | ea296c2 opened a valid-version database missing its edges. | Validate traversal fields before exposing the session. | [SDK controls](../tests/sdk_ownership.cjs) reject sync and async opens and recover on restoration. More malformed inputs and platform checks needed. |

## Existing issues and next verification

- **P0 #27 and P1 #41:** [Dense writer](../benchmarks/EDITS.md#binding-publication-on-format-58). The [v58 repeat](../benchmarks/EDITS.md#controlled-load-on-v58) missed two deadlines under double build and index overlap. [Maximum-load v59](../benchmarks/EDITS.md#maximum-load-on-format-59) missed 12 deadlines and lacked full load on one additional edit. Compare overlap classes separately. Require all 30 loaded edits below two seconds plus the separate 270-edit matrix. Never pool misses. Investigate linked Excalidraw removals and Microsoft additions separately.
- **P0 #29:** [Workspace calls](../benchmarks/WORKSPACES.md#format-58-replay). All three engines tied on [matched named-import controls](../benchmarks/WORKSPACES.md#matched-metadata-and-target-audit). Investigate 454 unconfirmed additions, peer-only pairs and vendor endpoints. Keep source-only evidence unchanged.
- **P0 #28:** [Pilot](DAILY.md). The approved scope remains the pinned public CLI copy only. No private workspaces, client changes or migration.
- **P1 #30–#32, #38, #40:** preserve [answer identities](../benchmarks/RECEIVERS.md), distinguish conditional callbacks, adjudicate [language differences](../benchmarks/DEPTH.md) and 16 diagnostics, and validate Shopify status. Use the current ledger rather than older issue-title counts.
- **P1 #33–#37:** verify [CLI and integration behavior](PARITY.md), matched costs, a fresh independent evaluation and [six platform distributions](SUPPORT.md). Local builds do not qualify artifacts.
