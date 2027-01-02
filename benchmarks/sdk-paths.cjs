"use strict";

// Diagnostic, not peer qualification. Time one reader at a time on the same
// immutable input. With only BASE, count BFS work outside any timed run.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { DatabaseSync } = require("node:sqlite");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const idsOnly = process.argv[2] === "--ids";
const searchOnly = process.argv[2] === "--search";
const neighbors = process.argv[2] === "--neighbors";
const roots = process.argv.slice(idsOnly || searchOnly || neighbors ? 3 : 2).map(p => fs.realpathSync(p));
assert.ok([1, 2, 3].includes(roots.length), "usage: node sdk-paths.cjs BASE [CANDIDATE | RELEASE DEV]");
const peers = roots.length === 3;
if (idsOnly || searchOnly) assert.ok(peers && !process.env.BG_PATH_SPARSE, "usage: --ids|--search BG RELEASE DEV");
const pins = [null, "1dd70eb2f9987e2110f8962557f467f6107a94ae", "84428f9836c126e8fff812c0e4bb592d0bc3f13f"];
const suffix = process.platform === "win32" ? ".exe" : "";
const hash = data => createHash("sha256").update(data).digest("hex");
function identity(root, slot) {
  const digest = name => hash(fs.readFileSync(path.join(root, name)));
  if (peers && slot) {
    const git = (...args) => execFileSync("git", args, { cwd: root, encoding: "utf8" }).trim();
    assert.equal(git("rev-parse", "HEAD"), pins[slot]);
    assert.equal(git("status", "--porcelain", "--untracked-files=no"), "");
    return { pin: pins[slot], sdk: digest("dist/index.js"), cli: digest("dist/bin/codegraph.js"),
      traversal: digest("dist/graph/traversal.js") };
  }
  return {
    launcher: digest("dist/bloodgraph" + suffix),
    worker: digest("dist/bloodgraph-worker" + suffix),
    sdk: digest("sdk/node/index.js"),
    ...require("./sdk_workspace.cjs")(root),
  };
}
const builds = roots.map(identity);
const profile = roots.length === 1;
let scans = 0, rows = 0, fullRows = 0;
if (profile) {
  const prepare = DatabaseSync.prototype.prepare;
  DatabaseSync.prototype.prepare = function (sql) {
    const stmt = prepare.call(this, sql);
    if (/(?:FROM|JOIN) edges e/i.test(sql)) {
      const iterate = stmt.iterate.bind(stmt);
      stmt.iterate = function* (...args) {
        scans++;
        for (const row of iterate(...args)) {
          rows++;
          if (row.length === 16) fullRows++;
          yield row;
        }
      };
    }
    return stmt;
  };
} else if (!peers) {
  assert.equal(builds[0].launcher, builds[1].launcher);
  assert.equal(builds[0].worker, builds[1].worker);
  assert.notEqual(builds[0].sdk, builds[1].sdk);
}

const emit = row => console.log(JSON.stringify(row));
const width = 24;
const layer = prefix => Array.from({ length: width }, (_, i) => prefix + i);
const functions = new Map([
  ["entry", layer("left")],
  ...layer("left").map(n => [n, layer("right")]),
  ...layer("right").map(n => [n, ["entry", "finish"]]),
  ["finish", []], ["isolated", []],
  ["a", ["b"]], ["b", ["c"]], ["c", ["d"]], ["d", []],
]);
if (neighbors) {
  // Equal width to the dense frontier but no repeated destinations.
  functions.set("tree", layer("parent"));
  for (const [i, parent] of layer("parent").entries()) {
    functions.set(parent, ["leaf" + i]);
    functions.set("leaf" + i, []);
  }
}
const source = [...functions].map(([name, calls]) =>
  `export function ${name}(){${calls.map(n => n + "();").join("")}}\n`).join("");
const dir = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bg-path-")));
const cwd = path.join(dir, "project");
const readers = [];
try {
  fs.mkdirSync(cwd);
  fs.writeFileSync(path.join(cwd, "routes.ts"), source);
  const out = JSON.parse(execFileSync(path.join(roots[0], "dist/bloodgraph" + suffix),
    ["index", "--json"], { cwd, env: { HOME: dir, PATH: "" }, timeout: 15000 }));
  assert.equal(out.incomplete, 0);
  assert.equal(out.calls, [...functions.values()].reduce((n, xs) => n + xs.length, 0));
  const expectedCalls = [...functions].flatMap(([name, calls]) =>
    calls.map(next => name + ":" + next)).sort();
  function verify(work, peer) {
    assert.equal(fs.readFileSync(path.join(work, "routes.ts"), "utf8"), source);
    const file = peer ? ".codegraph/codegraph.db" : ".bloodgraph/index.sqlite";
    const db = new DatabaseSync(path.join(work, file), { readOnly: true });
    try {
      const [table, a, b] = peer ? ["nodes", "source", "target"] : ["symbols", "src", "dst"];
      const calls = db.prepare(`SELECT s.name || ':' || t.name AS pair FROM edges e
        LEFT JOIN ${table} s ON s.id=e.${a} LEFT JOIN ${table} t ON t.id=e.${b}
        WHERE e.kind IN ('calls','callback_calls')`).all();
      assert.deepEqual(calls.map(r => r.pair).sort(), expectedCalls);
    } finally { db.close(); }
  }
  verify(cwd, false);
  if (peers) {
    const home = path.join(dir, "home");
    fs.mkdirSync(home);
    Object.assign(process.env, { HOME: home, CODEGRAPH_NO_DOWNLOAD: "1",
      CODEGRAPH_TELEMETRY: "0", CODEGRAPH_NO_DAEMON: "1", CODEGRAPH_NO_WATCH: "1",
      CODEGRAPH_NO_UPDATE_CHECK: "1", XDG_CACHE_HOME: home, XDG_CONFIG_HOME: home });
  }
  for (const [slot, root] of roots.entries()) {
    if (!peers || slot === 0) {
      readers.push(require(path.join(root, "sdk/node")).openSync(cwd));
    } else {
      const work = path.join(dir, "peer" + slot);
      fs.mkdirSync(work);
      fs.writeFileSync(path.join(work, "routes.ts"), source);
      execFileSync(process.execPath, [path.join(root, "dist/bin/codegraph.js"),
        "init", "--local-only", "-y", "."], { cwd: work, timeout: 30000 });
      verify(work, true);
      const { CodeGraph } = require(path.join(root, "dist/index.js"));
      readers.push(CodeGraph.openSync(work, { readOnly: true, repairGitignore: false }));
    }
  }
  const names = readers.map(reader => {
    const nodes = reader.getNodesByKind("function");
    const ids = new Map(nodes.map(n => [n.name, n.id]));
    assert.equal(nodes.length, functions.size);
    assert.deepEqual([...ids.keys()].sort(), [...functions.keys()].sort());
    return ids;
  });
  const sparse = process.env.BG_PATH_SPARSE === "1";
  const count = idsOnly || searchOnly ? functions.size * 2 : sparse ? 128 : 20, rounds = sparse ? 24 : 12;
  emit({ builds, node: process.version, os: process.platform, arch: process.arch,
    input: hash(source), width, count, rounds, profile, sparse, idsOnly, searchOnly, neighbors });
  function measure(label, invoke, expected) {
    for (let round = -2; round < rounds; round++) {
      const order = peers ? [[0,1,2],[2,1,0],[1,2,0],[0,2,1],[2,0,1],[1,0,2]][(round+6)%6]
        : round % 2 ? [1, 0] : [0, 1];
      for (const slot of order) {
        const times = [], results = [];
        const cpu = process.cpuUsage();
        for (let j = 0; j < count; j++) {
          const begin = process.hrtime.bigint();
          const result = invoke(slot, j);
          times.push(Number(process.hrtime.bigint() - begin));
          results.push(result);
        }
        const { user, system } = process.cpuUsage(cpu);
        results.forEach((result, j) => assert.deepEqual(result, expected(slot, j)));
        if (round >= 0) emit({ label, round, slot, times_ns: times, cpu_us: user + system });
      }
    }
  }
  if (neighbors) {
    assert.ok(!sparse);
    for (const [label, op, start, depth] of [
      ["chain", "getCallees", "a", 3], ["direct", "getCallers", "finish", 1],
      ["tree", "getCallees", "tree", 2], ["out", "getCallees", "entry", 3],
      ["in", "getCallers", "finish", 3],
    ]) {
      const incoming = op === "getCallers";
      const wanted = new Set([start]);
      for (let d = 0; d < depth; d++) {
        const before = new Set(wanted);
        for (const [src, calls] of functions) for (const dst of calls) {
          if (before.has(incoming ? dst : src)) wanted.add(incoming ? src : dst);
        }
      }
      wanted.delete(start);
      const invoke = slot => readers[slot][op](names[slot].get(start), depth);
      scans = rows = fullRows = 0;
      const pages = readers.map((_, slot) => invoke(slot));
      for (const [slot, page] of pages.entries()) {
        if (!peers) assert.deepEqual(page, pages[0]);
        const byId = new Map([...names[slot]].map(([name, id]) => [id, name]));
        assert.deepEqual(page.map(s => s.node.name).sort(), [...wanted].sort());
        const route = page.map(({ node, edge }) => {
          const a = byId.get(edge.source), b = byId.get(edge.target);
          assert.ok(functions.get(a).includes(b));
          assert.equal(node.id, incoming ? edge.source : edge.target);
          assert.equal(node.name, byId.get(node.id));
          assert.equal(node.filePath, "routes.ts");
          assert.equal(node.startLine, [...functions.keys()].indexOf(node.name) + 1);
          assert.equal(edge.kind, "calls");
          assert.equal(edge.line, [...functions.keys()].indexOf(a) + 1);
          return [node.name, a, b, edge.line];
        });
        // Pins may differ in order, predecessor or metadata: descriptive only.
        emit({ workload: label, slot, route });
      }
      if (profile) emit({ label, scans, rows, fullRows, returned: wanted.size });
      else measure(label, invoke, slot => pages[slot]);
    }
  } else if (searchOnly) {
    const all = [...functions.keys()];
    for (const [label, queries] of [
      ["exact", ["entry"]], ["alternate", ["entry", "finish"]],
      ["absent", ["missing"]], ["prefix", ["left"]], ["rotate", ["left", "right"]],
    ]) {
      const expected = readers.map((reader, slot) => {
        const pages = queries.map(q => reader.searchNodes(q, { limit: width }));
        const sites = pages.map((page, i) => {
          const targets = all.filter(n => n.startsWith(queries[i]));
          assert.deepEqual(page.map(h => h.node.name), targets);
          return page.map(({ node, score }, rank) => {
            assert.equal(node.id, names[slot].get(targets[rank]));
            assert.ok(Number.isFinite(score));
            if (slot === 0) assert.equal(score, targets.length - rank);
            return [node.name, node.kind, node.filePath, node.startLine];
          });
        });
        emit({ workload: label, slot, queries, sites });
        return pages;
      });
      // Validate every complete page against the engine's own warm page;
      // ranking scores have incompatible scales across implementations.
      measure(label, (slot, j) => readers[slot].searchNodes(queries[j % queries.length], { limit: width }),
        (slot, j) => expected[slot][j % queries.length]);
    }
  } else if (idsOnly) {
    // Warm ID lookups on the same fully checked graph, not traversal times.
    const all = [...functions.keys()];
    for (const label of ["hot", "sweep", "batch"]) {
      const keys = label === "hot" ? ["entry"] : all;
      const records = readers.map((reader, slot) => {
        const byName = new Map(reader.getNodesByKind("function").map(node => [node.name, node]));
        const expected = keys.map(name => byName.get(name));
        const sites = expected.map(n => [n.name, n.kind, n.filePath, n.startLine]);
        assert.deepEqual(sites, keys.map(k => [k, "function", "routes.ts", all.indexOf(k) + 1]));
        emit({ workload: label, slot, sites });
        return expected;
      });
      if (label === "batch") {
        const ids = records.map(nodes => nodes.map(n => n.id));
        const maps = records.map(nodes => new Map(nodes.map(n => [n.id, n])));
        for (const [slot, reader] of readers.entries()) {
          assert.deepEqual(reader.getNodesByIds([]), new Map());
          assert.deepEqual(reader.getNodesByIds([...ids[slot], "missing", ids[slot][0]]), maps[slot]);
        }
        measure(label, slot => readers[slot].getNodesByIds(ids[slot]), slot => maps[slot]);
        continue;
      }
      const expected = (slot, j) => records[slot][j % keys.length];
      measure(label, (slot, j) => readers[slot].getNode(expected(slot, j).id), expected);
    }
  } else for (const [label, start, end, size] of [
    ["one", "a", "b", 2], ["chain", "a", "d", 4], ["fan", "entry", "finish", 4],
    ["cycle", "entry", "isolated", 0], ["near", "entry", "left0", 2],
  ]) {
    if (sparse && label !== "one" && label !== "chain") continue;
    const args = names.map(ids => [ids.get(start), ids.get(end), ["calls"]]);
    scans = rows = 0;
    const routes = readers.map((reader, i) => reader.findPath(...args[i]));
    const projection = steps => steps?.map(s => [s.node.name, s.node.filePath,
      s.node.startLine, s.edge?.kind, s.edge?.line]);
    for (const [i, route] of routes.entries()) {
      if (!peers) assert.deepEqual(route, routes[0]);
      else assert.deepEqual(projection(route), projection(routes[0]));
      assert.equal(route?.length ?? 0, size);
      if (route) {
        assert.equal(route[0].node.name, start);
        assert.equal(route.at(-1).node.name, end);
        for (let j = 1; j < route.length; j++) {
          const { node, edge } = route[j], prev = route[j - 1].node;
          assert.ok(functions.get(prev.name).includes(node.name));
          assert.deepEqual([edge.source, edge.target, edge.kind], [prev.id, node.id, "calls"]);
        }
      }
      emit({ route: projection(route) ?? null, workload: label, slot: i });
    }
    if (profile) {
      assert.ok(scans > 0 && rows > 0);
      emit({ label, scans, rows, returned: size });
      continue;
    }
    measure(label, slot => readers[slot].findPath(...args[slot]), slot => routes[slot]);
  }
  assert.deepEqual(roots.map(identity), builds);
  emit({ verified: true });
} finally {
  for (const g of readers) g.close();
  fs.rmSync(dir, { recursive: true, force: true });
}
