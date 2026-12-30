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
const excluded = new Set(manifest.questions.map(q => q.name));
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
const names = new Map();
function visit(node) {
  if ((ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node))
      && node.body && node.name && ts.isIdentifier(node.name)) {
    const name = node.name.text;
    names.set(name, names.has(name) ? null : node);
  }
  ts.forEachChild(node, visit);
}
for (const sf of program.getSourceFiles()) visit(sf);
const items = new Map();
for (const [name, node] of names) {
  if (!node || excluded.has(name) || !/^[a-zA-Z][a-zA-Z0-9_]{3,}$/.test(name)) continue;
  const sf = node.getSourceFile();
  const file = sf.fileName.slice(root.length);
  if (file.endsWith("-bindings.ts")) continue;
  const start = node.getStart(sf);
  const position = sf.getLineAndCharacterOfPosition(start);
  const body = sf.text.slice(start, node.end);
  items.set(node, {
    project, name, file, line: position.line + 1, col: position.character,
    offset: start, length: body.length, bytes: Buffer.byteLength(body), hash: digest(body), callers: [], callees: [],
  });
}
// Restrict positives to concrete, checker-resolved call signatures. Do not
// attribute calls inside a callback or another nested function to its parent.
for (const [fn, caller] of items) {
  function calls(node) {
    if (ts.isFunctionLike(node) || ts.isClassLike(node)) return;
    if (ts.isCallExpression(node)) {
      const signature = checker.getResolvedSignature(node);
      const callee = items.get(signature?.declaration);
      if (callee && caller !== callee && !caller.callees.includes(callee.name)) {
        caller.callees.push(callee.name);
        callee.callers.push(caller.name);
      }
    }
    ts.forEachChild(node, calls);
  }
  calls(fn.body);
}
process.stdout.write(JSON.stringify([...items.values()]));
