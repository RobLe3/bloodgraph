"use strict";

// Overlapping wall-clock probes, not additive phase timings. No external fixture.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const { execFileSync } = require("node:child_process");
const { DatabaseSync } = require("node:sqlite");

const root = path.resolve(process.argv[2] || path.join(__dirname, ".."));
const Graph = require(path.join(root, "sdk/node"));
const scratch = fs.mkdtempSync(path.join(os.tmpdir(), "bg-sdk-profile-"));
const cwd = path.join(scratch, "work");
const env = { HOME: scratch, TMPDIR: scratch, PATH: path.dirname(process.execPath) };
function run(name, ...args) {
  const bin = path.join(root, "dist", name + (process.platform === "win32" ? ".exe" : ""));
  return execFileSync(bin, args, { cwd, env, encoding: "utf8", timeout: 30000 });
}

function profile(graph, db) {
  const term = "lookup0001";
  const raw = run("bloodgraph", "query", term, "--json");
  const [hit] = JSON.parse(raw);
  assert.equal(hit.name, term);
  const item = graph.getNode(hit.id);
  const version = db.prepare("PRAGMA user_version");
  const id = db.prepare("SELECT id FROM symbols WHERE id=?");
  const probe = {
    spawnVersion: () => run("bloodgraph", "version"),
    workerQuery: () => run("bloodgraph-worker", "query", term),
    rankedCLI: () => run("bloodgraph", "query", term, "--json"),
    preparedId: () => id.get(hit.id),
    snapshot: () => {
      db.exec("BEGIN");
      try { return version.get(); } finally { db.exec("ROLLBACK"); }
    },
    checkedNode: () => graph.getNode(hit.id),
    decode: () => JSON.parse(raw),
    encode: () => JSON.stringify([{node: item, score: 1}]),
    sdk: () => graph.searchNodes(term),
    ambiguous: () => graph.searchNodes("lookup00"),
  };
  const names = Object.keys(probe);
  for (let round = -1; round < 20; round++) {
    for (const phase of round % 2 ? [...names].reverse() : names) {
      const start = process.hrtime.bigint();
      const value = probe[phase]();
      const ns = Number(process.hrtime.bigint() - start);
      if (phase === "sdk") assert.deepEqual(value, [{node: item, score: 1}]);
      if (phase === "ambiguous") assert.equal(value.length, 20);
      if (round >= 0) console.log(JSON.stringify({round, phase, ns}));
    }
  }
}

try {
  fs.mkdirSync(cwd);
  for (let i = 0; i < 1000; i++) {
    const name = "lookup" + String(i).padStart(4, "0");
    fs.writeFileSync(path.join(cwd, name + ".ts"), "export function " + name + "() { return 1; }\n");
  }
  assert.equal(JSON.parse(run("bloodgraph", "index", "--json")).incomplete, 0);
  const db = new DatabaseSync(path.join(cwd, ".bloodgraph/index.sqlite"), { readOnly: true });
  try {
    const graph = Graph.openSync(cwd);
    try { profile(graph, db); } finally { graph.close(); }
  } finally { db.close(); }
} finally {
  fs.rmSync(scratch, { recursive: true, force: true });
}
