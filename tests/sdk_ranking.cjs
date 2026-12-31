"use strict";

// Compare full identities, ordering, limits and scores against the Blood CLI.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const child = require("node:child_process");
const exec = child.execFileSync;
let searches = 0;
child.execFileSync = (file, args, opts) => {
  if (args[0] === "query") searches++;
  return exec(file, args, opts);
};
const Graph = require("../sdk/node");
child.execFileSync = exec;
const root = fs.mkdtempSync(path.join(os.tmpdir(), "bg-sdk-rank-"));
const cwd = path.join(root, "work");
const bin = path.resolve(__dirname, "../dist", process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
function run(...args) {
  return JSON.parse(exec(bin, [...args, "--json"], { cwd, encoding: "utf8", timeout: 30000,
    env: { HOME: root, TMPDIR: root, PATH: path.dirname(process.execPath) } }));
}

function check(graph, query) {
  const oracle = run("query", query);
  const expected = oracle.map((h, rank) => ({ node: graph.getNode(h.id), score: oracle.length - rank }));
  for (const limit of [1, 0, 64, 20]) {
    const actual = graph.searchNodes(query, { limit });
    assert.deepEqual(actual, expected.slice(0, limit), query);
    if (actual.length) actual[0].node.name = "caller mutation";
  }
  assert.deepEqual(graph.searchNodes(query), expected.slice(0, 20));
  return expected;
}

try {
  fs.mkdirSync(cwd);
  fs.writeFileSync(path.join(cwd, "main.ts"), [
    "export function singletonCase() {}",
    "export function match_name() {}",
    "export function match_nameMore() {}",
    "export function café() {}",
    "export class Ambiguous { run() {} }",
    "export interface Action { run(): void }",
    "export function run() {}",
    ...Array.from({ length: 70 }, (_, i) => "export function largeGroup" + i + "() {}"),
  ].join("\n"));
  assert.equal(run("index").incomplete, 0);
  const graph = Graph.openSync(cwd);
  try {
    for (const q of ["singletonCase", "SINGLETONCASE", "singletonCas", "nowhere", "cafe"]) check(graph, q);
    assert.equal(searches, 0, "zero/single-candidate queries must avoid process startup");
    for (const q of ["match_name", "Ambiguous", "run", "Ambiguous.run", "café", "run name", "largeGroup"]) {
      const before = searches;
      const expected = check(graph, q);
      if (q === "largeGroup") assert.equal(expected.length, 64);
      if (expected.length > 1) assert.equal(searches - before, 1, "rank once per generation");
    }
    const before = searches;
    fs.writeFileSync(path.join(cwd, "extra.ts"), "export function run() {}\n");
    assert.equal(run("sync").changed, 1);
    assert.ok(check(graph, "run").some(x => x.node.filePath === "extra.ts"));
    assert.equal(searches - before, 1, "refresh ordered identities on commit");
    fs.unlinkSync(path.join(cwd, "extra.ts"));
    run("sync");
    assert.ok(check(graph, "run").every(x => x.node.filePath !== "extra.ts"));
    assert.throws(() => graph.searchNodes({}), TypeError);
    assert.throws(() => graph.searchNodes("   "));
    assert.throws(() => graph.searchNodes("a".repeat(4097)));
  } finally { graph.close(); }
  console.log("SDK ranking matches CLI before and after sync");
} finally { fs.rmSync(root, {recursive: true, force: true}); }
