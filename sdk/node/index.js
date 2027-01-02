"use strict";

// Optional embedding adapter. The Blood CLI and MCP server do not load Node.
const fs = require("node:fs");
const { createHash } = require("node:crypto");
const path = require("node:path");
const { execFile, execFileSync } = require("node:child_process");
const exec = require("node:util").promisify(execFile);
const { DatabaseSync } = require("node:sqlite");

const executable = path.resolve(__dirname, "../../dist",
  process.platform === "win32" ? "bloodgraph.exe" : "bloodgraph");
const format = 148;
const fields = `s.id,s.kind,s.name,s.q AS qualifiedName,s.path AS filePath,
  f.lang AS language,s.start AS startLine,s.end AS endLine,s.col AS startColumn,
  s.end_col AS endColumn,s.sig AS signature,s.exported AS isExported`;
const tables = "symbols s JOIN files f ON f.path=s.path";
const order = " ORDER BY s.path,s.start,s.id";
const containers = new Set(["class", "interface", "struct", "union", "trait", "protocol", "module", "enum", "namespace"]);
const callKinds = "'calls','callback_calls','references','imports','instantiates','navigates'";

function options(value, allowed) {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw TypeError("expected options");
  for (const key of Object.keys(value)) {
    if (!allowed.includes(key)) throw TypeError("unsupported option: " + key);
  }
}

function integer(n, max) {
  if (!Number.isSafeInteger(n) || n < 0 || n > max) throw RangeError("integer outside supported range");
  return n;
}

// Opt in only for a trusted, locally built SDK. Never load a helper
// from the queried workspace or bypass Node's permission model.
const sameWorkspace = process.platform === "darwin" && !process.permission &&
  process.env.BLOODGRAPH_SDK_MACOS === "1"
  ? require("./dist/workspace.node").same : undefined;

// Save paths once, not stat results. A different root can have the same
// canonical path and even inherit the original, still-open SQLite file.
function readerIdentity(root) {
  const dir = path.join(root, ".bloodgraph");
  const file = path.join(dir, "index.sqlite");
  const sides = ["-wal", "-shm", "-journal"].map(suffix => file + suffix);
  // The root was already canonicalized at open. On macOS an absolute
  // canonical path stays symlink-free iff every component is an ordinary
  // directory. Save the component names, never the results of checking them.
  // Check outermost first; the workspace itself is checked just below.
  const parents = [];
  if (process.platform === "darwin") {
    for (let dir = path.dirname(root); dir !== "/"; dir = path.dirname(dir)) parents.push(dir);
    parents.reverse();
  }
  function check(expected) {
    let workspace;
    // Open always uses the full walk. On later reads the kernel must
    // prove both the entire path and the exact device/inode again.
    // On any miss use the original checks, including their errors.
    if (expected && sameWorkspace?.(root, expected.dev, expected.ino)) {
      workspace = expected;
    } else if (process.platform === "darwin") {
      for (const dir of parents) {
        if (!fs.lstatSync(dir).isDirectory()) throw Error("unsafe project or index directory");
      }
    } else if (fs.realpathSync(root) !== root) {
      throw Error("unsafe project or index directory");
    }
    workspace ??= fs.lstatSync(root, { bigint: true });
    const folder = fs.lstatSync(dir, { bigint: true });
    if (!workspace.isDirectory() || !folder.isDirectory()) throw Error("unsafe project or index directory");
    for (const side of sides) {
      if (fs.lstatSync(side, { throwIfNoEntry: false })?.isSymbolicLink()) {
        throw Error("refusing linked index sidecar");
      }
    }
    const index = fs.lstatSync(file, { bigint: true });
    if (!index.isFile()) throw Error("expected a regular index");
    return { workspace, folder, index };
  }
  const initial = check();
  const same = (a, b) => a.dev === b.dev && a.ino === b.ino;
  const key = process.platform === "win32" ? "path:" + root.replaceAll("\\", "/")
    : "unix:" + initial.workspace.dev + ":" + initial.workspace.ino;
  const owner = createHash("sha256").update(key).digest("hex");
  return () => {
    const current = check(initial.workspace);
    if (!same(initial.workspace, current.workspace)) throw Error("workspace replaced; reopen");
    if (!same(initial.folder, current.folder) || !same(initial.index, current.index)) {
      throw Error("index replaced; reopen");
    }
    return owner;
  };
}

// Column order matches fields. Keep the optional signature absent rather
// than deleting a property on every materialized object.
function node(row) {
  if (!row) return null;
  const [id, kind, name, qualifiedName, filePath, language, startLine, endLine,
    startColumn, endColumn, signature, exported] = row;
  const item = { id, kind, name, qualifiedName, filePath, language, startLine,
    endLine, startColumn, endColumn };
  if (signature) item.signature = signature;
  item.isExported = Boolean(exported);
  return item;
}

function edgeOf(row) {
  // #links projects these four fields after the node.
  const source = row.at(-4), target = row.at(-3), relation = row.at(-2), line = row.at(-1);
  const edge = { source, target, kind: relation === "callback_calls" ? "calls" : relation };
  if (line > 0) edge.line = line;
  if (relation === "callback_calls") edge.metadata = { viaCallback: true };
  return edge;
}

class Bloodgraph {
  #db;
  #root;
  #checkIdentity;
  #statements = new Map();
  #ranked = new Map();
  #generation;
  #validatedVersion;
  #batch;
  #batchHint;
  #rankPages = new Map();

  static openSync(projectRoot, opts = {}) {
    options(opts, ["readOnly"]);
    if (opts.readOnly !== undefined && opts.readOnly !== true) throw Error("only readOnly opens supported");
    return new Bloodgraph(projectRoot);
  }

  static async open(projectRoot, opts = {}) {
    return Bloodgraph.openSync(projectRoot, opts);
  }

  static isInitialized(projectRoot) {
    try {
      const session = Bloodgraph.openSync(projectRoot);
      session.close();
      return true;
    } catch (error) {
      if (error.code === "ENOENT") return false;
      throw error;
    }
  }

  constructor(projectRoot) {
    if (typeof projectRoot !== "string" || !projectRoot) throw TypeError("projectRoot required");
    this.#root = fs.realpathSync(projectRoot);
    this.#checkIdentity = readerIdentity(this.#root);
    this.#db = new DatabaseSync(path.join(this.#root, ".bloodgraph", "index.sqlite"), { readOnly: true });
    try {
      // Readers opening a checkpointed WAL can race to recover its shared index.
      // Bound SQLite's busy handler; never open a live index as immutable.
      this.#db.exec("PRAGMA busy_timeout=100; PRAGMA query_only=ON; PRAGMA trusted_schema=OFF");
      this.#read(() => {});
    } catch (error) {
      this.close();
      throw error;
    }
  }

  close() {
    this.#rankPages.clear();
    this.#batch = this.#batchHint = undefined;
    this.#ranked.clear();
    this.#statements.clear();
    this.#db?.close();
    this.#db = undefined;
  }

  // An empty page is not evidence that a symbol is unused. Keep this
  // diagnostic out of the hot path and the existing neighbor arrays.
  getCallCoverage() {
    return this.#read(() => {
      const python = this.#stmt("SELECT 1 FROM files WHERE lang='python' LIMIT 1").get();
      const coverage = {
        exhaustive: false,
        warning: python
          ? "Python calls may be unresolved. An empty caller list does not prove non-use."
          : "Only indexed calls are shown. An empty caller list does not prove non-use.",
      };
      if (python && !this.#stmt("SELECT 1 FROM sqlite_schema WHERE name='imported_snapshot'").get()) {
        coverage.unresolvedPythonImportCalls =
          this.#stmt("SELECT unresolved FROM python_coverage WHERE slot=1").get().unresolved;
      }
      return coverage;
    });
  }

  getProjectRoot() { return this.#root; }

  #stmt(sql, arrays = false) {
    let stmt = this.#statements.get(sql);
    if (!stmt) {
      stmt = this.#db.prepare(sql);
      if (arrays) stmt.setReturnArrays(true);
      this.#statements.set(sql, stmt);
    }
    return stmt;
  }

  #read(fn) {
    if (!this.#db) throw Error("graph is closed");
    const owner = this.#checkIdentity();
    // Keep transaction boundaries and identity checks on every read.
    // These scalar queries need no column names or result objects.
    this.#stmt("BEGIN").get();
    try {
      if (this.#stmt("PRAGMA user_version", true).get()[0] !== format) {
        throw Error("unsupported index version; check the build and run sync");
      }
      if (this.#stmt("SELECT owner FROM project_identity WHERE slot=1", true).get()?.[0] !== owner) {
        throw Error("workspace mismatch; restore the original index or use a clean copy");
      }
      const version = this.#stmt("PRAGMA data_version", true).get()[0];
      if (this.#validatedVersion !== version) {
        this.#rankPages.clear();
        this.#batch = this.#batchHint = undefined;
        // Check the reader's projections in the pinned snapshot before
        // exposing a new reader or reusing one after an external commit.
        // LIMIT 0 checks the table shape without loading any graph rows.
        this.#stmt(`SELECT ${fields},f.hash,f.error FROM ${tables} LIMIT 0`).get();
        this.#stmt("SELECT path,src,dst,kind,line,derived FROM edges LIMIT 0").get();
        this.#stmt("SELECT rowid,name,q FROM terms WHERE terms MATCH ? LIMIT 0").get("probe");
        this.#validatedVersion = version;
      }
      return fn(version);
    } finally {
      this.#stmt("ROLLBACK").get();
    }
  }

  #lookup(id) {
    const stmt = this.#stmt(`SELECT ${fields} FROM ${tables} WHERE s.id=?`, true);
    return node(stmt.get(id));
  }

  getNode(id) { return this.#read(() => this.#lookup(id)); }

  #rowsByIds(ids) {
    const stmt = this.#stmt(`SELECT ${fields} FROM json_each(?) j
      CROSS JOIN symbols s ON s.id=j.value CROSS JOIN files f ON f.path=s.path
      ORDER BY j.key`, true);
    return stmt.all(JSON.stringify(ids));
  }

  getNodesByIds(ids) {
    if (!Array.isArray(ids)) throw TypeError("expected an array of node IDs");
    const keys = [...new Set(ids)];
    if (keys.some(id => typeof id !== "string")) throw TypeError("expected string node IDs");
    return this.#read(() => {
      const result = new Map();
      // One committed snapshot, including across chunk boundaries. No
      // mutable nodes or negative results are shared with later calls.
      // Bound the retained page to 128 rows and 65,536 text code units.
      const small = keys.length > 0 && keys.length <= 128;
      const cache = this.#batch;
      const missing = small && cache ? keys.filter(id => !cache.has(id)) : keys;
      // Do not pay for a second map or retain a page on one-pass sweeps.
      // A repeated endpoint justifies admission, never an answer.
      if (small && (missing.length < keys.length || keys.includes(this.#batchHint))) {
        if (!missing.length) {
          for (const id of keys) result.set(id, node(cache.get(id)));
          return result;
        }
        // Keep only successful raw rows from the last small batch.
        // Recreate public nodes on every call, including cache hits.
        const rows = new Map();
        for (const row of this.#rowsByIds(missing)) rows.set(row[0], row);
        let size = 0;
        for (const id of keys) {
          const row = rows.get(id) ?? cache?.get(id);
          if (!row) continue;
          result.set(id, node(row));
          rows.set(id, row);
          for (const v of row) if (typeof v === "string") size += v.length;
        }
        this.#batchHint = undefined;
        this.#batch = size <= 65536 ? rows : undefined;
        return result;
      }
      let last;
      for (let i = 0; i < keys.length; i += 512) {
        const chunk = keys.length <= 512 ? keys : keys.slice(i, i + 512);
        for (const row of this.#rowsByIds(chunk)) {
          const item = node(row);
          result.set(item.id, item);
          last = item.id;
        }
      }
      if (small) {
        this.#batch = undefined;
        this.#batchHint = last?.length <= 256 ? last : undefined;
      }
      return result;
    });
  }

  #select(condition, ...params) {
    return this.#read(() => this.#stmt(
      `SELECT ${fields} FROM ${tables} WHERE ${condition}${order}`, true).all(...params).map(node));
  }

  getNodesByName(name) { return this.#select("s.name=? COLLATE NOCASE AND s.name=?", name, name); }
  getNodesByKind(kind) { return this.#select("s.kind=?", kind); }
  getNodesInFile(file) { return this.#select("s.path=?", file); }

  #cli(args, project, asynchronous = false) {
    // No shell and no PATH or current-project lookup for the executable.
    // Reject a concurrent commit rather than joining two index generations.
    const start = this.#read(version => version);
    const opts = {
      cwd: this.#root, encoding: "utf8", timeout: 30000, maxBuffer: 32 * 1024 * 1024,
      stdio: ["ignore", "pipe", "pipe"],
    };
    const finish = output => this.#read(version => {
      if (version !== start) throw Error("index changed; retry");
      return project(output, start);
    });
    // Upstream source and context APIs are asynchronous; ranking is synchronous.
    if (asynchronous) return exec(executable, args, opts).then(({stdout}) => finish(stdout));
    return finish(execFileSync(executable, args, opts));
  }

  #hydrate(hits, limit, repeated = false) {
    if (!hits.length || !limit) return [];
    const selected = limit < hits.length ? hits.slice(0, limit) : hits;
    // Only reuse a prefix of this exact Blood ranking, never a page
    // selected by spelling alone. The read transaction checks the
    // generation before we get here. Node objects remain caller-owned.
    const page = selected.length >= 8 ? this.#rankPages.get(hits) : undefined;
    const reuse = page && page.rows.length >= selected.length;
    let rows;
    if (reuse) {
      rows = page.rows;
    } else if (selected.length >= 8) {
      rows = this.#rowsByIds(selected.map(h => h.id));
      if (rows.length !== selected.length) throw Error("index changed; retry");
    }
    const result = selected.map(({ id, path, first }, rank) => {
      const item = rows ? node(rows[rank]) : this.#lookup(id);
      if (!item || item.id !== id || item.filePath !== path || item.startLine !== first) {
        throw Error("index changed; retry");
      }
      return { node: item, score: hits.length - rank };
    });
    if (rows && repeated && !reuse) {
      this.#savePage(hits, rows);
    }
    return result;
  }

  #savePage(hits, rows) {
    // All rankings share one budget. Reuse the already validated strings
    // from the ranking instead of retaining SQLite's second copies.
    let size = 0;
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i];
      row[0] = hits[i].id;
      row[4] = hits[i].path;
      for (const value of row) if (typeof value === "string") size += value.length;
    }
    if (size > 65536) return;
    const pages = this.#rankPages;
    if (rows.length === 64) {
      pages.clear();
    } else {
      pages.delete(hits);
      // At least eight rows per entry. Recount at most eight entries
      // on admission, never on a read hit. Evict oldest pages first.
      let count = rows.length, units = size;
      for (const page of pages.values()) {
        count += page.rows.length;
        units += page.size;
      }
      for (const [key, page] of pages) {
        if (count <= 64 && units <= 65536) break;
        pages.delete(key);
        count -= page.rows.length;
        units -= page.size;
      }
    }
    pages.set(hits, { rows, size });
  }

  #generationRanks(version) {
    if (version !== this.#generation) {
      this.#ranked.clear();
      this.#generation = version;
    }
    return this.#ranked;
  }

  searchNodes(query, opts = {}) {
    options(opts, ["limit"]);
    if (typeof query !== "string") throw TypeError("expected a search string");
    const limit = integer(opts.limit ?? 20, 64);
    const local = this.#read(version => {
      const previous = this.#generationRanks(version).get(query);
      if (previous) return this.#hydrate(previous, limit, true);

      // Match the native query candidate union, not just an exact name.
      // Only a single ASCII token has this unambiguous FTS translation.
      if (!/^[a-zA-Z0-9_]{1,4096}$/.test(query)) return;
      // Drive indexed row lookups from the stream. Stop at the second
      // distinct symbol even if a broad prefix has thousands of FTS hits.
      const candidates = this.#stmt(`WITH candidates(r) AS (
          SELECT rowid FROM symbols WHERE name=? COLLATE NOCASE
          UNION ALL SELECT rowid FROM symbols WHERE q=?
          UNION ALL SELECT rowid FROM terms WHERE terms MATCH ?)
        SELECT DISTINCT s.id,s.path,s.start AS first
        FROM candidates c CROSS JOIN symbols s ON s.rowid=c.r
        WHERE s.kind NOT IN ('file','import','export','module') LIMIT 2`).all(query, query, `"${query}"*`);
      if (candidates.length < 2) return this.#hydrate(candidates, limit);
    });
    if (local) return local;

    // Blood owns ordering. Only keep immutable identities from a validated
    // generation; never share returned Node objects, source or context.
    return this.#cli(["query", query, "--json"], (output, version) => {
      const hits = JSON.parse(output).map(({ id, path, first }) => ({ id, path, first }));
      const result = this.#hydrate(hits, limit);
      const ranks = this.#generationRanks(version);
      if (ranks.size >= 64) {
        const oldest = ranks.keys().next().value;
        this.#rankPages.delete(ranks.get(oldest));
        ranks.delete(oldest);
      }
      ranks.set(query, hits);
      return result;
    });
  }

  async getCode(id) {
    if (!this.getNode(id)) return null;
    return this.#cli(["node", id, "--json"], output => {
      const hit = JSON.parse(output).find(entry => entry.id === id);
      if (!hit) throw Error("index changed; retry");
      return hit.body;
    }, true);
  }

  async buildContext(input, opts = {}) {
    options(opts, ["maxNodes", "includeCode", "format"]);
    let query = input;
    if (typeof input !== "string") {
      options(input, ["title", "description"]);
      if (typeof input.title !== "string" ||
          (input.description !== undefined && typeof input.description !== "string")) {
        throw TypeError("expected a title and optional description");
      }
      query = input.title + (input.description ? ": " + input.description : "");
    }
    query = query.trim();
    if (!query || query.startsWith("-") || Buffer.byteLength(query) > 4096) {
      throw TypeError("expected a task, not a CLI option");
    }
    const limit = integer(opts.maxNodes === undefined ? 20 : opts.maxNodes, 100);
    if (!limit) throw RangeError("maxNodes must be positive");
    if (opts.includeCode !== undefined && typeof opts.includeCode !== "boolean") {
      throw TypeError("includeCode must be boolean");
    }
    const output = opts.format === undefined ? "markdown" : opts.format;
    if (output !== "markdown" && output !== "json") throw TypeError("unknown context format");
    const args = ["context", query, "--max-nodes", String(limit), "--format", output];
    if (opts.includeCode === false) args.push("--no-code");
    return this.#cli(args, text => text.trimEnd(), true);
  }

  #linkRows(incoming, filter) {
    const from = incoming ? "dst" : "src";
    const to = incoming ? "src" : "dst";
    return this.#stmt(`SELECT ${fields},e.src AS source,e.dst AS target,
      e.kind AS relation,e.line FROM edges e JOIN symbols s ON s.id=e.${to}
      JOIN files f ON f.path=s.path WHERE e.${from}=? AND ${filter}
      ORDER BY e.line,e.src,e.dst,e.kind`, true);
  }

  *#links(id, incoming, filter) {
    for (const row of this.#linkRows(incoming, filter).iterate(id)) {
      yield { node: node(row), edge: edgeOf(row) };
    }
  }

  #neighbors(id, depth, incoming) {
    integer(depth, 64);
    return this.#read(() => {
      const result = [];
      const seen = new Set([id]);
      const filter = `e.kind IN (${callKinds})`;
      const joined = this.#linkRows(incoming, filter);
      let frontier = [id];
      for (let d = 0; d < depth && frontier.length; ++d) {
        const next = [];
        let repeats = 0;
        for (let i = 0; i < frontier.length;) {
          // A converging frontier repeatedly joins the same declarations.
          // Suppress known endpoints in small batches, preserving BFS order.
          const narrow = repeats >= 8 && repeats >= next.length &&
            seen.size <= 512 && typeof id === "string";
          let rows;
          if (narrow) {
            const from = incoming ? "dst" : "src", to = incoming ? "src" : "dst";
            const batch = this.#stmt(`SELECT e.src,e.dst,e.kind,e.line
              FROM json_each(?) j CROSS JOIN edges e ON e.${from}=j.value
              WHERE ${filter} AND e.${to} NOT IN (SELECT value FROM json_each(?))
              ORDER BY j.key,e.line,e.src,e.dst,e.kind`, true);
            rows = batch.iterate(JSON.stringify(frontier.slice(i, i + 8)), JSON.stringify([...seen]));
            i += 8;
          } else {
            rows = joined.iterate(frontier[i++]);
          }
          for (const row of rows) {
            const key = narrow ? row[incoming ? 0 : 1] : row[0];
            if (seen.has(key)) {
              repeats++;
              continue;
            }
            // Only a symbol with a visible file in this snapshot can enter
            // the next frontier. The first admissible edge wins within a batch.
            const item = narrow ? this.#lookup(key) : node(row);
            if (!item) continue;
            result.push({ node: item, edge: edgeOf(row) });
            seen.add(key);
            next.push(key);
          }
        }
        frontier = next;
      }
      return result;
    });
  }

  findPath(from, to, edgeKinds = []) {
    if (!Array.isArray(edgeKinds) || edgeKinds.some(k => typeof k !== "string")) {
      throw TypeError("expected an array of edge kinds");
    }
    const allowed = new Set(edgeKinds);
    return this.#read(() => {
      const first = this.#lookup(from);
      if (!first) return null;
      if (from === to) return [{ node: first, edge: null }];
      const last = this.#lookup(to);
      if (!last) return null;
      // Preserve endpoint visibility and ordering, but avoid decoding every
      // declaration in a dense frontier. Hydrate only the selected path.
      const links = this.#stmt(`SELECT e.src,e.dst,e.kind,e.line FROM edges e
        JOIN symbols s ON s.id=e.dst JOIN files f ON f.path=s.path
        WHERE e.src=? ORDER BY e.line,e.src,e.dst,e.kind`, true);
      const path = new Map([[from, null]]);
      const queue = [from];
      for (const id of queue) {
        for (const row of links.iterate(id)) {
          const next = row[1];
          if (path.has(next)) continue;
          const edge = edgeOf(row);
          if (allowed.size && !allowed.has(edge.kind)) continue;
          // BFS fixes the predecessor at first discovery, not on dequeue.
          if (next === to) {
            const steps = [{ node: last, edge }];
            for (let prev = path.get(id); prev; prev = path.get(prev.source)) {
              steps.push({ node: this.#lookup(prev.target), edge: prev });
            }
            steps.push({ node: first, edge: null });
            return steps.reverse();
          }
          path.set(next, edge);
          queue.push(next);
        }
      }
      return null;
    });
  }

  getImpactRadius(id, depth = 3, opts = {}) {
    integer(depth, 64);
    options(opts, ["maxNodes", "maxEdges"]);
    const maxNodes = Math.max(1, integer(opts.maxNodes ?? 10000, Number.MAX_SAFE_INTEGER));
    const maxEdges = integer(opts.maxEdges ?? 50000, Number.MAX_SAFE_INTEGER);
    return this.#read(() => {
      const root = this.#lookup(id);
      const nodes = new Map();
      const edges = [];
      if (!root) return { nodes, edges, roots: [] };
      nodes.set(id, root);
      const expanded = new Set();
      let frontier = [root];
      let truncated;
      for (let d = 0; d < depth && frontier.length; ++d) {
        const next = [];
        for (const current of frontier) {
          if (expanded.has(current.id)) continue;
          expanded.add(current.id);
          const expand = (incoming, filter, queue) => {
            for (const step of this.#links(current.id, incoming, filter)) {
              if (edges.length >= maxEdges) { truncated = true; break; }
              const present = nodes.has(step.node.id);
              if (!present && nodes.size >= maxNodes) { truncated = true; continue; }
              if (incoming || !present) edges.push(step.edge);
              if (!present) nodes.set(step.node.id, step.node);
              if (!expanded.has(step.node.id)) queue.push(step.node);
            }
          };
          // Contained methods are part of the class. Follow them at zero
          // cost, but never climb from a member to unrelated siblings.
          if (containers.has(current.kind)) expand(false, "e.kind='contains'", frontier);
          expand(true, "e.kind!='contains'", next);
        }
        frontier = next;
      }
      return { nodes, edges, roots: [id], truncated };
    });
  }

  getCallers(id, depth = 1) { return this.#neighbors(id, depth, true); }
  getCallees(id, depth = 1) { return this.#neighbors(id, depth, false); }
}

module.exports = Bloodgraph;
module.exports.Bloodgraph = Bloodgraph;
module.exports.CodeGraph = Bloodgraph;
