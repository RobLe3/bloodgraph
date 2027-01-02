"use strict";

// Differential BFS oracle over a disposable index. Preserve the first
// admissible edge, including callback metadata and same-line tie order.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { DatabaseSync } = require("node:sqlite");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const Graph = require("../sdk/node");
const binary = path.resolve(__dirname, "../dist",
  process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const scratch = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bg-sdk-paths-")));
const cwd = path.join(scratch, "work");
let db, graph;
try {
  fs.mkdirSync(cwd);
  fs.writeFileSync(path.join(cwd, "f.ts"),
    Array.from("abcdefg", n => `function ${n}(){}\n`).join(""));
  execFileSync(binary, ["index"], { cwd, env: { HOME: scratch, PATH: "" } });
  db = new DatabaseSync(path.join(cwd, ".bloodgraph/index.sqlite"));
  graph = Graph.openSync(cwd);
  const items = graph.getNodesByKind("function");
  assert.equal(items.length, 7);
  const ids = new Map(items.map(n => [n.name, n.id]));
  const nodes = new Map(items.map(n => [n.id, n]));
  const rows = [];
  const insert = db.prepare("INSERT INTO edges VALUES('f.ts',?,?,?, ?,1)");
  function add(a, b, kind, line) {
    const source = ids.get(a) ?? a, target = ids.get(b) ?? b;
    insert.run(source, target, kind, line);
    if (nodes.has(source) && nodes.has(target)) rows.push({ source, target, kind, line });
  }
  add("a", "missing", "calls", 1);
  add("missing", "g", "calls", 2);
  add("a", "b", "calls", 3);
  add("a", "b", "callback_calls", 3);
  add("a", "c", "references", 3);
  add("b", "d", "calls", 6);
  add("c", "d", "calls", 7);
  add("d", "a", "references", 8);
  add("d", "e", "callback_calls", 0);
  add("e", "f", "calls", 9);
  const compare = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  rows.sort((a, b) => a.line - b.line || compare(a.target, b.target) || compare(a.kind, b.kind));
  function route(from, to, allowed) {
    const paths = [[{ node: nodes.get(from), edge: null }]];
    const seen = new Set([from]);
    for (const steps of paths) {
      const current = steps.at(-1).node.id;
      if (current === to) return steps;
      for (const row of rows) {
        if (row.source !== current || seen.has(row.target)) continue;
        const edge = { ...row };
        if (!edge.line) delete edge.line;
        if (row.kind === "callback_calls") {
          edge.kind = "calls";
          edge.metadata = { viaCallback: true };
        }
        if (allowed.length && !allowed.includes(edge.kind)) continue;
        seen.add(row.target);
        paths.push([...steps, { node: nodes.get(row.target), edge }]);
      }
    }
    return null;
  }
  for (const filter of [[], ["calls"], ["references"], ["callback_calls"]]) {
    for (const from of ids.values()) for (const to of ids.values()) {
      assert.deepEqual(graph.findPath(from, to, filter), route(from, to, filter));
    }
  }
  assert.equal(graph.findPath("missing", ids.get("g")), null);
  assert.equal(graph.findPath(ids.get("a"), "missing"), null);
  assert.throws(() => graph.findPath("x", "y", "calls"), TypeError);
  add("a", "g", "calls", 10);
  assert.deepEqual(graph.findPath(ids.get("a"), ids.get("g")),
    route(ids.get("a"), ids.get("g"), []));
} finally {
  graph?.close();
  db?.close();
  fs.rmSync(scratch, { recursive: true, force: true });
}
