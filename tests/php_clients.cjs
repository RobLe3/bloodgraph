const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const Bloodgraph = require("../sdk/node");
const binary = path.resolve(__dirname, "../dist", process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const graph = Bloodgraph.openSync(process.cwd());
try {
  const [quote] = graph.getNodesByName("quote");
  const targets = graph.getNodesByName("cost");
  const real = targets.find(n => n.filePath === "real.php");
  const decoy = targets.find(n => n.filePath === "other.php");
  const callers = node => graph.getCallers(node.id).map(r => r.node.id);
  const callees = () => graph.getCallees(quote.id).map(r => r.node.id);
  assert.deepEqual(callees(), [real.id]);
  assert.deepEqual(callers(real), [quote.id]);
  assert.deepEqual(callers(decoy), []);
  assert.ok(graph.getImpactRadius(real.id).nodes.has(quote.id));
  assert.ok(!graph.getImpactRadius(decoy.id).nodes.has(quote.id));
  assert.deepEqual(graph.findPath(quote.id, real.id, ["calls"]).map(s => s.node.id), [quote.id, real.id]);
  fs.unlinkSync("real.php");
  execFileSync(binary, ["sync", "--json"]);
  assert.deepEqual(callees(), []);
  assert.deepEqual(callers(decoy), []);
  assert.equal(graph.findPath(quote.id, real.id, ["calls"]), null);
} finally {
  graph.close();
}
