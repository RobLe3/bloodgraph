// A deliberately narrow test of both endpoints. Count *all* eligible lines,
// including lines on which an engine produced no record.
module.exports = function ownedSites(ts, program, checker, root) {
  const anchors = new Map();
  const candidates = [];
  const files = program.getSourceFiles();
  const line = (source, pos) => source.getLineAndCharacterOfPosition(pos).line + 1;
  function anchor(fn) {
    const source = fn.getSourceFile();
    return [source.fileName.slice(root.length), fn.name.text, line(source, fn.getStart(source))];
  }
  for (const source of files) {
    // At most one syntactic call site may originate on this line. Count
    // other possible call forms too, even ones the checker cannot resolve.
    const sites = new Map();
    function visit(n) {
      if (ts.isFunctionDeclaration(n) && n.name && n.body) {
        const key = JSON.stringify(anchor(n));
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
      if (!owner || !ts.isFunctionDeclaration(owner) || !owner.name || !owner.body
          || n.pos < owner.body.pos) continue;
      let symbol = checker.getSymbolAtLocation(ts.isIdentifier(expr) ? expr : expr.name);
      if (!symbol) continue;
      if (symbol.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
      const target = checker.getResolvedSignature(n)?.declaration;
      if (!target || target !== symbol.valueDeclaration || target === owner
          || !ts.isFunctionDeclaration(target) || !target.body || !target.name) continue;
      const a = anchor(owner), b = anchor(target);
      if (a[2] !== line(source, owner.name.getStart(source))
          || b[2] !== line(target.getSourceFile(), target.name.getStart())) continue;
      candidates.push([row, a, b]);
    }
  }
  const unique = tuple => anchors.get(JSON.stringify(tuple)) === 1;
  return candidates.filter(([,a,b]) => unique(a) && unique(b))
    .map(([row, [file, name, start], dest]) => [file, row, name, start, ...dest]);
};
