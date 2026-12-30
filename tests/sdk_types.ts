import Graph, { Bloodgraph, CodeGraph, type Node } from "../sdk/node";
import Common = require("../sdk/node");

async function inspect(root: string) {
  const handles: Graph[] = [
    await Graph.open(root), Bloodgraph.openSync(root),
    CodeGraph.openSync(root), Common.openSync(root, {readOnly: true}),
  ];
  for (const handle of handles) {
    const found: Node | undefined = handle.searchNodes("read")[0]?.node;
    if (found) {
      const caller: Common.Neighbor | undefined = handle.getCallers(found.id)[0];
      if (caller) await handle.getCode(caller.edge.source);
    }
    handle.close();
  }
  // @ts-expect-error This reader does not offer a writable connection.
  Graph.openSync(root, {readOnly: false});
  // @ts-expect-error Silently ignoring kind filters could broaden a query.
  handles[0].searchNodes("read", {kinds: ["class"]});
}

void inspect;
