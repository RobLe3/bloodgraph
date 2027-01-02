"use strict";

// Run after the optional SDK build. The only indexed files live in a
// disposable copy. Prove activation as well as rejection and recovery.
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const helper = require.resolve("../sdk/node/dist/workspace.node");
const Graph = require("../sdk/node");
const enabled = process.env.BLOODGRAPH_SDK_MACOS === "1";
assert.equal(Boolean(require.cache[helper]), enabled, "unexpected helper loading");
const sandbox = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bg-workspace-")));
const parent = path.join(sandbox, "parent");
const root = path.join(parent, "é-目录");
const moved = path.join(sandbox, "moved");
let reader;
try {
  fs.mkdirSync(root, { recursive: true });
  fs.writeFileSync(path.join(root, "probe.ts"), "export function marker() {}\n");
  execFileSync(path.resolve(__dirname, "../dist/bloodgraph"), ["index"], {
    cwd: root, env: { HOME: sandbox, PATH: "" }, timeout: 15000,
  });
  const stat = fs.lstatSync(root, { bigint: true });
  const { same } = require(helper);
  assert.equal(typeof same, "function", "kernel did not confirm ancestor rejection");
  assert(same(root, stat.dev, stat.ino));
  assert(!same(root, stat.dev, stat.ino + 1n));
  assert(!same(root, stat.dev + 1n, stat.ino));
  assert(!same(root, stat.dev, stat.ino + 2n ** 64n));
  assert(!same(root + "\0ignored", stat.dev, stat.ino));
  assert(!same(root + "a".repeat(2048), stat.dev, stat.ino));
  assert(!same(root, Number(stat.dev), stat.ino));
  reader = Graph.openSync(root);
  const marker = reader.getNodesByName("marker")[0];
  const lstat = fs.lstatSync;
  const paths = [];
  fs.lstatSync = function (file, ...rest) {
    paths.push(file);
    return lstat(file, ...rest);
  };
  try { assert.deepEqual(reader.getNode(marker.id), marker); }
  finally { fs.lstatSync = lstat; }
  assert.equal(paths.includes(parent), !enabled, "unexpected ancestor walk");
  const dir = path.join(root, ".bloodgraph");
  for (const suffix of ["", "-wal", "-shm", "-journal"]) {
    assert(paths.includes(path.join(dir, "index.sqlite" + suffix)));
  }
  assert(paths.includes(dir));
  for (const original of [root, parent]) {
    fs.renameSync(original, moved);
    fs.symlinkSync(moved, original, "dir");
    try {
      assert(!same(root, stat.dev, stat.ino));
      assert.throws(() => reader.getNode(marker.id), /unsafe project/);
    } finally {
      fs.unlinkSync(original);
      fs.renameSync(moved, original);
    }
    assert.deepEqual(reader.getNode(marker.id), marker);
  }
  console.log("workspace proof", enabled ? "native" : "portable", "passed");
} finally {
  reader?.close();
  fs.rmSync(sandbox, { recursive: true, force: true });
}
