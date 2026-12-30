// A deliberately narrow test of both endpoints. Count *all* eligible lines,
// including lines on which an engine produced no record.
module.exports = function ownedSites(ts, program, checker, root, extended = false) {
  const anchors = new Map();
  const candidates = [];
  const files = program.getSourceFiles();
  const line = (source, pos) => source.getLineAndCharacterOfPosition(pos).line + 1;
  // Keep the original function-only control frozen. The second sample
  // requires at least one concrete method or directly bound initializer.
  function declaration(fn) {
    if (!fn?.body) return;
    if (ts.isFunctionDeclaration(fn) && fn.name) return fn;
    if (!extended) return;
    if (ts.isMethodDeclaration(fn) && ts.isClassLike(fn.parent)
        && ts.isIdentifier(fn.name)) return fn;
    if ((ts.isArrowFunction(fn) || ts.isFunctionExpression(fn))
        && ts.isVariableDeclaration(fn.parent) && fn.parent.initializer === fn
        && ts.isIdentifier(fn.parent.name)) return fn.parent;
  }
  function anchor(fn) {
    const source = fn.getSourceFile();
    return [source.fileName.slice(root.length), fn.name.text, line(source, fn.getStart(source))];
  }
  for (const source of files) {
    // At most one syntactic call site may originate on this line. Count
    // other possible call forms too, even ones the checker cannot resolve.
    const sites = new Map();
    function visit(n) {
      const def = declaration(n);
      if (def) {
        const key = JSON.stringify(anchor(def));
        anchors.set(key, (anchors.get(key) || 0) + 1);
      }
      if (ts.isCallExpression(n) || ts.isNewExpression(n) || ts.isTaggedTemplateExpression(n)
          || ts.isJsxSelfClosingElement(n) || ts.isJsxOpeningElement(n) || ts.isDecorator(n)) {
        const row = line(source, n.getStart(source));
        sites.set(row, sites.has(row) ? null : n);
      }
      ts.forEachChild(n, visit);
    }
    visit(source);
    for (const [row, n] of sites) {
      if (!n || !ts.isCallExpression(n)) continue;
      const expr = n.expression;
      if (!ts.isIdentifier(expr) && !ts.isPropertyAccessExpression(expr)) continue;
      if (line(source, expr.end) !== row) continue;
      let owner = n.parent;
      while (owner && !ts.isFunctionLike(owner) && !ts.isClassLike(owner)) owner = owner.parent;
      const caller = declaration(owner);
      if (!caller || n.pos < owner.body.pos) continue;
      let symbol = checker.getSymbolAtLocation(ts.isIdentifier(expr) ? expr : expr.name);
      if (!symbol) continue;
      if (symbol.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
      const target = checker.getResolvedSignature(n)?.declaration;
      const callee = declaration(target);
      if (!callee || callee !== symbol.valueDeclaration || target === owner) continue;
      if (extended && ts.isFunctionDeclaration(owner) && ts.isFunctionDeclaration(target)) continue;
      const a = anchor(caller), b = anchor(callee);
      if (a[2] !== line(source, caller.name.getStart(source))
          || b[2] !== line(callee.getSourceFile(), callee.name.getStart())) continue;
      candidates.push([row, a, b]);
    }
  }
  const unique = tuple => anchors.get(JSON.stringify(tuple)) === 1;
  return candidates.filter(([,a,b]) => unique(a) && unique(b))
    .map(([row, [file, name, start], dest]) => [file, row, name, start, ...dest]);
};
