"use strict";

// Compare full identities, ordering, limits and scores against the Blood CLI.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const child = require("node:child_process");
const { DatabaseSync, StatementSync } = require("node:sqlite");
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

// Use named columns as an independent oracle for positional hydration.
// Count actual SELECT executions, not prepares or elapsed milliseconds.
function checkBroad(graph, expected, fits = true) {
  const db = new DatabaseSync(path.join(cwd, ".bloodgraph/index.sqlite"), { readOnly: true });
  try {
    const lookup = db.prepare("SELECT s.*, f.lang FROM symbols s JOIN files f ON f.path=s.path WHERE s.id=?");
    for (const item of graph.getNodesInFile("main.ts")) {
      const row = lookup.get(item.id);
      const full = {
        id: row.id, kind: row.kind, name: row.name, qualifiedName: row.q, filePath: row.path,
        language: row.lang, startLine: row.start, endLine: row.end, startColumn: row.col,
        endColumn: row.end_col, isExported: Boolean(row.exported),
      };
      if (row.sig) full.signature = row.sig;
      assert.deepEqual(item, full);
      assert.deepEqual(graph.getNode(item.id), full);
    }
  } finally { db.close(); }
  let seen = 0;
  for (const limit of [0, 1, 7, 8, 20, 63, 64, 64, 20, 8]) {
    const warm = fits && seen >= limit && limit >= 8;
    const proto = StatementSync.prototype;
    const { get, all } = proto;
    let reads = 0;
    const count = fn => function (...args) {
      if (/JOIN files f/.test(this.sourceSQL)) reads++;
      return fn.apply(this, args);
    };
    proto.get = count(get);
    proto.all = count(all);
    try {
      assert.deepEqual(graph.searchNodes("largeGroup", { limit }), expected.slice(0, limit));
    } finally {
      proto.get = get;
      proto.all = all;
    }
    assert.equal(reads, warm ? 0 : limit >= 8 ? 1 : limit, "batch broad result hydration");
    seen = Math.max(seen, limit);
  }
}

// Count page fetches independently of CPU scheduling. Both prefixes
// select existing largeGroup symbols but have different ranked IDs.
function checkRotation(graph, fits = true) {
  const keys = ["largeGroup1", "largeGroup2", "largeGroup"];
  const pages = keys.map(query => graph.searchNodes(query, { limit: 64 }));
  assert.deepEqual(pages.map(page => page.length), [11, 11, 64]);
  const proto = StatementSync.prototype;
  const all = proto.all;
  let reads = 0;
  proto.all = function (...args) {
    if (/JOIN files f/.test(this.sourceSQL)) reads++;
    return all.apply(this, args);
  };
  function request(i, count) {
    const actual = graph.searchNodes(keys[i], { limit: 64 });
    assert.deepEqual(actual, pages[i]);
    assert.equal(reads, count, "alternating ranked page hydration");
    actual[0].node.name = "caller mutation";
  }
  try {
    request(0, 1);
    request(0, 1);
    request(1, 2);
    request(1, 2);
    if (!fits) {
      // The rows fit independently, but the strings exceed the shared cap.
      request(0, 3);
      request(1, 4);
      return;
    }
    request(0, 2);
    request(1, 2);
    request(2, 3); // a 64-row page must evict both smaller pages
    request(2, 3);
    request(0, 4);
    request(1, 5);
  } finally { proto.all = all; }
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
      if (q === "largeGroup") {
        assert.equal(expected.length, 64);
        // Start cold so the point and batch miss checks still run.
        const other = Graph.openSync(cwd);
        try {
          checkBroad(other, expected);
        } finally { other.close(); }
      }
      if (expected.length > 1) assert.equal(searches - before, q === "largeGroup" ? 2 : 1,
        "rank once per reader and generation");
    }
    const rotating = Graph.openSync(cwd);
    try { checkRotation(rotating); } finally { rotating.close(); }
    const budget = new DatabaseSync(path.join(cwd, ".bloodgraph/index.sqlite"));
    try {
      const pair = budget.prepare("SELECT id,sig FROM symbols WHERE name IN ('largeGroup1','largeGroup2')").all();
      assert.equal(pair.length, 2);
      const change = budget.prepare("UPDATE symbols SET sig=? WHERE id=?");
      for (const { id } of pair) change.run("x".repeat(34000), id);
      checkRotation(graph, false);
      for (const { sig, id } of pair) change.run(sig, id);
      checkRotation(graph);
    } finally { budget.close(); }
    const page = graph.searchNodes("largeGroup");
    const id = page[0].node.id;
    page[0].node.signature = "mutated";
    page[0].score = -1;
    const writer = new DatabaseSync(path.join(cwd, ".bloodgraph/index.sqlite"));
    try {
      const expected = graph.getNode(id);
      writer.exec("BEGIN IMMEDIATE");
      writer.prepare("UPDATE symbols SET sig=? WHERE id=?").run("updated", id);
      assert.deepEqual(graph.searchNodes("largeGroup")[0], {node: expected, score: 64});
      writer.exec("COMMIT");
      assert.deepEqual(graph.searchNodes("largeGroup")[0],
        {node: {...expected, signature: "updated"}, score: 64});
      // Oversize pages must not displace or retain large signatures.
      const change = writer.prepare("UPDATE symbols SET sig=? WHERE id=?");
      change.run("x".repeat(65537), id);
      checkBroad(graph, check(graph, "largeGroup"), false);
      change.run(expected.signature ?? null, id);
      assert.deepEqual(graph.searchNodes("largeGroup")[0].node, expected);
    } finally { writer.close(); }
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
