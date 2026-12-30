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
// Concrete calls through named relative imports. Reject shadowed identifiers,
// type-only bindings, ambient declarations and signatures without an implementation.
const rows = new Map();
for (const source of program.getSourceFiles()) {
  const relative = source.fileName.slice(root.length);
  function visit(node) {
    ts.forEachChild(node, visit);
    if (!ts.isCallExpression(node) || !ts.isIdentifier(node.expression)) return;
    const alias = checker.getSymbolAtLocation(node.expression);
    if (!alias || alias.declarations?.length !== 1) return;
    const spec = alias.declarations[0];
    if (!ts.isImportSpecifier(spec) || spec.isTypeOnly || spec.parent.parent.isTypeOnly) return;
    const module = spec.parent.parent.parent.moduleSpecifier;
    if (!ts.isStringLiteral(module) || !/^\.{1,2}\//.test(module.text)) return;
    const decl = checker.getResolvedSignature(node)?.declaration;
    if (!decl || !ts.isFunctionDeclaration(decl) || !decl.name || !decl.body) return;
    if (checker.getAliasedSymbol(alias).valueDeclaration !== decl) return;
    const dest = decl.getSourceFile();
    if (dest === source || !files.has(dest.fileName)) return;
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
