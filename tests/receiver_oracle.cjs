// Independent answers for the checked-in TS example. No project code executes.
const path = require("node:path");
const [compiler, root] = process.argv.slice(2);
const ts = require(compiler);
if (ts.version !== "5.9.3") throw Error("wrong compiler");
const program = ts.createProgram([path.join(root, "entry.ts")], {
  target: ts.ScriptTarget.ES2022, strict: true, noEmit: true, types: [],
});
const errors = ts.getPreEmitDiagnostics(program);
if (errors.length) throw Error(errors.map(e => e.messageText).join("; "));
const checker = program.getTypeChecker();
const rows = [];
function location(node) {
  const file = node.getSourceFile();
  const line = file.getLineAndCharacterOfPosition(node.getStart(file)).line + 1;
  return [path.basename(file.fileName), line, node.name.text];
}
function collect(node, owner) {
  if (ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node)) owner = node;
  if (ts.isCallExpression(node)) {
    const target = checker.getResolvedSignature(node)?.declaration;
    if (!owner || !target?.body) throw Error("unresolved test call");
    rows.push([...location(owner), ...location(target)]);
  }
  ts.forEachChild(node, child => collect(child, owner));
}
collect(program.getSourceFile(path.join(root, "entry.ts")));
process.stdout.write(JSON.stringify(rows));
