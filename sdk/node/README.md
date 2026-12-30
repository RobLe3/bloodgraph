# Node reader for Bloodgraph

Experimental, not a drop-in replacement. Use Node 24, a local build of this checkout and an existing **Bloodgraph** index (format 29). Run `dist/bloodgraph index` in a disposable project before opening it. This adapter does not open CodeGraph databases. It is not required by the Blood executable or MCP server.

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
  }
} finally {
  graph.close();
}
```

[Types and supported methods](index.d.ts) · [CodeGraph example](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/README.md#library-usage)

The named `CodeGraph` export is an alias for explicit migrations, not an instruction to redirect an existing client. The library uses Node's built-in SQLite reader. Each traversal reads one committed snapshot. Reads can use SQLite shared memory. They do not update the index. Keep the two matching binaries in `dist/`: ranked searches invoke the Blood CLI synchronously, source reads asynchronously. Both reject intervening database changes. Close and reopen after replacing a database. Do not mix builds.

- **Freshness:** structure reflects the last index or sync. Run sync after editing. Source requests use Bloodgraph's verified declaration spans and can reject stale files. CodeGraph's library can return entire lines instead.
- **Ranking:** search supports only `limit` (0–64, default 20). Scores describe position within a Bloodgraph result, not calibrated relevance. Unimplemented filters raise errors.
- **Graph:** callers and callees deduplicate neighbors, keep edge direction and omit the root. Depth is bounded to 64. Impact defaults to 10,000 nodes and 50,000 edges and flags truncation. Ordering and edge sets may differ. Callbacks carry a metadata flag. Path lookup uses stored directed edges.
- **Gaps:** no writes, automatic watching, events, context builder or low-level CodeGraph exports. Node fields such as update timestamps and some metadata are not available. No npm package has been published.

Run `make test-sdk NODE24=/absolute/path/to/node` after [preparing the pinned peers](../../benchmarks/LOOKUPS.md). The TypeScript check includes unsupported options. The live comparison exercises an isolated five-function TypeScript project, two readers, duplicate calls, cycles, a path and bounded impact. It checks selected outputs, not full API or performance parity. Additional adapter-only cases cover stale source, sync, linked index refusal on POSIX and closing during an asynchronous read.
