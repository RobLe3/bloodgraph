"use strict";

// No existing workspace, registration, installation or CodeGraph database.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const { execFileSync } = require("node:child_process");
const { DatabaseSync } = require("node:sqlite");
const Graph = require("../sdk/node");
const cli = path.resolve(__dirname, "../dist", process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bg-owner-")));
const a = path.join(root, "first");
const b = path.join(root, "second");
const store = p => path.join(p, ".bloodgraph");
const dbfile = p => path.join(store(p), "index.sqlite");
function run(cwd, operation) {
  return execFileSync(cli, [operation, "--json"], { cwd, encoding: "utf8", timeout: 30000,
    env: { HOME: root, TMPDIR: root, PATH: path.dirname(process.execPath) }, stdio: "pipe" });
}
function verify(cwd, name) {
  assert.equal(Graph.isInitialized(cwd), true);
  const graph = Graph.openSync(cwd);
  try {
    assert.equal(graph.searchNodes(name)[0].node.name, name);
  } finally { graph.close(); }
}
async function reject(cwd, message) {
  assert.throws(() => Graph.openSync(cwd), message);
  await assert.rejects(Graph.open(cwd), message);
  assert.throws(() => Graph.isInitialized(cwd), message);
}
async function main() {
  for (const [cwd, marker] of [[a, "alphaOwner"], [b, "betaOwner"]]) {
    fs.mkdirSync(cwd);
    fs.writeFileSync(path.join(cwd, "main.ts"), `export function ${marker}() {}`);
  }
  run(a, "index");
  verify(a, "alphaOwner");
  if (process.argv[2] !== "--schema-only") {
    fs.renameSync(store(a), store(b));
    await reject(b, /workspace mismatch/);
    assert.throws(() => run(b, "status"), /workspace mismatch/);
    assert.throws(() => run(b, "sync"), /workspace mismatch/);
    fs.renameSync(store(b), store(a));
    verify(a, "alphaOwner");
    run(b, "index");
    verify(b, "betaOwner");
  }
  function rename(before, after) {
    const db = new DatabaseSync(dbfile(a));
    try { db.exec(`ALTER TABLE ${before} RENAME TO ${after}`); } finally { db.close(); }
  }
  rename("edges", "missing_edges");
  await reject(a, /edges/);
  rename("missing_edges", "edges");
  verify(a, "alphaOwner");
  // A format number alone cannot certify the search and traversal tables.
  // Keep the live connection open to exercise cached statements as well.
  for (const table of ["terms", "edges"]) {
    const live = Graph.openSync(a);
    try {
      const expected = live.searchNodes("alphaOwner");
      assert.equal(expected.length, 1);
      const missing = "missing_" + table;
      rename(table, missing);
      try {
        await reject(a, new RegExp(table));
        assert.throws(() => live.searchNodes("alphaOwner"), new RegExp(table));
        assert.throws(() => live.getNode(expected[0].node.id), new RegExp(table));
      } finally {
        rename(missing, table);
      }
      assert.deepEqual(live.searchNodes("alphaOwner"), expected);
      verify(a, "alphaOwner");
    } finally { live.close(); }
  }
  console.log("SDK ownership and schema controls passed");
}
main().finally(() => fs.rmSync(root, { recursive: true, force: true }));
