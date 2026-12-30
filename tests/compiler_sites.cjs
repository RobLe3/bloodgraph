// Exercise the benchmark oracle without any graph implementation.
const assert = require("node:assert/strict");
const ts = require(process.argv[2]);
const select = require("../benchmarks/owned_sites.cjs");
const source = ts.createSourceFile("/snapshot/x.ts", [
  "function twice(n: number) { return n * 2; }",
  "function call(n: number) { return twice(n); }",
  "class MathBox {",
  "  scale(n: number) { return twice(n); }",
  "  duplicate(n: number) { return this.scale(n); }",
  "}",
  "const apply = (b: MathBox) => b.duplicate(2);",
  "const another = function(b: MathBox) { return apply(b); };",
  "function again(b: MathBox) { return another(b); }",
  "const nested = (b: MathBox) => twice(apply(b));",
  "const ambiguous = (b: MathBox) => b.scale(1) + b.scale(1);",
  "function unknown(b: any) { return b.scale(1); }",
  "const recur = (n: number): number => recur(n - 1);",
  "interface Contract { run(): number }",
  "const abstract = (b: Contract) => b.run();",
].join("\n"), ts.ScriptTarget.Latest, true);
const opts = { noLib: true, noEmit: true, types: [] };
const program = ts.createProgram([source.fileName], opts, {
  ...ts.createCompilerHost(opts),
  getSourceFile(name) { if (name === source.fileName) return source; },
});
assert.deepEqual(program.getSyntacticDiagnostics(), []);
assert.deepEqual(program.getSemanticDiagnostics(), []);
const args = [ts, program, program.getTypeChecker(), "/snapshot/"];
const site = (row, owner, target, declaration) =>
  ["x.ts", row, owner, row, "x.ts", target, declaration];
assert.deepEqual(select(...args), [site(2, "call", "twice", 1)]);
assert.deepEqual(select(...args, true), [
  site(4, "scale", "twice", 1),
  site(5, "duplicate", "scale", 4),
  site(7, "apply", "duplicate", 5),
  site(8, "another", "apply", 7),
  site(9, "again", "another", 8),
]);
