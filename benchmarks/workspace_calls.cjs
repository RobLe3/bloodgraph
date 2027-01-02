"use strict";

// Development-only oracle for named workspace imports. No package installation,
// source execution, tsconfig plugin, ambient module search or runtime inference.
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const ts = require(path.resolve(process.argv[2]));
const base = path.resolve(process.argv[3]);
const repo = path.resolve(process.argv[4]);
const pin = "65d0ecd9010eb5aaba3e504ca7c5bf851e36489e";
const sha = data => createHash("sha256").update(data).digest("hex");
const manifest = fs.readFileSync(path.join(base, "manifest.json"));
if (ts.version !== "5.9.3" ||
    sha(manifest) !== "e719c6eeb6c66c7099b85ec39aecdff520f2576672c67ee46c510bea4bb52880") {
  throw Error("unverified compiler or corpus");
}
const snapshot = JSON.parse(manifest).excalidraw;
if (snapshot.pin !== pin) throw Error("unexpected Excalidraw pin");
const root = "/snapshot/";
const files = new Map();
for (const [file, hash] of Object.entries(snapshot.files)) {
  const data = fs.readFileSync(path.join(base, "excalidraw", file));
  if (sha(data) !== hash) throw Error("changed snapshot");
  files.set(root + file, data.toString("utf8"));
}
const read = file => execFileSync("git", ["-C", repo, "show", pin + ":" + file], { encoding: "utf8" });
const config = JSON.parse(read("tsconfig.json")).compilerOptions;
if (config.moduleResolution !== "bundler" || !config.customConditions.includes("excalidraw-source") ||
    !read("pnpm-workspace.yaml").startsWith("packages:\n  - excalidraw-app\n  - packages/*\n")) {
  throw Error("review workspace conditions");
}
const paths = Object.create(null);
const packages = execFileSync("git", ["-C", repo, "ls-tree", "-r", "--name-only", pin, "packages"],
  { encoding: "utf8" }).split("\n").filter(f => /^packages\/[^/]+\/package\.json$/.test(f));
for (const file of packages) {
  const pkg = JSON.parse(read(file));
  const spec = pkg.exports?.["."]?.["excalidraw-source"];
  if (!spec || !spec.startsWith("./")) continue;
  const entry = path.posix.join(path.posix.dirname(file), spec);
  if (!files.has(root + entry)) continue;
  if (paths[pkg.name]) throw Error("ambiguous package");
  paths[pkg.name] = [entry];
}
if (!Object.keys(paths).length) throw Error("no workspace entry points");
for (const enriched of [false, true]) {
  const options = { noLib: true, noEmit: true, allowJs: true, types: [], skipLibCheck: true,
    module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler,
    target: ts.ScriptTarget.Latest, jsx: ts.JsxEmit.Preserve,
    ...(enriched ? { baseUrl: root, paths } : {}) };
  const program = ts.createProgram([...files.keys()], options, {
    getSourceFile(name, version) {
      if (files.has(name)) return ts.createSourceFile(name, files.get(name), version, true);
    },
    getDefaultLibFileName: () => "", writeFile() { throw Error("no emit"); },
    getCurrentDirectory: () => root, getCanonicalFileName: f => f,
    useCaseSensitiveFileNames: () => true, getNewLine: () => "\n",
    fileExists: f => files.has(f), readFile: f => files.get(f),
  });
  const checker = program.getTypeChecker();
  function line(n) {
    return n.getSourceFile().getLineAndCharacterOfPosition(n.getStart()).line + 1;
  }
  const sites = new Map();
  let selected = 0;
  for (const file of program.getSourceFiles()) {
    function visit(n) {
      ts.forEachChild(n, visit);
      if (!ts.isCallExpression(n) || !ts.isIdentifier(n.expression)) return;
      const alias = checker.getSymbolAtLocation(n.expression);
      const spec = alias?.declarations?.[0];
      if (!spec || alias.declarations.length !== 1 || !ts.isImportSpecifier(spec) ||
          spec.isTypeOnly || spec.parent.parent.isTypeOnly) return;
      const name = spec.parent.parent.parent.moduleSpecifier.text;
      if (!paths[name]) return;
      selected++;
      const symbol = checker.getAliasedSymbol(alias);
      const declarations = symbol.declarations ?? [];
      const bodies = declarations.filter(d => ts.isFunctionDeclaration(d) && d.name && d.body);
      if (bodies.length !== 1 || !declarations.every(ts.isFunctionDeclaration)) return;
      const body = bodies[0];
      const signature = checker.getResolvedSignature(n)?.declaration;
      if (!signature || !declarations.includes(signature) || !files.has(body.getSourceFile().fileName)) return;
      const key = [file.fileName.slice(root.length), line(n.expression),
        body.getSourceFile().fileName.slice(root.length), body.name.text, line(body)];
      sites.set(JSON.stringify(key), key);
    }
    visit(file);
  }
  console.log(JSON.stringify({ pin, enriched, selected, paths: enriched ? paths : {}, sites: [...sites.values()] }));
}
