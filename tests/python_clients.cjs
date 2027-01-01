const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const Bloodgraph = require("../sdk/node");
const binary = path.resolve(__dirname, "../dist", process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const graph = Bloodgraph.openSync(process.cwd());
try {
  const coverage = graph.getCallCoverage();
  assert.equal(coverage.exhaustive, false);
  assert.match(coverage.warning, /non-use/);
  assert.equal(coverage.unresolvedPythonImportCalls, 0);
  const target = graph.getNodesByName("tick")[0];
  const use = graph.getNodesByName("use")[0];
  const callerNames = id => graph.getCallers(id).map(r => r.node.name);
  assert.deepEqual(callerNames(target.id), ["use"]);
  assert.deepEqual(callerNames(graph.getNodesByName("unused")[0].id), []);
  // CodeGraph-compatible neighbors include references: assigning dynamic
  // is a value read. Only the earlier value captured by keep is called.
  const references = process.argv[3] === "rebound"
    ? [[graph.getNodesByName("dynamic")[0].id, "references"]] : [];
  const neighbors = () => graph.getCallees(use.id).map(r => [r.node.id, r.edge.kind]).sort();
  const linked = [...references, [target.id, "calls"]].sort();
  assert.deepEqual(neighbors(), linked);
  assert.ok(graph.getImpactRadius(target.id).nodes.has(use.id));
  const route = () => graph.findPath(use.id, target.id, ["calls"])?.map(s => s.node.id);
  assert.deepEqual(route(), [use.id, target.id]);
  assert.deepEqual(graph.getCallees(graph.getNodesByName("dynamic")[0].id), []);
  const provider = process.argv[2] === "namespace" ? "acme/jobs/lib.py" : "lib.py";
  assert.equal(target.filePath, provider);
  const body = fs.readFileSync(provider);
  fs.unlinkSync(provider);
  execFileSync(binary, ["sync", "--json"]);
  assert.deepEqual(neighbors(), references);
  assert.equal(route(), undefined);
  assert.equal(graph.getCallCoverage().unresolvedPythonImportCalls, 1);
  fs.writeFileSync(provider, body);
  execFileSync(binary, ["sync", "--json"]);
  assert.deepEqual(callerNames(target.id), ["use"]);
  assert.equal(graph.getCallCoverage().unresolvedPythonImportCalls, 0);
  assert.deepEqual(neighbors(), linked);
  assert.deepEqual(route(), [use.id, target.id]);
} finally {
  graph.close();
}
