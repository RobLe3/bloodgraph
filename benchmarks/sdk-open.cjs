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

function reader() {
  const Graph = require(path.join(root, "sdk/node/index.js"));
  let graph;
  process.on("message", async phase => {
    try {
      if (phase === "open") {
        graph = await Graph.open(process.cwd(), { readOnly: true });
      } else if (phase === "query") {
        if (!graph) return process.send({ skipped: true });
        const hit = (await graph.searchNodes(name, { limit: 64 }))[0]?.node;
        if (hit?.name !== name || hit.filePath !== "probe.ts") throw Error("wrong result");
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
      const child = fork(__filename, [root], options);
      children.push(child);
      return reply(child);
    }));
    for (let round = 0; round < 12; round++) {
      for (const phase of ["open", "query", "close"]) {
        const responses = Promise.all(children.map(reply));
        for (const child of children) child.send(phase);
        const results = await responses;
        console.log(JSON.stringify({ count, round, phase, results }));
        if (results.some(r => !r.ok)) failed = true;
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

async function main() {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "bg-open-"));
  try {
    const cwd = path.join(tmp, "work");
    fs.mkdirSync(cwd);
    const options = { cwd, env: { HOME: tmp, TMPDIR: tmp, PATH: path.dirname(process.execPath) } };
    fs.writeFileSync(path.join(cwd, "probe.ts"), "export function probeOpenReader(){return 1;}\n");
    const bin = path.join(root, "dist", process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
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
