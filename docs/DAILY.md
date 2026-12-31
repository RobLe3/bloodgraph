# Trying Bloodgraph without switching clients

**Experimental CLI only.** The authorized trial covers the pinned public CodeGraph sample, not a private checkout or a live session. Keep CodeGraph primary. Do not rely on an empty caller list as proof that deletion is safe. [Call coverage](../benchmarks/COLD.md) differs and [freshness under load](../benchmarks/EDITS.md#controlled-load-with-shared-declarations) failed.

## Run a public lookup

From a built Bloodgraph checkout on macOS ARM64 with the [M1 snapshot](../benchmarks/LOOKUPS.md#prepare-the-pinned-reference-and-inputs) already prepared:

```sh
python3 -B benchmarks/try_codegraph.py query isSourceFile
python3 -B benchmarks/try_codegraph.py node isSourceFile
python3 -B benchmarks/try_codegraph.py callers isSourceFile
python3 -B benchmarks/try_codegraph.py callees isSourceFile
python3 -B benchmarks/try_codegraph.py impact isSourceFile
```

To verify all five examples, run `python3 -B tests/public_trial.py`. It checks the source lines, the direct neighbors and the presence of the watcher in impact, not the complete impact set.

Replace the last argument with one simple identifier. Each command verifies the manifest and copies only the 362 listed CodeGraph sample files, including the vendor subset. The trial uses a new home and index, checks the file and diagnostic counts, prints the answer and removes its temporary directory on normal exit. It neither launches CodeGraph nor runs the sample. It cannot see live edits. Missing or altered inputs are a stop condition, not an invitation to substitute a working checkout.

On formats 56, 57 and 58, [the source](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/src/extraction/grammars.ts#L251) matched the definition and body at line 251. Query column 7 starts at `function`; node column 0 includes `export`. The three local callees were `isPlayRoutesFile`, `isShopifyLiquidJson` and `isErlangAppFile`. Five callers corresponded to four sites in `src/extraction/index.ts` and one in `src/sync/watcher.ts`. Those five are direct calls. [Default callbacks](https://github.com/RobLe3/bloodgraph/issues/38) can add conditional dependencies: callers can override the default. Impact included the watcher; its full transitive list was not independently scored. These are development smoke checks, not a new holdout.

## Before any real pilot

[Issue #28](https://github.com/RobLe3/bloodgraph/issues/28) requires separate approval for named roots, actions, duration and retention. First resolve [deadlines](https://github.com/RobLe3/bloodgraph/issues/27) and [call coverage](https://github.com/RobLe3/bloodgraph/issues/29). The following is a proposed protocol, **not an authorization or completed trial**.

- Freeze binary hashes and identical source manifests. Use disposable twins with private homes. Compare against both pinned references in rotating order. Do not change original clients. Record timings, hashes and synthetic case IDs locally, not source text or session history.
- Run five daily sessions of at least one hour. In each, check ten independently reviewed lookups and ten caller/impact tasks per engine. Require 50/50 in each group for Bloodgraph, no lost previously correct results, and report each baseline separately. Apply the [full release requirements](../GOAL.md) independently.
- Per session require 30/30 edits (ten each of add, rename and removal) strictly below two seconds in each one- and eight-reader condition, no stale answer or dropped client. Check all three actions against clean rebuilds per condition. Report each session separately.
- Per session require an approved [focus handoff](SNAPSHOTS.md), a refused revoked handoff and a refused wrong-root request. Confirm a unique synthetic marker in its correct root and absence in the other, both directions. No socket takeover or chat transfer.
- In disposable twins rehearse interrupted writes, failed upgrade and [rollback](SUPPORT.md#local-relocation-rehearsal) once per session. Require 5/5 recoveries per case with matching prior pair and index, unchanged control files and continued baseline queries. Stop on any failure. Disconnect only trial clients, restore only trial copies and retain failure evidence within scope. Never touch original locks, registrations, installations or indexes.
