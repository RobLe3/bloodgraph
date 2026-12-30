# Architecture and ownership

The core is a local modular monolith with a separate native process. The following are logical boundaries, not a claim that each package is finished.

| Context | Owns | Output |
|---|---|---|
|01 Workspace|Canonical root, worktree and policy|Manifest|
|02 Discovery|Paths, ignores and hashes|Change set|
|03 Extraction|Parsing and diagnostics|Declaration and reference batches|
|04 Language semantics|JS behavior, coordinate conversion|Semantic facts|
|05 Resolution|Scopes, imports, receivers|Justified targets or unresolved records|
|06 Frameworks|Route, event and callback rules|Derived edges|
|07 Graph|Identity, adjacency and traversal|Read snapshot|
|08 Storage|Transactions and schema|Committed generation|
|09 Incremental|Invalidation and freshness|Index delta|
|10 Retrieval|Candidate union and ranking|Ranked results|
|11 Context|Verified source and limits|Evidence|
|12 Sessions|Per-client, per-root coverage|Bounded session view|
|13 Compatibility|Protocol and snapshot translation|Validated external records|
|14 Interfaces|CLI, MCP and SDK|Public responses|
|15 Evaluation|Fixtures and paired measurements|Regression evidence|

A workspace owns source units, not sessions. A source unit binds facts to one revision. A resolution batch records the evidence for its edges. A generation publishes all affected facts together. Readers pin a snapshot; context assembly must not mix source from another revision. An ambiguous reference is not an edge. A session owns only its own delivery history.

## Compatibility contract

Use separate roots, sockets and writer locks. Support CodeGraph protocol 2024-11-05 in compatibility mode. Release 1.6.7 (1dd70eb2) and development 84428f98 both use schema 17 but extraction 30/31, ABI 2/3 and distinct SHA-1/SHA-256 derived source fingerprints. Never select a decoder by package version alone.

A migration run must validate a consistent exported snapshot, producer, completeness, pending synthesis and workspace before importing into separate storage. Never open a live original for mutation. Existing sessions finish on CodeGraph. A future cooperating adapter can transfer bounded delivery ranges and counters only for the same authorized client and workspace; never transfer conversations. Re-serve after edits, missing proof, reconnects or compaction. No source suppression by default.

See the [decision register](adr/README.md) for individual proposals and verification steps.

## Implemented boundary

`src/main.blood` owns query dispatch and scoring. `src/server.blood` owns each client connection. `src/path.blood` builds a directed Blood graph over a single snapshot, then finds a shortest call path. The current transport starts a sibling worker for each operation. Paths are limited to 100,000 nodes and 500,000 distinct edges; ambiguous endpoints require IDs.

`native/src/main.rs` discovers sources and runs an immediate transaction. It rehashes the manifest on sync, replaces changed units and recomputes derived edges. A failed parse removes that unit's previous facts and records a diagnostic. Storage errors abort the transaction. This is not yet a watcher or dependency-directed invalidation.

`native/src/extract.rs` decodes the five kernel buffers or walks Blood syntax. `native/src/resolve.rs` links simple relative named imports, explicit same-file TS parameter receivers, simple Rust crate paths and calls within a Blood namespace. These are syntactic heuristics. Neither type checking, macro expansion, service dispatch nor general re-export chains are implemented.

## Session boundaries

CodeGraph's [explore state](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/src/mcp/explore-session-state.ts) belongs to one socket and is not persisted. A second process cannot recover it from the index. The current coexistence test keeps the original connection alive, exercises the companion, closes it and queries the original again. It does not certify handoff or data migration.
