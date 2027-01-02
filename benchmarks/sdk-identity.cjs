"use strict";

// Disjoint probes, not additive phase timings. Never skip validation
// in the production reader. Run with Node 24 and an SDK checkout.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { DatabaseSync } = require("node:sqlite");
const project = fs.realpathSync(process.argv[2]);
const Graph = require(path.join(project, "sdk/node"));
const dist = path.join(project, "dist");
const bin = path.join(dist, process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const hash = file => createHash("sha256").update(fs.readFileSync(file)).digest("hex");
const emit = row => console.log(JSON.stringify(row));
const count = 256;
emit({ ...require("./sdk_workspace.cjs")(project), launcher: hash(bin), worker: hash(bin.replace(/(\.exe)?$/, "-worker$1")),
  sdk: hash(path.join(project, "sdk/node/index.js")), node: process.version,
  platform: process.platform, arch: process.arch, count });
const work = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bg-sdk-cost-")));
try {
  for (const levels of [1, 6]) {
    const root = path.join(work, ...Array(levels).fill("tree"));
    fs.mkdirSync(root, { recursive: true });
    fs.writeFileSync(path.join(root, "one.ts"), "export function unique() {}\n");
    execFileSync(bin, ["index"], { cwd: root, env: { PATH: "", HOME: work }, timeout: 30000 });
    const dir = path.join(root, ".bloodgraph");
    const file = path.join(dir, "index.sqlite");
    const sides = ["-wal", "-shm", "-journal"].map(s => file + s);
    const parents = [];
    for (let d = path.dirname(root); d !== path.dirname(d); d = path.dirname(d)) parents.unshift(d);
    const db = new DatabaseSync(file, { readOnly: true });
    const reader = Graph.openSync(root);
    try {
      const expected = reader.getNodesByName("unique");
      assert.equal(expected.length, 1);
      const id = expected[0].id;
      const lookup = db.prepare("SELECT s.id,s.kind,s.name,s.q,s.path,f.lang,s.start,s.end,s.col,s.end_col,s.sig,s.exported FROM symbols s JOIN files f ON f.path=s.path WHERE s.id=?");
      lookup.setReturnArrays(true);
      const probes = {
        hot: () => reader.getNode(id).id === id,
        emptyBatch: () => reader.getNodesByIds([]).size === 0,
        lookup: () => lookup.get(id)[0] === id,
        ancestors: () => process.platform === "darwin"
          ? parents.every(d => fs.lstatSync(d).isDirectory()) : fs.realpathSync(root) === root,
        files: () => fs.lstatSync(root, { bigint: true }).isDirectory() &&
          fs.lstatSync(dir, { bigint: true }).isDirectory() &&
          sides.every(s => !fs.lstatSync(s, { throwIfNoEntry: false })?.isSymbolicLink()) &&
          fs.lstatSync(file, { bigint: true }).isFile(),
      };
      for (let round = -4; round < 16; round++) {
        const keys = Object.keys(probes);
        const row = { levels, ancestorsCount: parents.length, round };
        for (const name of round % 2 ? keys.reverse() : keys) {
          const probe = probes[name];
          let ok = true;
          const start = process.hrtime.bigint();
          for (let j = 0; j < count; j++) ok = probe() && ok;
          row[name] = Number(process.hrtime.bigint() - start) / count / 1000;
          assert.ok(ok, name);
        }
        if (round >= 0) emit(row);
      }
    } finally { reader.close(); db.close(); }
  }
} finally { fs.rmSync(work, { recursive: true, force: true }); }
