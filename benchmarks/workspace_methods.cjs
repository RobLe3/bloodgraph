"use strict";

// Run with the pinned compiler module as the sole argument. No project loading.
const assert = require("node:assert/strict");
const path = require("node:path");
const ts = require(path.resolve(process.argv[2]));
const { declaredMethod } = require("./workspace_precision.cjs");
assert.equal(ts.version, "5.9.3");
const file = "/snapshot/sample.ts";
const source = ts.createSourceFile(file, `
class Service {
  work(n: number): void;
  work(n: number) {}
  field = () => {};
}
class Other { work(n: number) {} }
class Child extends Service {}
interface Contract { work(n: number): void }
function caller(obj: Service, contract: Contract, mixed: Service | Other, child: Child, loose: any) {
  obj.work(1); contract.work(1); mixed.work(1); child.work(1); loose.work(1); obj.field();
}
`, ts.ScriptTarget.Latest, true);
const program = ts.createProgram([file], { noLib: true, noEmit: true, types: [] }, {
  getSourceFile: name => name === file ? source : undefined,
  getDefaultLibFileName: () => "", writeFile() { throw Error("no emit"); },
  getCurrentDirectory: () => "/snapshot", getCanonicalFileName: name => name,
  useCaseSensitiveFileNames: () => true, getNewLine: () => "\n",
  fileExists: name => name === file, readFile: name => name === file ? source.text : undefined,
});
const checker = program.getTypeChecker();
const rows = [];
function visit(node) {
  if (ts.isCallExpression(node)) {
    const selected = checker.getResolvedSignature(node)?.declaration;
    rows.push(declaredMethod(ts, checker, node, selected, "/snapshot/")?.target);
  }
  ts.forEachChild(node, visit);
}
visit(source);
const body = ["sample.ts", "work", 4, 2, "method", null];
assert.deepEqual(rows, [body, undefined, undefined, body, undefined, undefined]);

const { callableBinding } = require("./workspace_precision.cjs");
const bindings = [];
function visitBinding(node) {
  if (ts.isCallExpression(node)) bindings.push(callableBinding(ts, checker, node, "/snapshot/"));
  ts.forEachChild(node, visitBinding);
}
visitBinding(source);
assert.deepEqual(bindings, [undefined, undefined, undefined, undefined, undefined,
  ["sample.ts", "field", 5, 2, "method", null]]);
