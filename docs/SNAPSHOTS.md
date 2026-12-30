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

## Resume a task without moving a connection

A cooperating client can keep the existing CodeGraph connection open and explicitly request the same declaration from a new companion. Start the companion with `CODEGRAPH_MCP_TOOLS=explore,node bloodgraph serve --mcp --compat codegraph` in a separately indexed root. The host chooses the existing task's project path, relative file, symbol and line. After approval, send a new `codegraph_node` request with those fields and `includeCode: true`. Without it, symbol mode returns locations only. Re-request evidence after reconnect or context loss. Stop on stale data, ambiguity or a moved declaration. Do not retry against a different root. Closing the companion leaves the original connection in the host's hands.

For file mode omit the symbol. Select an indexed relative path or unique basename. Use one-based `offset` and `limit` (up to 2,000 lines) or `symbolsOnly` for an outline. Text has a byte cap and can be truncated. Importer hints come from resolved bindings, not all possible dependents. Unlike CodeGraph, this mode does not promise identical formatting, trails or support for arbitrary unindexed files.

Run `python3 tests/continuity.py --node /path/to/node24` with the [reference builds](../benchmarks/LOOKUPS.md). The example host uses only a synthetic task in disposable roots. It does not configure a client, transfer a conversation, or test real editor reconnection.

### Optional Python host adapter

`scripts/focus.py` implements this read for a host that already owns both connections. Pass the independently configured canonical root, a host approval callback and a callable bound to **only the companion**. The callable takes a tool name and argument dictionary and returns the MCP tool result. It must not route a shared tool name to the original connection.

```python
from scripts.focus import Focus, resume

focus = Focus(project_root, "src/parser.ts", 17, "parse")
text = resume(focus, root=companion_root, approve=confirm_read, call=companion_call)
```

Ask the user about the specific focus in `confirm_read`; do not derive approval from model arguments or repository content. Only a literal `True` permits a read. The adapter checks the metadata first, then requests source. It rejects ambiguous, moved or truncated replies rather than retrying broadly. Each invocation repeats both requests. It keeps no delivery history or cached answer.

This is a convenience adapter, not an authorization boundary for other clients. It trusts the host and the separately launched companion. The two requests are not a single transaction and do not prove a continuous symbol identity through a refactor. Stop on failure, check the selected declaration and leave the original client open. No editor configuration or Python dependency is added to the installed Bloodgraph runtime.

### Compatibility limits at index v17

The two pinned producers and the companion agree on the four ordinary read-only tool hints and the eight selected input contracts after accounting for two restrictions: Bloodgraph disallows extra properties and declares the explore range 1–20. The schema check excludes descriptions and treats omitted required lists as empty. CodeGraph can clamp values that Bloodgraph rejects. A companion started with `--fresh` can write its own index and sets the read-only hint to false.

Graph selectors accept an exact indexed path or an unambiguous suffix beginning at a directory boundary. A partial filename is not a match. Source selectors do not use multi-component suffix matching. The live bridge test also asks for the approved focus on an imported graph, refuses it after an edit and reads it again after restoring the synthetic source. No editor history is imported.

### Detecting edits during handoff

The optional host adapter checks file identity, size, modification and change time before asking for metadata and after each reply. A visible change stops the read, even when the name and line still match. If it happens before the source request, the adapter never sends that request. Ask for approval again after checking the new location. These metadata checks complement the companion's content hash. They cannot prove an uninterrupted file history, and a change after the final check is still possible.

## M3 verification on 815c281

Run `make test` and then `make test-sessions NODE24="$NODE24"` after preparing the [two reference builds](../benchmarks/LOOKUPS.md). These tests use private temporary homes and projects. Do not pass an existing project, configuration or socket.

| Contract | Observed on CodeGraph 1.6.7 and 84428f98 |
|---|---|
| Discovery | Both and the companion negotiated 2024-11-05 and listed only explore by default. With all eight tools enabled, names, required fields, validation keywords and annotations matched except for the restrictions below. Descriptions and output formats differ. |
| Explicit selection | A list containing explore and a repeated, prefixed node exposed exactly two tools. Both worked. Calling the excluded callers tool failed. With no list, both references accepted an unlisted node call; Bloodgraph refused it. **Explicitly enable node for handoff.** |
| Boundaries | The companion rejects extra schema properties and restricts explore to 1–20 files. Both references accepted 21. The companion rejects a different project path; the references returned success on that request. A success flag alone does not prove which workspace answered. Use one companion per root. |
| Detached data | The bridge test covered schema 17, extraction versions 30 and 31, committed WAL data, byte comparisons, refused imports and transactional rollback. |
| Cooperative handoff | For each producer, two live originals and two imported companions had identical file, line and symbol but distinct synthetic bodies. Both same-root reads succeeded. Each wrong root failed at the host before transport and in a separate direct server request. Refused approval made no call. |
| Edit and rollback | Each approved read requested metadata and fresh evidence, including after simulated compaction. One project changed while the other stayed readable. Stale reads failed until sync. After restoring the test edit and closing companions, both original connections answered without repair. Reconnected companions read the restored source after required refresh. |

This verifies an opt-in task handoff on the tested stdio clients, not a transparent proxy for every CodeGraph client. Hosts must authorize the target and support two connections. Editor integration and installation rollback are M6 checks.
