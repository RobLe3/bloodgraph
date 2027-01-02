# Node reader for Bloodgraph

Experimental, not a drop-in replacement. Use Node 24, a local build of this checkout and an existing **Bloodgraph** index (format 147). Run `dist/bloodgraph index` in a disposable project before opening it. This adapter does not open CodeGraph databases. It is not required by the Blood executable or MCP server.

**Workspace mismatch:** do not reuse a copied index in a different project. Restore it to the original root or start with a clean source copy and build a new index there. Close old readers before migration. [Ownership and compatibility](../../docs/adr/079.md) are local checks, not authentication.

The SDK reads committed data. After a [workspace metadata change](../../docs/adr/077.md), run CLI sync before querying. Close and reopen readers after replacing or migrating an index.

The reader checks required columns and tables at open and after another connection commits. Missing search or traversal tables are errors, not empty results. Stop using an incompatible index. Check the build and reopen a known-good index in its original workspace. These checks do not certify index contents or automatically sync sources. See [reader checks](../../benchmarks/SDK.md#format-60-reader-projections).

From a script at the repository root:

```js
import Bloodgraph from "./sdk/node/index.js";
// CommonJS: const { Bloodgraph } = require("./sdk/node");

const graph = await Bloodgraph.open("/absolute/path/to/project", { readOnly: true });
try {
  const match = graph.searchNodes("UserService", { limit: 1 })[0];
  if (match) {
    const { id } = match.node;
    console.log(graph.getCallers(id).map(({ node }) => node.qualifiedName));
    console.log(graph.getImpactRadius(id, 2, { maxNodes: 25 }).nodes.size);
    console.log(await graph.getCode(id));
    console.log(await graph.buildContext("UserService", { maxNodes: 8, includeCode: false }));
  }
} finally {
  graph.close();
}
```

[Types and supported methods](index.d.ts) · [CodeGraph example](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/README.md#library-usage)

The named `CodeGraph` export is an alias for explicit migrations, not an instruction to redirect an existing client. The library uses Node's built-in SQLite reader. Each traversal reads one committed snapshot. Reads can use SQLite shared memory. They do not update the index. Keep the two matching binaries in `dist/`: searches requiring a new order invoke the Blood CLI synchronously; source and context reads use it asynchronously. Cross-process reads reject intervening database changes. Close and reopen after moving or replacing the workspace, storage directory or database. A changed identity invalidates the reader even if the absolute path still matches. Do not mix builds.

- **Contention:** Each connection sets a 100 ms SQLite busy timeout. An unavailable database can still throw. Do not treat that error as a missing symbol. Close failed sessions and reopen after the writer finishes. See the [startup check](../../benchmarks/SDK.md).
- **Freshness:** structure reflects the last index or sync. Run sync after editing. Source requests use Bloodgraph's verified declaration spans and can reject stale files. CodeGraph's library can return entire lines instead.
- **Ranking:** search supports only `limit` (0–64, default 20). Scores describe position within a Bloodgraph result, not calibrated relevance. Unimplemented filters raise errors. A simple ASCII token with at most one candidate needs no process. The adapter can reuse up to 64 ordered ID lists per committed generation on the same connection. It returns fresh objects. See [ADR 076](../../docs/adr/076.md).
- **Graph:** callers and callees deduplicate neighbors, keep edge direction and omit the root. Depth is bounded to 64. Impact defaults to 10,000 nodes and 50,000 edges and flags truncation. Ordering and edge sets may differ. Callbacks carry a metadata flag. Path lookup uses stored directed edges.
- **Context:** pass a task string or `{ title, description? }`. Defaults to Markdown with code and 20 nodes. Use `format: "json"` for a JSON **string**, `includeCode: false` for structure only and `maxNodes` from 1 to 100. Tasks may not start with a dash or exceed 4,096 UTF-8 bytes. Ranking, traversal and Markdown layout can differ.
- **Gaps:** no writes, automatic watching, events or low-level CodeGraph exports. Node fields such as update timestamps and some metadata are not available. No npm package has been published.

Run `make test-sdk NODE24=/absolute/path/to/node` after [preparing the pinned peers](../../benchmarks/LOOKUPS.md). The TypeScript check includes unsupported options. The live comparison exercises an isolated five-function TypeScript project, two readers, duplicate calls, cycles, a path, bounded impact, Markdown and JSON context with and without source. It checks selected outputs, not full API or performance parity. Additional adapter-only cases cover stale source, sync, linked index refusal on POSIX and closing during an asynchronous read.

**Search pages.** A miss loads eight or more results in one ordered SQLite query. Repeated rankings in one generation share a [validated page budget](../../benchmarks/SDK.md#format-146-shared-page-budget) of 64 rows and 65,536 string code units **in total**. The oldest pages leave first. Each call checks reader identity, snapshot and locations. It still returns fresh node objects and synchronous scores. The first ambiguous search can start the Blood CLI. The [warm page measurements](../../benchmarks/SDK.md#format-64-page-hydration) exclude that first launch.

## Empty caller lists

`graph.getCallCoverage()` returns `{ exhaustive: false, warning: string }` in a validated read. For Python the warning names incomplete call resolution. Native Python graphs also include the optional `unresolvedPythonImportCalls` count. It counts import-call occurrences without a destination across the workspace, not missed callers of this symbol. A snapshot can omit it. Zero does not cover dynamic dispatch. Caller and callee arrays still report recorded relationships only. A missing target, unsupported dispatch and an unused declaration may all yield an empty array. Check imports, registrations and source independently before removal. [Live checks](../../tests/python_clients.py) cover deletion and restoration.

A stored Python function value is a reference, not a caller. The SDK reads the committed index and does not repair malformed Python. Resolve syntax warnings and sync before relying on live answers.

`findPath(fromId, toId, ["calls"])` returns one shortest path in the
current read snapshot, including the starting node with a null edge. It
returns null for an absent endpoint or an unreachable target. An empty
filter permits all indexed edge kinds. [Measured path costs](../../benchmarks/SDK.md#format-70-sdk-paths)
vary considerably by graph shape.

## Read many nodes

Use `const byId = graph.getNodesByIds(ids)` for a list of endpoints.
The synchronous result is a new `Map<string, Node>` for one committed
snapshot. Keys follow first occurrence in the input. Duplicate IDs
collapse; missing IDs are absent. A missing workspace or owner is still
an error, even with an empty list. [ID timings](../../benchmarks/SDK.md#format-71-id-reads)
are separate from traversal and search measurements.

The reader keeps up to one small page of ID rows for the current
generation. A subsequent call returns fresh objects, not shared mutable
nodes. The [comparison](../../benchmarks/SDK.md#format-71-page-reuse)
shows faster repeated batches than the uncached adapter, still slower
than CodeGraph. This is not a cache of source text or missing IDs.

[Disjoint pages](../../benchmarks/SDK.md#format-71-disjoint-endpoints)
do not immediately populate the page cache. A repeated ID may trigger
admission. Even the second request can still query SQLite.

**macOS path changes.** The reader checks ancestor directories on every
read. If a parent is replaced by a symlink, close the reader and verify
the intended workspace before reopening it. Moving a database alone does
not transfer ownership. [Design and limits](../../docs/adr/116.md).

For Python saved imports, check the edge kind on `getCallees()` results.
Traversal can include a `references` edge for a function value assigned
but never called. Do not count it as a `calls` edge. The [live reader
control](../../tests/python_clients.cjs) checks both kinds independently.

## Optional macOS workspace check

Experimental on macOS ARM64. Node 24 headers, a C compiler and a macOS
SDK with `AT_SYMLINK_NOFOLLOW_ANY` are required. The normal SDK needs
none of these build steps. Use a disposable trusted checkout with the
matching CLI and worker already built. From its root:

```sh
NODE24="$(command -v node)"
NODE24="$NODE24" sh sdk/node/build-workspace.sh
BLOODGRAPH_SDK_MACOS=0 "$NODE24" tests/sdk_workspace.cjs
BLOODGRAPH_SDK_MACOS=1 "$NODE24" tests/sdk_workspace.cjs
```

The tests check both path modes and reject a replaced ancestor. To use
the local helper, set `BLOODGRAPH_SDK_MACOS=1` only for the Node process
that imports the SDK. It loads `sdk/node/dist/workspace.node` at import,
not from the project being indexed. Never use an untrusted binary.
Omit the flag and restart the reader to revert. A missing or incompatible
build can prevent import when requested. The portable walk remains
in use under Node permissions or when the kernel proof is unavailable.
See [measurements and limitations](../../benchmarks/SDK.md#format-146-macos-identity).

## Caller and callee traversal

`getCallers(id, depth)` and `getCallees(id, depth)` return each reachable
neighbor once, in breadth-first order, with the first qualifying edge.
They do not list every call site. The [dense graph optimization](../../docs/adr/181.md)
keeps this order and reads one snapshot per request. An empty list
does not establish that a declaration is unused.
