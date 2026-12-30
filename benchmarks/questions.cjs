// Independent syntax oracle: parse source only, never load the indexed project.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const [compiler, root, project] = process.argv.slice(2);
const ts = require(compiler);
if (ts.version !== "5.9.3") throw Error("expected TypeScript 5.9.3");
const names = new Map();
for (const file of fs.readdirSync(root, {recursive: true}).sort()) {
  if (!/\.[jt]sx?$/.test(file) || file.endsWith("-bindings.ts")) continue;
  const source = ts.createSourceFile(file, fs.readFileSync(path.join(root, file), "utf8"),
    ts.ScriptTarget.Latest, false);
  if (source.parseDiagnostics.length) throw Error("oracle parse error: " + file);
  function visit(node) {
    if ((ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node))
        && node.body && node.name && ts.isIdentifier(node.name)) {
      const name = node.name.text;
      const line = source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1;
      const item = {name, file, line, vendor: file.startsWith("vendor/")};
      names.set(name, names.has(name) ? null : item);
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
}
const key = q => crypto.createHash("sha256").update("bloodgraph-m1:" + project + ":" + q.name).digest("hex");
const candidates = [...names.values()].filter(q => q && /^[a-zA-Z][a-zA-Z0-9_]{3,}$/.test(q.name))
  .sort((a,b) => key(a).localeCompare(key(b), "en"));
const vendorCount = project === "codegraph" ? 20 : 0;
const selected = candidates.filter(q => q.vendor).slice(0, vendorCount)
  .concat(candidates.filter(q => !q.vendor).slice(0, 40 - vendorCount));
if (selected.length !== 40) throw Error("insufficient eligible questions");
console.log(JSON.stringify(selected));
