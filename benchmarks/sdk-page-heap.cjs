"use strict";

// Run one adapter per fresh Node process with --expose-gc. This is
// retained state after explicit collections, not a peak memory metric.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");

const dir = fs.realpathSync(process.argv[2]);
const Graph = require(path.join(dir, "sdk/node"));
const bin = path.join(dir, "dist", process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const root = fs.mkdtempSync(path.join(os.tmpdir(), "bg-page-heap-"));
const readers = [];
function sample() {
  global.gc();
  global.gc();
  const { rss, heapUsed } = process.memoryUsage();
  return { rss, heapUsed };
}
function probe() {
  for (const r of readers) assert.equal(r.searchNodes("target", { limit: 64 }).length, 64);
}
try {
  const sources = Array.from({ length: 80 }, (_, i) => `export function target${i}(){return ${i};}`);
  fs.writeFileSync(path.join(root, "entry.ts"), sources.join("\n"));
  execFileSync(bin, ["index"], { cwd: root, env: { PATH: "", HOME: root }, timeout: 30000 });
  for (let i = 0; i < 32; i++) readers.push(Graph.openSync(root));
  probe();
  const initial = sample();
  for (let i = 0; i < 5; i++) probe();
  const warm = sample();
  for (const r of readers) r.close();
  readers.length = 0;
  console.log(JSON.stringify({ version: path.basename(dir), initial, warm, closed: sample() }));
} finally {
  for (const r of readers) r.close();
  fs.rmSync(root, { recursive: true, force: true });
}
