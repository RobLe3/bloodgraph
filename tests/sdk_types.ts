import Graph, { Bloodgraph, CodeGraph, type Node } from "../sdk/node";
import Common = require("../sdk/node");

async function inspect(root: string) {
  const handles: Graph[] = [
    await Graph.open(root), Bloodgraph.openSync(root),
    CodeGraph.openSync(root), Common.openSync(root, {readOnly: true}),
  ];
  for (const handle of handles) {
    const exhaustive: false = handle.getCallCoverage().exhaustive;
    const misses: number | undefined = handle.getCallCoverage().unresolvedPythonImportCalls;
    const found: Node | undefined = handle.searchNodes("read")[0]?.node;
    if (found) {
      const byId: Map<string, Node> = handle.getNodesByIds([found.id] as const);
      byId.get(found.id);
      // @ts-expect-error IDs are strings, not SQLite row numbers.
      handle.getNodesByIds([0]);
      const caller: Common.Neighbor | undefined = handle.getCallers(found.id)[0];
      if (caller) await handle.getCode(caller.edge.source);
    }
    const md: string = await handle.buildContext({title: "read", description: "caller"}, {maxNodes: 10});
    JSON.parse(await handle.buildContext("read", {format: "json", includeCode: false}));
    // @ts-expect-error No silent fallback for unsupported traversal options.
    await handle.buildContext("read", {traversalDepth: 3});
    handle.close();
  }
  // @ts-expect-error This reader does not offer a writable connection.
  Graph.openSync(root, {readOnly: false});
  // @ts-expect-error Silently ignoring kind filters could broaden a query.
  handles[0].searchNodes("read", {kinds: ["class"]});
}

void inspect;
