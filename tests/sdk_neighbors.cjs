"use strict";

// Compare full BFS steps, not just endpoint counts. Instrument the adapter
// separately from latency runs to catch repeated declaration materialization.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { DatabaseSync } = require("node:sqlite");
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const Graph = require("../sdk/node");
const binary = path.resolve(__dirname, "../dist",
  process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const scratch = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bg-sdk-adj-")));
const cwd = path.join(scratch, "work");
let db, graph, full = 0;
const prepare = DatabaseSync.prototype.prepare;
try {
  fs.mkdirSync(cwd);
  const layer = prefix => Array.from({ length: 16 }, (_, i) => prefix + i);
  const left = layer("x"), right = layer("y");
  const names = ["entry", ...left, ...right, "finish", "extra", "ignored", "late"];
  fs.writeFileSync(path.join(cwd, "f.ts"),
    names.map(n => `function ${n}(){}\n`).join(""));
  execFileSync(binary, ["index"], { cwd, env: { HOME: scratch, PATH: "" } });
  db = new DatabaseSync(path.join(cwd, ".bloodgraph/index.sqlite"));
  DatabaseSync.prototype.prepare = function (sql) {
    const stmt = prepare.call(this, sql);
    if (/(?:FROM|JOIN) edges e/i.test(sql)) {
      const iterate = stmt.iterate.bind(stmt);
      stmt.iterate = function* (...args) {
        for (const row of iterate(...args)) {
          if (row.length === 16) full++;
          yield row;
        }
      };
    }
    return stmt;
  };
  graph = Graph.openSync(cwd);
  const items = graph.getNodesByKind("function");
  assert.equal(items.length, names.length);
  const ids = new Map(items.map(n => [n.name, n.id]));
  const nodes = new Map(items.map(n => [n.id, n]));
  const edges = [];
  const insert = db.prepare("INSERT INTO edges VALUES('f.ts',?,?,?,?,1)");
  function add(a, b, line, kind = "calls") {
    const source = ids.get(a) ?? a, target = ids.get(b) ?? b;
    insert.run(source, target, kind, line);
    if (nodes.has(source) && nodes.has(target) && kind !== "contains") {
      edges.push({ source, target, kind, line });
    }
  }
  for (const [i, x] of left.entries()) {
    add("entry", x, i + 1);
    add(right[i], "finish", i + 1);
    for (const y of right) add(x, y, 42);
  }
  add("finish", "entry", 3);
  add(left[0], right[0], 42, "callback_calls");
  add(left[15], "extra", 0, "callback_calls");
  add(left[13], "late", 25, "callback_calls");
  add(left[14], "late", 1, "calls");
  add("late", right[13], 25, "callback_calls");
  add("late", right[14], 1, "calls");
  add("extra", right[15], 0, "instantiates");
  add(left[15], "missing", 2);
  add("missing", right[15], 2);
  db.exec("INSERT INTO symbols VALUES('orphan','gone.ts','function','gone','gone',1,1,1,'',0,1)");
  add(left[15], "orphan", 1);
  add("orphan", right[15], 1);
  add(left[15], "ignored", 0, "contains");
  add("ignored", right[15], 0, "contains");
  add("extra", "entry", 7, "references");
  add("extra", "finish", 8, "imports");
  add("entry", "finish", 9, "navigates");
  const compare = (a, b) => a < b ? -1 : a > b ? 1 : 0;
  function verify(incoming, depth) {
    const root = ids.get(incoming ? "finish" : "entry");
    const queue = [[root, 0]], seen = new Set([root]), expected = [];
    for (const [id, d] of queue) {
      if (d >= depth) break;
      for (const row of edges) {
        if ((incoming ? row.target : row.source) !== id) continue;
        const to = incoming ? row.source : row.target;
        if (seen.has(to)) continue;
        seen.add(to);
        queue.push([to, d + 1]);
        const edge = { ...row };
        if (!edge.line) delete edge.line;
        if (edge.kind === "callback_calls") {
          edge.kind = "calls";
          edge.metadata = { viaCallback: true };
        }
        expected.push({ node: nodes.get(to), edge });
      }
    }
    full = 0;
    const got = incoming ? graph.getCallers(root, depth) : graph.getCallees(root, depth);
    assert.deepEqual(got, expected);
    if (got.length) {
      got[0].node.name = "changed";
      got[0].edge.kind = "changed";
    }
    return full;
  }
  const work = [];
  for (let pass = 0; pass < 2; pass++) {
    edges.sort((a, b) => a.line - b.line || compare(a.source, b.source) ||
      compare(a.target, b.target) || compare(a.kind, b.kind));
    for (const incoming of [false, true]) {
      for (const depth of [0, 1, 2, 3, 64]) work.push(verify(incoming, depth));
    }
    if (!pass) {
      db.exec("DELETE FROM edges WHERE line=0");
      for (let i = edges.length - 1; i >= 0; --i) if (!edges[i].line) edges.splice(i, 1);
      add(left[14], "extra", 5, "references");
    }
  }
  assert.ok(Math.max(...work) < 160, "decoded most duplicate declarations: " + work);
} finally {
  DatabaseSync.prototype.prepare = prepare;
  graph?.close();
  db?.close();
  fs.rmSync(scratch, { recursive: true, force: true });
}
