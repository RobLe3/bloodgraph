"use strict";

// Same worker, same frozen index, two adapters. Measure warm in-process pages,
// not process startup, the first ranked lookup or transport to a client.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const latency = process.argv[2] === "--latency";
const batches = process.argv[2] === "--batches";
const churn = process.argv[2] === "--churn";
const rotate = process.argv[2] === "--rotate";
const roots = process.argv.slice(latency || batches || churn || rotate ? 3 : 2).map(p => fs.realpathSync(p));
assert.equal(roots.length, 2, "usage: node sdk-pages.cjs [--latency | --batches | --churn | --rotate] BASE CANDIDATE");
const suffix = process.platform === "win32" ? ".exe" : "";
function identity(root) {
  function hash(file) {
    return createHash("sha256").update(fs.readFileSync(path.join(root, file))).digest("hex");
  }
  return {
    launcher: hash("dist/bloodgraph" + suffix),
    worker: hash("dist/bloodgraph-worker" + suffix),
    sdk: hash("sdk/node/index.js"),
    ...require("./sdk_workspace.cjs")(root),
  };
}
const builds = roots.map(identity);
assert.equal(builds[0].launcher, builds[1].launcher);
assert.equal(builds[0].worker, builds[1].worker);
assert.notEqual(builds[0].sdk, builds[1].sdk);
const write = row => console.log(JSON.stringify(row));
const count = 128;
const rounds = 14;
write({ builds, node: process.version, count, rounds, latency, batches, churn, rotate });
const scratch = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bg-pages-")));
const cwd = path.join(scratch, "work");
const term = i => "lookup" + String(i).padStart(4, "0");
const readers = [];
try {
  fs.mkdirSync(cwd);
  for (let i = 0; i < 256; i++) {
    fs.writeFileSync(path.join(cwd, term(i) + ".ts"),
      `export function ${term(i)}(){return 1}\nexport class Handler { send(){} }\n`);
  }
  const lines = Array.from({ length: 64 }, (_, i) => `export function reach${i}(){hub()}`);
  fs.writeFileSync(path.join(cwd, "edge.ts"), "export function hub() {}\n" + lines.join("\n"));
  const out = execFileSync(path.join(roots[0], "dist/bloodgraph" + suffix), ["index", "--json"],
    { cwd, env: { PATH: "", HOME: scratch }, timeout: 30000, encoding: "utf8" });
  assert.equal(JSON.parse(out).incomplete, 0);
  for (const root of roots) readers.push(require(path.join(root, "sdk/node")).openSync(cwd));
  const hub = readers[0].getNodesByName("hub")[0].id;
  const forward = batches ? readers[0].getNodesInFile("edge.ts").slice(0, 55).map(n => n.id) : [];
  const lists = [forward, [...forward].reverse()];
  const all = churn ? readers[0].getNodesByKind("function").map(n => n.id) : [];
  const first = all.slice(0, 55);
  const pages = {
    disjoint: [first, all.slice(55, 110)],
    same: [first, first],
    rotating: [first, [...first].reverse()],
    partial: [first, all.slice(27, 82)],
  };
  if (churn) assert.equal(new Set(pages.disjoint.flat()).size, 110);
  // Alternate disjoint rankings on every request. Repeating a single
  // ranked page is not evidence that switching queries is cheap.
  const cases = rotate ? Object.fromEntries([8, 20, 64].map(limit =>
    ["rotate" + limit, [limit, (g, i) => g.searchNodes(i % 2 ? "send" : "lookup", { limit })]])) : churn ? Object.fromEntries(Object.entries(pages).map(([name, pair]) =>
    [name, [55, (g, i) => [...g.getNodesByIds(pair[i % 2]).values()]]])) : batches ? {
    same: [55, g => [...g.getNodesByIds(forward).values()]],
    rotating: [55, (g, i) => [...g.getNodesByIds(lists[i % 2]).values()]],
    absent: [55, g => [...g.getNodesByIds([...forward, "missing"]).values()]],
  } : {
    byID: [1, g => [g.getNode(hub)]],
    callers: [64, g => g.getCallers(hub)],
    byFile: [66, g => g.getNodesInFile("edge.ts")],
    warm: [1, (g, i) => g.searchNodes(term(i % 8))],
    empty: [0, (g, i) => g.searchNodes("noSuch" + i % 8)],
    top1: [1, g => g.searchNodes("send", { limit: 1 })],
    top4: [4, g => g.searchNodes("Handler", { limit: 4 })],
    top8: [8, g => g.searchNodes("lookup", { limit: 8 })],
    top20: [20, g => g.searchNodes("lookup")],
    top64: [64, g => g.searchNodes("send", { limit: 64 })],
  };
  for (let trial = -2; trial < rounds; trial++) {
    for (const [name, [size, query]] of Object.entries(cases)) {
      const both = [], times = [], samples = [[], []];
      for (const slot of trial % 2 ? [1, 0] : [0, 1]) {
        const results = [];
        const start = process.hrtime.bigint();
        if (latency) {
          for (let i = 0; i < count; i++) {
            const before = process.hrtime.bigint();
            const page = query(readers[slot], i);
            samples[slot].push(Number(process.hrtime.bigint() - before));
            results.push(page);
          }
        } else {
          for (let i = 0; i < count; i++) results.push(query(readers[slot], i));
        }
        times[slot] = Number(process.hrtime.bigint() - start) / count / 1000;
        both[slot] = results;
      }
      assert.ok(both[0].every(page => page.length === size), name);
      if (name === "byID") assert.ok(both[0].every(([node]) => node.id === hub && node.name === "hub"));
      if (churn || batches) {
        for (const [i, page] of both[0].entries()) {
          const expected = churn ? pages[name][i % 2] : name === "rotating" ? lists[i % 2] : forward;
          assert.deepEqual(page.map(n => n.id), expected);
        }
      }
      assert.deepEqual(both[1], both[0], name);
      if (trial >= 0) {
        const measures = latency ? { samples_ns: samples } : { baseline_us: times[0], candidate_us: times[1] };
        write({ trial, name, ...measures });
      }
    }
  }
  assert.deepEqual(roots.map(identity), builds);
  write({ verified: true });
} finally {
  for (const reader of readers) reader.close();
  fs.rmSync(scratch, { recursive: true, force: true });
}
