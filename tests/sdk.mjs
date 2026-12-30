import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import Bloodgraph, { Bloodgraph as Named, CodeGraph } from "../sdk/node/index.js";

const require = createRequire(import.meta.url);
const [engine, entry] = process.argv.slice(2);
const Graph = entry ? require(entry).CodeGraph : Bloodgraph;
const local = engine === "bloodgraph";
const root = fs.realpathSync(process.cwd());
const app = fileURLToPath(new URL(process.platform === "win32" ? "../dist/bloodgraph.exe" : "../dist/bloodgraph", import.meta.url));
const run = op => JSON.parse(execFileSync(app, [op, "--json"], { encoding: "utf8" }));
const source = [
  "export function double(n: number) { return n * 2; }",
  "export function sum(n: number) { return double(n) + double(n); }",
  "export function run(n: number) { return sum(n); }",
  "function even(n: number): boolean { return n === 0 || odd(n - 1); }",
  "function odd(n: number): boolean { return n > 0 && even(n - 1); }",
];
assert.deepEqual(fs.readdirSync(root), []);
assert.equal(Graph.isInitialized(root), false);
fs.writeFileSync("math.ts", source.join("\n") + "\n");
if (local) {
  assert.equal(Named, Bloodgraph);
  assert.equal(CodeGraph, require("../sdk/node").CodeGraph);
  assert.equal(Bloodgraph, require("../sdk/node"));
  assert.throws(() => Graph.openSync(root));
  assert.equal(fs.existsSync(".bloodgraph"), false);
  assert.equal(run("index").incomplete, 0);
} else {
  const writer = await Graph.init(root);
  try {
    assert.equal((await writer.indexAll()).success, true);
  } finally {
    writer.close();
  }
}
assert.equal(Graph.isInitialized(root), true);
const graph = await Graph.open(root, { readOnly: true });
const second = Graph.openSync(root, { readOnly: true });
const summary = {};
try {
  assert.equal(graph.getProjectRoot(), root);
  const names = rows => rows.map(row => row.node.name).sort();
  const functions = graph.getNodesByKind("function");
  assert.equal(functions.length, 5);
  assert.equal(graph.getNodesInFile("math.ts").filter(n => n.kind === "function").length, 5);
  const hits = graph.searchNodes("double", { limit: 1 });
  assert.equal(hits.length, 1);
  assert.equal(typeof hits[0].score, "number");
  const target = hits[0].node;
  assert.equal(target.name, "double");
  assert.equal(graph.getNode("missing"), null);
  assert.equal(await graph.getCode("missing"), null);
  assert.deepEqual(graph.getNodesByName("DOUBLE"), []);
  assert.equal(graph.getNodesByName("double")[0].id, target.id);
  assert.equal(second.getNode(target.id).name, "double");
  summary.node = [target.id,target.kind,target.name,target.qualifiedName,target.filePath,
    target.language,target.startLine,target.endLine,target.startColumn,target.endColumn];
  summary.code = await graph.getCode(target.id);
  assert.equal(summary.code, source[0]);
  const context = JSON.parse(await graph.buildContext("double", {
    format: "json", maxNodes: 8, includeCode: true,
  }));
  assert.ok(context.stats.nodeCount <= 8 && context.stats.nodeCount > 0);
  assert.ok(context.entryPoints.some(n => n.id === target.id));
  const body = context.codeBlocks.find(b => b.nodeName === "double");
  assert.equal(body.content, source[0]);
  assert.ok(context.edges.some(e => e.target === target.id && e.kind === "calls"));
  const limited = JSON.parse(await graph.buildContext({title: "double", description: "sum"}, {
    format: "json", maxNodes: 8, includeCode: false,
  }));
  assert.deepEqual(limited.codeBlocks, []);
  assert.equal(limited.stats.totalCodeSize, 0);
  assert.equal(limited.query, "double: sum");
  assert.match(await graph.buildContext("double"), /double/);
  summary.context = [context.query, body.filePath, body.startLine, body.content, limited.query];
  const direct = graph.getCallers(target.id);
  assert.deepEqual(names(direct), ["sum"]);
  assert.equal(direct[0].edge.source, direct[0].node.id);
  assert.equal(direct[0].edge.target, target.id);
  assert.equal(direct[0].edge.kind, "calls");
  summary.callers = names(graph.getCallers(target.id, 2));
  assert.deepEqual(summary.callers, ["run", "sum"]);
  summary.callees = names(graph.getCallees(graph.getNodesByName("run")[0].id, 2));
  assert.deepEqual(summary.callees, ["double", "sum"]);
  const runId = graph.getNodesByName("run")[0].id;
  const impact = graph.getImpactRadius(target.id, 2);
  summary.impact = [...impact.nodes.values()].map(n => n.name).sort();
  assert.deepEqual(summary.impact, ["double", "run", "sum"]);
  assert.deepEqual(impact.roots, [target.id]);
  assert.equal(impact.truncated, undefined);
  assert.ok(impact.edges.every(e => impact.nodes.has(e.source) && impact.nodes.has(e.target)));
  assert.equal(impact.edges.filter(e => e.target === target.id).length, 2);
  const clipped = graph.getImpactRadius(target.id, 2, { maxNodes: 1 });
  assert.equal(clipped.nodes.size, 1);
  assert.equal(clipped.truncated, true);
  assert.equal(graph.getImpactRadius(target.id, 2, { maxEdges: 0 }).edges.length, 0);
  assert.deepEqual(graph.getImpactRadius("does-not-exist").roots, []);
  const path = graph.findPath(runId, target.id, ["calls"]);
  assert.equal(path[0].edge, null);
  summary.route = path.map(step => step.node.name);
  assert.deepEqual(summary.route, ["run", "sum", "double"]);
  assert.equal(graph.findPath(target.id, runId), null);
  assert.equal(graph.findPath(runId, target.id, ["contains"]), null);
  assert.equal(graph.findPath(target.id, target.id).length, 1);
  const cycle = graph.getNodesByName("even")[0];
  summary.cycle = names(graph.getCallees(cycle.id, 4));
  assert.deepEqual(summary.cycle, ["odd"]);
  second.close();
  assert.equal(graph.getNode(target.id).id, target.id);
  if (local) {
    assert.throws(() => second.getNode(target.id), /closed/);
    const transient = Graph.openSync(root);
    const pending = transient.getCode(target.id);
    const pendingContext = transient.buildContext("double");
    transient.close();
    await Promise.all([assert.rejects(pending, /closed/), assert.rejects(pendingContext, /closed/)]);
    await assert.rejects(graph.buildContext("double", {searchLimit: 1}), /unsupported/);
    await assert.rejects(graph.buildContext("--no-code"), TypeError);
    await assert.rejects(graph.buildContext("double", {includeCode: "true"}), TypeError);
    await assert.rejects(graph.buildContext("double", {maxNodes: 0}), RangeError);
    assert.throws(() => Graph.openSync(root, { readOnly:false }), /readOnly/);
    assert.throws(() => graph.searchNodes("double", { kinds:["class"] }), /unsupported/);
    assert.throws(() => graph.getCallers(target.id, -1), RangeError);
    fs.writeFileSync("math.ts", source.join("\n").replace("n * 2", "n * 3") + "\n");
    await assert.rejects(graph.getCode(target.id));
    await assert.rejects(graph.buildContext("double"));
    assert.deepEqual(JSON.parse(await graph.buildContext("double", {
      format: "json", includeCode: false,
    })).codeBlocks, []);
    assert.equal(run("sync").changed, 1);
    assert.equal(await graph.getCode(target.id), source[0].replace("n * 2", "n * 3"));
    assert.equal(fs.existsSync(".codegraph"), false);
    // Never open a companion index linked to another workspace. Verify
    // both the existing reader and a new connection refuse substitution.
    if (process.platform !== "win32") {
      fs.renameSync(".bloodgraph", "detached");
      fs.symlinkSync("detached", ".bloodgraph");
      assert.throws(() => Graph.openSync(root), /unsafe/);
      assert.throws(() => graph.getNode(target.id), /unsafe/);
      fs.unlinkSync(".bloodgraph");
      fs.renameSync("detached", ".bloodgraph");
      assert.equal(graph.getNode(target.id).name, "double");
    }
  }
} finally {
  graph.close();
}
console.log(JSON.stringify(summary));
