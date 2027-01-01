// Independent compiler oracle. The only visible project files are the frozen
// inputs in memory. Do not execute the projects or resolve host packages.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const [compiler, base, project] = process.argv.slice(2);
const ts = require(compiler);
if (ts.version !== "5.9.3") throw Error("unexpected compiler");
const digest = value => crypto.createHash("sha256").update(value).digest("hex");
const manifest = JSON.parse(fs.readFileSync(path.join(base, "manifest.json")))[project];
const root = "/snapshot/";
const files = new Map();
for (const [file, hash] of Object.entries(manifest.files)) {
  const data = fs.readFileSync(path.join(base, project, file));
  if (digest(data) !== hash) throw Error("changed snapshot");
  files.set(root + file, data.toString("utf8"));
}
const options = {
  noLib: true, noEmit: true, allowJs: true, types: [], skipLibCheck: true,
  module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler,
  target: ts.ScriptTarget.Latest, jsx: ts.JsxEmit.Preserve,
};
const program = ts.createProgram([...files.keys()], options, {
  getSourceFile(name, version) {
    if (files.has(name)) return ts.createSourceFile(name, files.get(name), version, true);
  },
  getDefaultLibFileName: () => "",
  writeFile() { throw Error("emit disabled"); },
  getCurrentDirectory: () => root,
  getCanonicalFileName: file => file,
  useCaseSensitiveFileNames: () => true,
  getNewLine: () => "\n",
  fileExists: file => files.has(file),
  readFile: file => files.get(file),
});
const checker = program.getTypeChecker();
const mode = process.argv[5] ?? "imports";
if (mode === "call-spans" || mode === "call-targets" || mode === "call-implementations" || mode === "call-fields" || mode === "call-bindings" || mode === "call-parameters" || mode === "call-parameter-patterns" || mode === "call-local-patterns") {
  // Inspect the property symbol independently. A field can hold a wrapped
  // function or implement a contract without owning the selected signature.
  function fieldOrigin(expr) {
    if (!ts.isPropertyAccessExpression(expr)) return [null, null];
    const decls = checker.getSymbolAtLocation(expr.name)?.declarations ?? [];
    if (decls.length !== 1 || !ts.isPropertyDeclaration(decls[0])) return [null, null];
    const field = decls[0];
    if (!ts.isIdentifier(field.name)) return [null, null];
    const src = field.getSourceFile();
    const line = src.getLineAndCharacterOfPosition(field.getStart(src)).line + 1;
    const init = field.initializer;
    const kind = !init ? null : ts.isArrowFunction(init) ? "arrow" :
      ts.isCallExpression(init) ? "call" : "other";
    return [[src.fileName.slice(root.length), field.name.text, line], kind];
  }
  // Secondary diagnostic only. Never convert an interface contract into
  // a class method or guess a body by name across modules.
  function implementation(decl) {
    if (!decl?.name || decl.body || !ts.isIdentifier(decl.name)) return decl;
    if (!ts.isFunctionDeclaration(decl) &&
        !(ts.isMethodDeclaration(decl) && ts.isClassLike(decl.parent))) return decl;
    const symbol = checker.getSymbolAtLocation(decl.name);
    const group = symbol?.declarations ?? [];
    if (!group.includes(decl)) return decl;
    const bodies = group.filter(d => d.kind === decl.kind &&
      d.parent === decl.parent && d.body && d.name?.text === decl.name.text);
    return bodies.length === 1 ? bodies[0] : decl;
  }
  // Select lines, not destinations. Report every call on each selected line,
  // including calls without a declaration in this source-only program.
  const selected = new Map(JSON.parse(fs.readFileSync(0, "utf8")));
  const rows = [];
  for (const source of program.getSourceFiles()) {
    const file = source.fileName.slice(root.length);
    if (!selected.has(file)) continue;
    const lines = new Set(selected.get(file));
    function visit(node) {
      if (ts.isCallExpression(node)) {
        const row = source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1;
        if (lines.has(row)) {
          let decl = checker.getResolvedSignature(node)?.declaration;
          if (mode === "call-implementations") decl = implementation(decl);
          // A class field owns the name and declaration span; its arrow
          // initializer supplies the resolved signature. Do not infer a
          // target from the call spelling or from anonymous callbacks.
          if (decl && ts.isArrowFunction(decl) &&
              ts.isPropertyDeclaration(decl.parent) &&
              decl.parent.initializer === decl && ts.isIdentifier(decl.parent.name)) {
            decl = decl.parent;
          }
          // Separate diagnostic only. A directly bound arrow owns the
          // variable name; an arrow passed to a wrapper does not.
          if (mode === "call-bindings" && decl && ts.isArrowFunction(decl) &&
              ts.isVariableDeclaration(decl.parent) &&
              decl.parent.initializer === decl && ts.isIdentifier(decl.parent.name)) {
            decl = decl.parent;
          }
          // A parameter may inherit the initializer's signature. Only its
          // lexical declaration tells us which variable the callee reads.
          if (mode === "call-parameters") {
            const bindings = ts.isIdentifier(node.expression)
              ? checker.getSymbolAtLocation(node.expression)?.declarations : undefined;
            decl = bindings?.length === 1 && ts.isParameter(bindings[0]) &&
              ts.isIdentifier(bindings[0].name) ? bindings[0] : undefined;
          }
          if (mode === "call-parameter-patterns" || mode === "call-local-patterns") {
            // A binding element may instead be a local declarator. Walk
            // only through enclosing patterns up to a formal parameter.
            const bindings = ts.isIdentifier(node.expression)
              ? checker.getSymbolAtLocation(node.expression)?.declarations : undefined;
            const value = bindings?.length === 1 ? bindings[0] : undefined;
            let owner = value;
            while (owner && ts.isBindingElement(owner)) owner = owner.parent.parent;
            if (mode === "call-parameter-patterns") {
              decl = value && ts.isBindingElement(value) && ts.isIdentifier(value.name) &&
                owner && ts.isParameter(owner) ? value : undefined;
            } else {
              decl = undefined;
              if (owner && ts.isVariableDeclaration(owner) && ts.isIdentifier(value.name)) {
                const list = owner.parent;
                const lexical = ts.isVariableDeclarationList(list) &&
                  (list.flags & (ts.NodeFlags.Let | ts.NodeFlags.Const));
                if (ts.isCatchClause(list) || (lexical && (ts.isBindingElement(value) ||
                    ts.isForInStatement(list.parent) || ts.isForOfStatement(list.parent)))) {
                  decl = value;
                }
              }
            }
          }
          const dest = decl?.getSourceFile();
          const target = dest && decl.name?.text ? [
            dest.fileName.slice(root.length), decl.name.text,
            dest.getLineAndCharacterOfPosition(decl.getStart(dest)).line + 1,
          ] : null;
          const record = [file, row, target];
          if (mode === "call-fields") record.push(...fieldOrigin(node.expression));
          // Absolute UTF-16 offsets, end exclusive. These describe compiler
          // expressions only. The graph still stores line-level references.
          if (mode === "call-spans") record.push(node.getStart(source), node.getEnd());
          rows.push(record);
        }
      }
      ts.forEachChild(node, visit);
    }
    visit(source);
  }
  process.stdout.write(JSON.stringify(rows));
  return;
}
if (mode === "receiver-types") {
  const key = require("./owned_sites.cjs")(ts, program, checker, root, true);
  const rows = require("./receiver_types.cjs")(ts, program, checker, root, key);
  process.stdout.write(JSON.stringify(rows));
  return;
}
if (mode === "owned" || mode === "members") {
  const sites = require("./owned_sites.cjs")(ts, program, checker, root, mode === "members");
  process.stdout.write(JSON.stringify(sites));
  return;
}
if (!["imports", "namespaces"].includes(mode)) throw Error("unknown mode");

function namedImport(node) {
  if (!ts.isIdentifier(node.expression)) return;
  const alias = checker.getSymbolAtLocation(node.expression);
  if (!alias || alias.declarations?.length !== 1) return;
  const spec = alias.declarations[0];
  if (!ts.isImportSpecifier(spec) || spec.isTypeOnly || spec.parent.parent.isTypeOnly) return;
  const module = spec.parent.parent.parent.moduleSpecifier;
  if (!ts.isStringLiteral(module) || !/^\.{1,2}\//.test(module.text)) return;
  const decl = checker.getResolvedSignature(node)?.declaration;
  if (decl && checker.getAliasedSymbol(alias).valueDeclaration === decl) return decl;
}

// Require an actual namespace declaration at the receiver. An object with
// a similarly named method or an import-star object alone is not enough.
function namespaceCall(node) {
  const expr = node.expression;
  if (!ts.isPropertyAccessExpression(expr) || !ts.isIdentifier(expr.expression)) return;
  let symbol = checker.getSymbolAtLocation(expr.expression);
  if (!symbol) return;
  if (symbol.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
  const owners = symbol.declarations?.filter(ts.isModuleDeclaration);
  if (!owners?.length) return;
  const decl = checker.getResolvedSignature(node)?.declaration;
  if (decl && ts.isModuleBlock(decl.parent) && owners.includes(decl.parent.parent)) return decl;
}

const rows = new Map();
for (const source of program.getSourceFiles()) {
  const relative = source.fileName.slice(root.length);
  function visit(node) {
    ts.forEachChild(node, visit);
    if (!ts.isCallExpression(node)) return;
    const decl = mode === "imports" ? namedImport(node) : namespaceCall(node);
    if (!decl || !ts.isFunctionDeclaration(decl) || !decl.name || !decl.body) return;
    const dest = decl.getSourceFile();
    if (!files.has(dest.fileName) || (mode === "imports" && dest === source)) return;
    const key = [
      relative, source.getLineAndCharacterOfPosition(node.expression.getStart(source)).line + 1,
      dest.fileName.slice(root.length), decl.name.text,
      dest.getLineAndCharacterOfPosition(decl.getStart(dest)).line + 1,
    ];
    rows.set(JSON.stringify(key), key);
  }
  visit(source);
}
process.stdout.write(JSON.stringify([...rows.values()]));
