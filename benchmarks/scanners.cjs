// Compare all tree nodes, not just exported names. Use only pinned public
// grammar modules; no project source is evaluated.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { spawnSync } = require("node:child_process");
const root = path.join(__dirname, "..");
const ref = path.join(root, ".build/oracle");
const { Parser, Language } = require(path.join(ref, "node_modules/web-tree-sitter/tree-sitter.cjs"));
const inputs = [];
const labels = [];
for (const lang of ["typescript", "tsx", "javascript", "jsx"]) {
  for (const c of [" ", "λ", "\u00a0", "\u0085", "\u2003", "\u2028", "\u202f", "\ufeff", "𐐠", "🤝"]) {
    for (const code of [
      `function draw(){return${c}true}\r\nconst broken = ;`,
      `function draw(){return 1\n${c}++counter}\n`,
      `const obj = {a:1}\n${c}/2;\nrender(;`,
      `const view = <Component${c}id="λ" />;\n`,
      `function call(){return foo\n${c}as unknown;}\nlet a = ;`,
    ]) {
      labels.push(lang + ":" + c.codePointAt(0).toString(16) + ":" + inputs.length);
      inputs.push([lang, code]);
    }
  }
}
for (const file of ["db/queries.ts", "resolution/cpp-type-aliases.ts", "ui-server/api/wire.ts"]) {
  const name = "src/" + file;
  const base = path.join(root, ".build/m1-src");
  const expected = JSON.parse(fs.readFileSync(path.join(base, "manifest.json"))).codegraph.files[name];
  const bytes = fs.readFileSync(path.join(base, "codegraph", name));
  if (crypto.createHash("sha256").update(bytes).digest("hex") !== expected) throw Error(name);
  labels.push(name);
  inputs.push(["typescript", bytes.toString("utf8")]);
}

async function main() {
  const exe = process.argv[2] || path.join(root, "native/target/release/examples/tree_audit");
  const run = spawnSync(exe, [], {input: inputs.map(x => JSON.stringify(x)).join("\n")+"\n", encoding:"utf8"});
  if (run.status !== 0) throw run.error || Error(run.stderr);
  const native = run.stdout.trim().split("\n");
  if (native.length !== inputs.length) throw Error("missing results");
  await Parser.init();
  const parser = new Parser();
  const loaded = new Map();
  const failed = [];
  let nodes = 0;
  let broken = 0;
  for (const [i, [lang, text]] of inputs.entries()) {
    const id = lang === "jsx" ? "javascript" : lang;
    if (!loaded.has(id)) loaded.set(id, await Language.load(path.join(ref, "src/extraction/wasm/tree-sitter-" + id + ".wasm")));
    parser.setLanguage(loaded.get(id));
    const tree = parser.parse(text);
    if (tree.rootNode.hasError) broken++;
    const hash = crypto.createHash("sha256");
    let n=0;
    const cursor=tree.walk();
    nodes: for (;;) {
      const v = cursor.currentNode;
      n++;
      hash.update(JSON.stringify([v.type,cursor.currentFieldName,v.startIndex,v.endIndex,v.isNamed,v.isMissing,v.isExtra,v.hasError,v.childCount]) + "\n");
      if (cursor.gotoFirstChild()) continue;
      while (!cursor.gotoNextSibling()) if (!cursor.gotoParent()) break nodes;
    }
    cursor.delete();
    tree.delete();
    nodes+=n;
    if (native[i] !== n + " " + hash.digest("hex")) failed.push(labels[i]);
  }
  parser.delete();
  console.log({trees:inputs.length,nodes,broken,mismatches:failed.length,examples:failed.slice(0,8)});
  if (failed.length) process.exitCode = 1;
}
main().catch(e=>{console.error(e);process.exitCode=1;});
