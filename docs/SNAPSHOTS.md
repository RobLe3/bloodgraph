# CodeGraph snapshot import (experimental)

Use only a **trusted, closed export** supplied by the workspace owner. This is a graph bridge, not a way to recover conversations, agent memory, a socket or delivery history. Leave existing sessions on CodeGraph.

## Producer

`scripts/snapshot.py:export` takes an authorized, idle SQLite connection, its canonical project root, the verified producer commit and a new filename outside the project. It checks the connection's main file, uses the SQLite backup API to include committed WAL records, adds an export descriptor to the copy and publishes a closed file without replacing an earlier one. This is a cooperating-producer API. Stock CodeGraph does not automatically invoke it. Do not copy a live main file or label an unverified producer. The descriptor identifies a revision; it does not authenticate its author.

The export contains the full CodeGraph database plus a local path. Keep it private. Import only into an unchanged workspace without existing `.bloodgraph` storage. Pause edits during import. The importer stages the converted graph in memory and needs local hard-link support. Do not use this prototype on untrusted or very large snapshots.

## Consumer

```sh
# In the same authorized project root, with the two Bloodgraph binaries together:
bloodgraph import-codegraph /private/export.sqlite
bloodgraph status
bloodgraph query mySymbol
```

The CLI opens the detached file read-only. It checks schema 17, producer and extraction version, root, completion state, synthesis status, supported file set, file digests, node counts, edge endpoints and SQLite integrity. A mismatch fails rather than falling back to a partial import. This excludes many mixed-language projects today.

The new graph preserves symbol IDs, source ranges and graph connections, not every upstream metadata field. It does not import pending references or session state. The first `sync` rebuilds native facts transactionally. A failed rebuild keeps the imported graph; a successful one can change IDs, resolution and coverage. Keep the export for comparison. To stop using the companion, close its connection and return to the original CodeGraph client. Do not replace or clean up existing project data.

## Reproduce

Run `python3 tests/bridge.py --node /path/to/node24` with the [reference builds](../benchmarks/LOOKUPS.md). The test creates temporary projects with an active WAL writer. It checks a committed WAL-only marker, stale and cross-root refusal, graph queries, refusal to overwrite existing storage, rollback after an injected failure and a subsequent clean rebuild. It compares original database, WAL and exported file bytes over import. It does not claim that readers never change SQLite shared-memory bookkeeping or that arbitrary future producers are compatible.
