"use strict";

// Development diagnostic, not exact-answer scoring. A line may have multiple
// calls and the graph has no call columns. Compare destination multisets, not
// an invented assignment of individual expressions to source coordinates.
// Usage: node benchmarks/workspace_precision.cjs TS_JS SOURCE_DIR ORACLE_JSONL REPLAY_DIR [--with-es5] [--delta] [--methods]
const fs = require("node:fs");
const path = require("node:path");
const { createHash } = require("node:crypto");
const { strict: assert } = require("node:assert");

const sha = data => createHash("sha256").update(data).digest("hex");
const key = JSON.stringify;
const lineKey = (file, line) => key([file, line]);
function jsonLines(bytes) {
  return bytes.toString("utf8").trimEnd().split("\n").map(JSON.parse);
}

function load(ts, base, oracle, replay, library) {
  // Same compiler, public source bytes and paths projection as workspace_calls.
  // Never read tsconfig/plugins from a user's working tree or execute the corpus.
  assert.equal(ts.version, "5.9.3");
  const manifest = fs.readFileSync(path.join(base, "manifest.json"));
  assert.equal(sha(manifest), "e719c6eeb6c66c7099b85ec39aecdff520f2576672c67ee46c510bea4bb52880");
  const snapshot = JSON.parse(manifest).excalidraw;
  const hashes = JSON.parse(fs.readFileSync(path.join(replay, "hashes.json")));
  function artifact(name) {
    const bytes = fs.readFileSync(path.join(replay, name));
    assert.equal(sha(bytes), hashes[name], "changed replay: " + name);
    return bytes;
  }
  const inputs = JSON.parse(artifact("inputs.json"));
  assert.equal(inputs.pin, snapshot.pin);
  const bytes = fs.readFileSync(oracle);
  assert.equal(sha(bytes), inputs.oracle);
  const controls = jsonLines(bytes);
  assert.equal(controls.length, 2);
  const [plain, mapped] = controls;
  assert.equal(plain.pin, snapshot.pin);
  assert.equal(mapped.pin, snapshot.pin);
  assert.equal(plain.enriched, false);
  assert.equal(mapped.enriched, true);
  assert.equal(mapped.selected, plain.selected);
  assert.equal(plain.sites.length, 0);
  assert.ok(mapped.sites.length && Object.keys(mapped.paths).length);
  const root = "/snapshot/";
  const files = new Map();
  for (const [file, hash] of Object.entries(snapshot.files)) {
    const src = fs.readFileSync(path.join(base, "excalidraw", file));
    assert.equal(sha(src), hash);
    files.set(root + file, src.toString("utf8"));
  }
  // Optional second run: pin the declaration library as an explicit root;
  // continue to prohibit ambient lookups and default libraries.
  if (library) files.set("/lib.es5.d.ts", library.toString("utf8"));
  const program = ts.createProgram([...files.keys()], {
    noLib: true, noEmit: true, allowJs: true, types: [], skipLibCheck: true,
    module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler,
    target: ts.ScriptTarget.Latest, jsx: ts.JsxEmit.Preserve, baseUrl: root, paths: mapped.paths,
  }, {
    getSourceFile(name, version) {
      if (files.has(name)) return ts.createSourceFile(name, files.get(name), version, true);
    },
    getDefaultLibFileName: () => "", writeFile() { throw Error("no emit"); },
    getCurrentDirectory: () => root, getCanonicalFileName: f => f,
    useCaseSensitiveFileNames: () => true, getNewLine: () => "\n",
    fileExists: f => files.has(f), readFile: f => files.get(f),
  });
  assert.equal(program.getSourceFiles().length, files.size);
  assert.equal(program.getSyntacticDiagnostics().length, 0);
  const rows = jsonLines(artifact("add.jsonl"));
  return { root, program, mapped, rows, previous: () => jsonLines(artifact("source.jsonl")), evidence: { ...inputs, source: hashes["source.jsonl"], calls: hashes["add.jsonl"] } };
}

function location(node) {
  const pos = node.getSourceFile().getLineAndCharacterOfPosition(node.getStart());
  return [pos.line + 1, pos.character];
}

// Confirm a statically selected class body, not the implementation a
// runtime receiver will dispatch to. Do not equate an interface signature,
// a function-valued property, or a union of methods with a unique body.
function declaredMethod(ts, checker, call, selected, root) {
  const expr = call.expression;
  if (!ts.isPropertyAccessExpression(expr) || !ts.isIdentifier(expr.name) ||
      !selected || !ts.isMethodDeclaration(selected)) return;
  const receiver = checker.getTypeAtLocation(expr.expression);
  if (receiver.flags & (ts.TypeFlags.Any | ts.TypeFlags.Unknown |
      ts.TypeFlags.Union | ts.TypeFlags.Intersection)) return;
  const defs = checker.getSymbolAtLocation(expr.name)?.declarations ?? [];
  if (!defs.includes(selected) || !ts.isClassDeclaration(selected.parent) ||
      !defs.every(d => ts.isMethodDeclaration(d) && d.parent === selected.parent &&
          ts.isIdentifier(d.name) && d.name.text === expr.name.text)) return;
  const bodies = defs.filter(d => d.body);
  if (bodies.length !== 1) return;
  const [body] = bodies;
  const file = body.getSourceFile().fileName;
  if (!file.startsWith(root)) return;
  return { kind: "declared-method", signature: location(selected),
    target: [file.slice(root.length), body.name.text, ...location(body), "method", null] };
}

// Weaker diagnostic only: a selected class field or constant can be located
// even when its callable signature is not proof of the runtime body.
function callableBinding(ts, checker, call, root) {
  const expr = call.expression;
  const signature = checker.getResolvedSignature(call)?.declaration;
  if (!signature) return;
  let symbol;
  if (ts.isIdentifier(expr)) {
    symbol = checker.getSymbolAtLocation(expr);
    if (symbol && (symbol.flags & ts.SymbolFlags.Alias)) {
      const imports = symbol.declarations ?? [];
      if (imports.length !== 1 || !ts.isImportSpecifier(imports[0]) ||
          imports[0].isTypeOnly || imports[0].parent.parent.isTypeOnly) return;
      symbol = checker.getAliasedSymbol(symbol);
    }
  } else if (ts.isPropertyAccessExpression(expr) && ts.isIdentifier(expr.name)) {
    const receiver = checker.getTypeAtLocation(expr.expression);
    if (receiver.flags & (ts.TypeFlags.Any | ts.TypeFlags.Unknown |
        ts.TypeFlags.Union | ts.TypeFlags.Intersection)) return;
    symbol = checker.getSymbolAtLocation(expr.name);
  }
  const defs = symbol?.declarations ?? [];
  if (defs.length !== 1 || !defs[0].name || !ts.isIdentifier(defs[0].name)) return;
  const [d] = defs;
  const file = d.getSourceFile().fileName;
  if (!file.startsWith(root) || !d.initializer) return;
  const init = d.initializer;
  let anchor, kind;
  if (ts.isPropertyDeclaration(d) && ts.isClassDeclaration(d.parent) &&
      ts.isArrowFunction(init) && signature === init) {
    anchor = d;
    kind = "method";
  } else if (ts.isVariableDeclaration(d) && (d.parent.flags & ts.NodeFlags.Const)) {
    if (ts.isArrowFunction(init)) {
      anchor = init;
      kind = "function";
    } else if (ts.isCallExpression(init)) {
      let fn = init.expression;
      while (ts.isParenthesizedExpression(fn)) fn = fn.expression;
      if (!ts.isFunctionExpression(fn) && !ts.isArrowFunction(fn)) return;
      anchor = d.name;
      kind = "constant";
    }
  }
  if (anchor) return [file.slice(root.length), d.name.text, ...location(anchor), kind, null];
}

// Require the selected call signature to belong to the same symbol as
// the identifier. For overloads use the unique implementation, not a header.
// Const arrows expose their implementation as the signature declaration.
function destination(ts, checker, call, root, methods) {
  const callee = call.expression;
  if (!ts.isIdentifier(callee)) {
    const d = checker.getResolvedSignature(call)?.declaration;
    if (ts.isPropertyAccessExpression(callee) && d && ts.isMethodSignature(d) &&
        d.getSourceFile().fileName === "/lib.es5.d.ts" && ts.isInterfaceDeclaration(d.parent)) {
      return { external: d.parent.name.text + "." + d.name.getText(),
        signature: location(d), kind: "library-method" };
    }
    if (methods) {
      const match = declaredMethod(ts, checker, call, d, root);
      if (match) return match;
    }
    return { unresolved: "non-identifier" };
  }
  let symbol = checker.getSymbolAtLocation(callee);
  if (!symbol) return { unresolved: "missing-symbol" };
  if (symbol.flags & ts.SymbolFlags.Alias) {
    const specs = symbol.declarations ?? [];
    if (specs.length !== 1 || !ts.isImportSpecifier(specs[0]) ||
        specs[0].isTypeOnly || specs[0].parent.parent.isTypeOnly) {
      return { unresolved: "unsupported-alias" };
    }
    symbol = checker.getAliasedSymbol(symbol);
  }
  const defs = symbol.declarations ?? [];
  const selected = checker.getResolvedSignature(call)?.declaration;
  if (!selected || !defs.length) return { unresolved: "missing-signature" };
  let anchor, name, kind;
  if (defs.every(ts.isFunctionDeclaration) && defs.includes(selected)) {
    const bodies = defs.filter(d => d.body && d.name);
    if (bodies.length !== 1) return { unresolved: "nonunique-body" };
    const body = bodies[0];
    name = body.name.text;
    anchor = body.getChildren().find(c => c.kind === ts.SyntaxKind.FunctionKeyword);
    kind = selected === body ? "function" : "overload";
  } else if (defs.length === 1 && ts.isVariableDeclaration(defs[0]) &&
      ts.isIdentifier(defs[0].name) && (defs[0].parent.flags & ts.NodeFlags.Const) &&
      defs[0].initializer === selected && ts.isArrowFunction(selected)) {
    name = defs[0].name.text;
    anchor = selected;
    kind = "const-arrow";
  } else {
    return { unresolved: "unsupported-declaration" };
  }
  if (!anchor || !anchor.getSourceFile().fileName.startsWith(root)) return { unresolved: "external" };
  return { kind, target: [anchor.getSourceFile().fileName.slice(root.length),
    name, ...location(anchor), "function", null], signature: location(selected) };
}

function compare(rows, calls) {
  const counts = new Map();
  for (const { target } of calls) {
    if (target) counts.set(key(target), (counts.get(key(target)) ?? 0) + 1);
  }
  const unsupported = [];
  for (const [, target] of rows) {
    const n = counts.get(key(target));
    if (n) counts.set(key(target), n - 1);
    else unsupported.push(target);
  }
  const compilerOnly = [];
  for (const [target, count] of counts) {
    for (let i = 0; i < count; ++i) compilerOnly.push(JSON.parse(target));
  }
  return { unsupported, compilerOnly };
}

// Reserve all old occurrences before evaluating an added destination, even
// when the old and new edges have different callers on the same line.
function splitAdded(rows, previous) {
  const count = new Map(), added = [], retained = [];
  for (const row of previous) count.set(key(row), (count.get(key(row)) ?? 0) + 1);
  for (const row of rows) {
    const k = key(row);
    if (!count.get(k)) added.push(row);
    else {
      count.set(k, count.get(k) - 1);
      retained.push(row);
    }
  }
  assert.equal(retained.length, previous.length, "source-only row disappeared");
  return { added, retained };
}

function main([compiler, base, oracle, replay, ...flags]) {
  const delta = flags.includes("--delta");
  const methods = flags.includes("--methods");
  const mode = flags.includes("--with-es5");
  assert.ok(flags.every(f => f === "--delta" || f === "--methods" || f === "--with-es5"));

  const compilerHash = sha(fs.readFileSync(compiler));
  assert.equal(compilerHash, "3ae902c92cc44dace175c0e69e13a4b0899f6983c6121d76b9ab8dd5795e7675");
  const library = mode && fs.readFileSync(path.join(path.dirname(compiler), "lib.es5.d.ts"));
  if (library) assert.equal(sha(library), "c430d44666289dae81f30fa7b2edebf186ecc91a2d4c71266ea6ae76388792e1");
  const ts = require(path.resolve(compiler));
  const { root, program, mapped, rows, previous, evidence } = load(ts, base, oracle, replay, library);
  const checker = program.getTypeChecker();
  const sites = new Set(mapped.sites.map(key));
  const lines = new Map();
  for (const [file, line] of mapped.sites) {
    lines.set(lineKey(file, line), { file, line, calls: [], observed: [] });
  }
  for (const row of rows) lines.get(lineKey(row[0][0], row[2]))?.observed.push(row);
  let shared = new Map([...lines].filter(([, { observed }]) =>
    new Set(observed.map(([, dst]) => key(dst.slice(0, 3)))).size > 1));
  if (delta) {
    const { added, retained } = splitAdded(rows, previous());
    shared = new Map();
    for (const row of added) {
      const file = row[0][0], line = row[2], k = lineKey(file, line);
      if (!shared.has(k)) shared.set(k, {file, line, calls: [], observed: [], added: []});
      shared.get(k).added.push(row);
    }
    for (const row of retained) shared.get(lineKey(row[0][0], row[2]))?.observed.push(row);
    for (const item of shared.values()) item.observed.push(...item.added);
  }
  assert.ok(shared.size, "no candidate lines");
  for (const file of program.getSourceFiles()) {
    const name = file.fileName.slice(root.length);
    function visit(n) {
      if (ts.isCallExpression(n)) {
        const [line, col] = location(n.expression);
        const item = shared.get(lineKey(name, line));
        if (item) {
          const result = destination(ts, checker, n, root, methods);
          if (methods && result.unresolved) result.bindingOnly = callableBinding(ts, checker, n, root);
          item.calls.push({ col, ...result });
        }
      }
      ts.forEachChild(n, visit);
    }
    visit(file);
  }
  const summary = { compiler: ts.version, compilerHash, es5: library ? sha(library) : null, evidence, positiveLines: lines.size, scope: delta ? "added" : "shared", examinedLines: shared.size, added: 0, unconfirmedAdded: 0,
    observed: 0, distinct: 0, originalPositiveRows: 0, unsupported: 0, compilerOnly: 0,
    unresolved: 0, equalCompleteLines: 0, kinds: {} };
  if (methods) {
    summary.declaredMethods = true;
    summary.bindingOnlyAdded = 0;
  }
  for (const item of shared.values()) {
    const { file, line, observed, calls } = item;
    const diff = compare(observed, calls);
    if (delta) {
      const previousRows = observed.length - item.added.length;
      item.unconfirmedAdded = diff.unsupported.length -
        compare(observed.slice(0, previousRows), calls).unsupported.length;
      if (methods) {
        const bindings = calls.map(c => ({ target: c.target ?? c.bindingOnly }));
        const absent = compare(observed, bindings).unsupported.length -
          compare(observed.slice(0, previousRows), bindings).unsupported.length;
        item.bindingOnlyAdded = item.unconfirmedAdded - absent;
        assert.ok(item.bindingOnlyAdded >= 0);
        summary.bindingOnlyAdded += item.bindingOnlyAdded;
      }
      summary.added += item.added.length;
      summary.unconfirmedAdded += item.unconfirmedAdded;
    }
    const unresolved = calls.filter(c => c.unresolved).length;
    summary.observed += observed.length;
    summary.distinct += new Set(observed.map(r => key(r[1]))).size;
    summary.originalPositiveRows += observed.filter(([, dst]) =>
      sites.has(key([file, line, ...dst.slice(0, 3)]))).length;
    summary.unsupported += diff.unsupported.length;
    summary.compilerOnly += diff.compilerOnly.length;
    summary.unresolved += unresolved;
    if (!unresolved && !diff.unsupported.length && !diff.compilerOnly.length) summary.equalCompleteLines++;
    for (const call of calls) {
      const kind = call.kind ?? call.unresolved;
      summary.kinds[kind] = (summary.kinds[kind] ?? 0) + 1;
    }
    console.log(JSON.stringify({ ...item, ...diff }));
  }
  console.log(JSON.stringify({ summary }));
}

if (require.main === module) main(process.argv.slice(2));
module.exports = { compare, splitAdded, declaredMethod, callableBinding };
