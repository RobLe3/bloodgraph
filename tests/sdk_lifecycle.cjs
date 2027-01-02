"use strict";

// Run with Node 24 after make all. Use only a temporary Bloodgraph index.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { DatabaseSync } = require("node:sqlite");
const Graph = require("../sdk/node");

const cli = path.resolve(__dirname, "../dist", process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const scratch = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "bg-sdk-life-")));
const parent = path.join(scratch, "parent");
const work = path.join(parent, "work");
const index = path.join(work, ".bloodgraph");
const query = "readerProbe";
const readOnly = { readOnly: true };

function run(...args) {
  const env = { HOME: scratch, TMPDIR: scratch, PATH: path.dirname(process.execPath) };
  return JSON.parse(execFileSync(cli, [...args, "--json"], { cwd: work, env, encoding: "utf8", timeout: 30000 }));
}

function write(file, name) {
  fs.writeFileSync(path.join(work, file), `export function ${name}() { return 1; }\n`);
}

function checkSearch(graph) {
  const expected = run("query", query);
  const hits = graph.searchNodes(query, { limit: 64 });
  assert.ok(Array.isArray(hits), "search must remain synchronous");
  assert.deepEqual(hits.map(h => [h.node.id, h.node.filePath, h.node.startLine, h.score]),
    expected.map((h, i) => [h.id, h.path, h.first, expected.length - i]));
  assert.deepEqual(graph.searchNodes(query, { limit: 1 }), hits.slice(0, 1));
  assert.deepEqual(graph.searchNodes(query, { limit: 0 }), []);
  return hits;
}

async function checkWriter(graph, id) {
  const writer = new DatabaseSync(path.join(index, "index.sqlite"));
  try {
    assert.equal(writer.prepare("PRAGMA journal_mode").get().journal_mode, "wal");
    const format = writer.prepare("PRAGMA user_version").get().user_version;
    writer.exec(`BEGIN IMMEDIATE; PRAGMA user_version=${format + 1}`);
    // Both an existing session and a new connection see the last committed version.
    const second = await Graph.open(work, readOnly);
    try {
      assert.equal(second.getNode(id).name, query);
      assert.equal(graph.getNode(id).name, query);
    } finally {
      second.close();
    }
    writer.exec("COMMIT");
    assert.throws(() => graph.getNode(id), /unsupported index version/);
    assert.throws(() => graph.searchNodes(query), /unsupported index version/);
    assert.throws(() => Graph.openSync(work, readOnly), /unsupported index version/);
    await assert.rejects(Graph.open(work, readOnly), /unsupported index version/);
    writer.exec(`PRAGMA user_version=${format}`);
    // A missing owner returns no row, not a row with an empty value.
    // Repeated exceptions must leave the same reader ready to recover.
    const { owner } = writer.prepare("SELECT owner FROM project_identity WHERE slot=1").get();
    writer.exec("BEGIN IMMEDIATE; DELETE FROM project_identity");
    assert.equal(graph.getNode(id).name, query);
    writer.exec("COMMIT");
    assert.throws(() => graph.getNode(id), /workspace mismatch/);
    assert.throws(() => graph.searchNodes(query), /workspace mismatch/);
    assert.throws(() => graph.getNodesByIds([]), /workspace mismatch/);
    assert.throws(() => graph.getNodesByIds([id]), /workspace mismatch/);
    writer.prepare("INSERT INTO project_identity(slot, owner) VALUES(1, ?)").run(owner);
    // Keep the ID unchanged. A row cache must ignore uncommitted data
    // and invalidate the same key on each external commit.
    const readName = () => graph.getNodesByIds([id]).get(id).name;
    assert.equal(readName(), query);
    const change = writer.prepare("UPDATE symbols SET name=? WHERE id=?");
    writer.exec("BEGIN IMMEDIATE");
    change.run("changedInPlace", id);
    assert.equal(readName(), query);
    writer.exec("COMMIT");
    assert.equal(readName(), "changedInPlace");
    change.run(query, id);
    assert.equal(readName(), query);
    const recovered = Graph.openSync(work, readOnly);
    try {
      assert.equal(recovered.getNode(id).name, query);
      assert.equal(graph.getNode(id).name, query);
    } finally {
      recovered.close();
    }
  } finally {
    writer.close();
  }
}

async function main() {
  fs.mkdirSync(work, { recursive: true });
  write("a.ts", query);
  write("b.ts", query);
  assert.equal(run("index").incomplete, 0);
  const graph = Graph.openSync(work, readOnly);
  try {
    const original = checkSearch(graph);
    assert.equal(original.length, 2);
    const retired = original[0].node;
    const survivor = original[1].node;
    const ids = Object.freeze([survivor.id, "missing", retired.id, survivor.id]);
    assert.deepEqual(graph.getNodesByIds([]), new Map());
    const batch = graph.getNodesByIds(ids);
    assert.deepEqual([...batch], [[survivor.id, survivor], [retired.id, retired]]);
    batch.get(retired.id).name = "modified";
    const repeated = graph.getNodesByIds(ids);
    assert.equal(repeated.get(retired.id).name, query);
    repeated.get(retired.id).name = "mutatedAgain";
    assert.equal(graph.getNodesByIds([retired.id]).get(retired.id).name, query);
    assert.throws(() => graph.getNodesByIds("wrong"), TypeError);
    assert.throws(() => graph.getNodesByIds([retired.id, null]), TypeError);
    const missing = Array.from({length: 1100}, (_, i) => "missing:" + i);
    assert.deepEqual([...graph.getNodesByIds([retired.id, ...missing, survivor.id, retired.id])],
      [[retired.id, retired], [survivor.id, survivor]]);
    await checkWriter(graph, retired.id);
    // Refill the cache after owner/format restoration. Editing the
    // provider must invalidate that positive even with identical keys.
    assert.deepEqual([...graph.getNodesByIds(ids)], [[survivor.id, survivor], [retired.id, retired]]);
    assert.deepEqual([...graph.getNodesByIds([retired.id, survivor.id])],
      [[retired.id, retired], [survivor.id, survivor]]);
    write(retired.filePath, "retiredMarker");
    assert.equal(run("sync").changed, 1);
    assert.equal(graph.getNode(retired.id), null);
    assert.deepEqual([...graph.getNodesByIds(ids)], [[survivor.id, survivor]]);
    const current = checkSearch(graph);
    assert.deepEqual(current.map(h => h.node.id), [original[1].node.id]);
    assert.equal(graph.searchNodes("retiredMarker")[0].node.filePath, retired.filePath);
    write("c.ts", query);
    assert.equal(run("sync").changed, 1);
    assert.deepEqual(checkSearch(graph).map(h => h.node.filePath).sort(), [original[1].node.filePath, "c.ts"].sort());

    // Swap the whole directory, never just a database with live WAL sidecars.
    if (process.platform !== "win32") {
      // All three inode checks still match when an ancestor becomes a
      // symlink to the original tree. A live reader must refuse that path.
      const relocated = path.join(scratch, "original-parent");
      fs.renameSync(parent, relocated);
      fs.symlinkSync(relocated, parent, "dir");
      try {
        assert.throws(() => graph.getNode(survivor.id), /unsafe project/);
        assert.throws(() => graph.getNodesByIds(ids), /unsafe project/);
        assert.throws(() => graph.searchNodes(query), /unsafe project/);
      } finally {
        fs.unlinkSync(parent);
        fs.renameSync(relocated, parent);
      }
      assert.equal(checkSearch(graph).length, 2);

      // Reusing the same database is not proof of workspace ownership.
      const moved = path.join(scratch, "original-root");
      fs.renameSync(work, moved);
      fs.mkdirSync(work);
      fs.renameSync(path.join(moved, ".bloodgraph"), index);
      try {
        assert.throws(() => graph.getNode(retired.id), /workspace replaced/);
        assert.throws(() => graph.getNodesByIds([survivor.id]), /workspace replaced/);
        assert.throws(() => graph.searchNodes(query), /workspace replaced/);
      } finally {
        fs.renameSync(index, path.join(moved, ".bloodgraph"));
        fs.rmdirSync(work);
        fs.renameSync(moved, work);
      }
      assert.equal(checkSearch(graph).length, 2);
      fs.renameSync(index, path.join(scratch, "detached"));
      write("fresh.ts", "replacementMarker");
      assert.equal(run("index").incomplete, 0);
      assert.throws(() => graph.getNode(current[0].node.id), /index replaced/);
      assert.throws(() => graph.searchNodes(query), /index replaced/);
      const replacement = await Graph.open(work, readOnly);
      try {
        assert.equal(replacement.searchNodes("replacementMarker")[0].node.filePath, "fresh.ts");
      } finally {
        replacement.close();
      }
    }
  } finally {
    graph.close();
    assert.throws(() => graph.getNodesByIds([]), /closed/);
  }
  assert.throws(() => graph.searchNodes(query), /closed/);
  assert.equal(fs.existsSync(path.join(work, ".codegraph")), false);
  console.log("SDK lifecycle checks passed");
}

main().finally(() => fs.rmSync(scratch, { recursive: true, force: true }));
