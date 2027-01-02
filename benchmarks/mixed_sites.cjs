// Fixed, generated fixture only. Do not load a project tsconfig or run sources.
const path = require('node:path');
const ts = require(process.argv[2]);
if (ts.version !== '5.9.3') throw Error('expected TypeScript 5.9.3');
const inputs = process.argv.slice(3);
const program = ts.createProgram(inputs, {
    allowJs: true, checkJs: true, noEmit: true, types: [],
    module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler,
    target: ts.ScriptTarget.ESNext, jsx: ts.JsxEmit.Preserve,
});
const checker = program.getTypeChecker();
const results = [];
const missing = new Set();
for (const d of ts.getPreEmitDiagnostics(program)) {
    if (d.code !== 2304 || !d.file) throw Error(ts.flattenDiagnosticMessageText(d.messageText, '\n'));
    missing.add(d.file.fileName + ':' + d.start);
}
for (const file of inputs) {
    const source = program.getSourceFile(file);
    function walk(node) {
        if (ts.isCallExpression(node)) {
            const fn = node.parent.parent.parent;
            if (!ts.isFunctionDeclaration(fn) || !ts.isIdentifier(node.expression))
                throw Error('unexpected fixture shape');
            const site = source.getLineAndCharacterOfPosition(node.getStart()).line + 1;
            const key = file + ':' + node.expression.getStart();
            const decl = checker.getResolvedSignature(node)?.declaration;
            if (decl) {
                if (!ts.isFunctionDeclaration(decl)) throw Error('not a function');
                results.push([path.basename(file), fn.name.text, site,
                              path.basename(decl.getSourceFile().fileName), decl.name.text]);
            } else if (missing.delete(key)) {
                results.push([path.basename(file), fn.name.text, site, null, null]);
            } else throw Error('unexplained call');
        }
        ts.forEachChild(node, walk);
    }
    walk(source);
}
if (missing.size) throw Error('unexpected unresolved name');
console.log(JSON.stringify(results));
