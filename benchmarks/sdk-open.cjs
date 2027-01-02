"use strict";

// Diagnostic, not a latency test. All readers open before any reader searches
// or closes. Never point a reader at an existing user's workspace.
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const { execFileSync, fork } = require("node:child_process");
const { once } = require("node:events");

const root = path.resolve(process.argv[2] || path.join(__dirname, ".."));
const name = "probeOpenReader";
const bin = path.join(root, "dist", process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");

function reader() {
  const Graph = require(path.join(root, "sdk/node/index.js"));
  if (process.env.BLOODGRAPH_SDK_MACOS === "1") {
    const file = fs.realpathSync(path.join(root, "sdk/node/dist/workspace.node"));
    if (typeof require.cache[file]?.exports.same !== "function") {
      throw Error("requested workspace helper is not active in reader");
    }
  }
  let graph;
  process.on("message", async phase => {
    try {
      if (phase === "open") {
        graph = await Graph.open(process.cwd(), { readOnly: true });
      } else if (phase === "query") {
        if (!graph) return process.send({ skipped: true });
        const hit = (await graph.searchNodes(name, { limit: 64 }))[0]?.node;
        if (hit?.name !== name || hit.filePath !== "probe.ts") throw Error("wrong result");
      } else if (phase?.verify) {
        if (!graph) return process.send({ skipped: true });
        const hits = graph.searchNodes(name, { limit: 64 });
        const observed = hits.map(({node, score}) => [node.id, node.filePath, node.startLine, score]);
        process.send({ ok: JSON.stringify(observed) === JSON.stringify(phase.verify), observed });
        return;
      } else if (phase === "close") {
        await graph?.close();
        graph = undefined;
      } else throw Error("unexpected phase");
      process.send({ ok: true });
    } catch (e) {
      process.send({ error: e.message, code: e.code, errcode: e.errcode, stack: e.stack });
    }
  });
  process.send({ ok: true });
}

function reply(child) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => finish(Error("reader timeout")), 30000);
    function finish(error, value) {
      clearTimeout(timer);
      child.off("exit", lost);
      child.off("message", got);
      child.off("error", finish);
      if (error) reject(error);
      else resolve(value);
    }
    function lost() { finish(Error("reader exited before replying")); }
    function got(value) { finish(null, value); }
    child.once("error", finish).once("exit", lost).once("message", got);
  });
}

async function run(count, options) {
  const children = [];
  let failed = false;
  try {
    await Promise.all(Array.from({ length: count }, () => {
      const childOptions = process.env.BLOODGRAPH_SDK_MACOS === "1"
        ? { ...options, env: { ...options.env, BLOODGRAPH_SDK_MACOS: "1" } } : options;
      const child = fork(__filename, [root], childOptions);
      children.push(child);
      return reply(child);
    }));
    async function phase(round, phase, verify) {
      const responses = Promise.all(children.map(reply));
      for (const child of children) child.send(verify ? { verify } : phase);
      const results = await responses;
      console.log(JSON.stringify({ count, round, phase, verify, results }));
      if (results.some(r => !r.ok)) failed = true;
    }
    if (process.argv[3] === "--live") {
      await phase(0, "open");
      await live(phase, options);
      await phase(12, "close");
    } else {
      for (let round = 0; round < 12; round++) {
        for (const step of ["open", "query", "close"]) await phase(round, step);
      }
    }
  } finally {
    await Promise.all(children.map(async child => {
      if (child.exitCode !== null || child.signalCode !== null || !child.pid) return;
      const exited = once(child, "exit");
      child.kill();
      await exited;
    }));
  }
  return failed;
}

// Keep the same readers across edits. Verify a known result both under
// uncommitted WAL changes and after the actual CLI publishes a generation.
async function live(phase, options) {
  const { DatabaseSync } = require("node:sqlite");
  const { deepStrictEqual, equal } = require("node:assert/strict");
  function run(...args) {
    return JSON.parse(execFileSync(bin, [...args, "--json"], { ...options, timeout: 30000 }));
  }
  function expected(paths) {
    const hits = run("query", name);
    deepStrictEqual(hits.map(h => h.path).sort(), paths);
    for (const hit of hits) equal(hit.name, name);
    return hits.map((h, rank) => [h.id, h.path, h.first, hits.length - rank]);
  }
  const db = new DatabaseSync(path.join(options.cwd, ".bloodgraph/index.sqlite"));
  try {
    equal(db.prepare("PRAGMA journal_mode").get().journal_mode, "wal");
    const format = db.prepare("PRAGMA user_version").get().user_version;
    let committed = expected(["probe.ts"]);
    const extra = path.join(options.cwd, "extra.ts");
    const renamed = path.join(options.cwd, "moved.ts");
    for (let round = 0; round < 12; round++) {
      db.exec(`BEGIN IMMEDIATE; PRAGMA user_version=${format + 1}`);
      try {
        await phase(round, "uncommitted", committed);
      } finally {
        db.exec("ROLLBACK");
      }
      switch (round % 3) {
        case 0: fs.writeFileSync(extra, "export function probeOpenReader(){return 2;}\n"); break;
        case 1: fs.renameSync(extra, renamed); break;
        case 2: fs.unlinkSync(renamed); break;
      }
      equal(run("sync").incomplete, 0);
      committed = expected([["extra.ts", "probe.ts"], ["moved.ts", "probe.ts"], ["probe.ts"]][round % 3]);
      await phase(round, "committed", committed);
    }
  } finally {
    db.close();
  }
}

async function main() {
  if (process.argv[3] && process.argv[3] !== "--live") throw Error("expected [build root] [--live]");
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "bg-open-"));
  try {
    const cwd = path.join(tmp, "work");
    fs.mkdirSync(cwd);
    const options = { cwd, env: { HOME: tmp, TMPDIR: tmp, PATH: path.dirname(process.execPath) } };
    fs.writeFileSync(path.join(cwd, "probe.ts"), "export function probeOpenReader(){return 1;}\n");
    for (const operation of ["index", "sync"]) execFileSync(bin, [operation], { ...options, timeout: 30000 });
    for (const count of [1, 8, 32]) {
      if (await run(count, options)) process.exitCode = 2;
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

if (process.send) reader();
else main().catch(error => { console.error(error); process.exitCode = 1; });
