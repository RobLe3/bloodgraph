// Label the existing compiler control only *after* selecting its keys.
// One category per key. A declaration's syntax alone does not establish
// either runtime dispatch or the reason a particular graph missed it.
module.exports = function receiverTypes(ts, program, checker, root, key) {
  function category(call) {
    const callee = call.expression;
    if (!ts.isPropertyAccessExpression(callee)) return "bare";
    const receiver = callee.expression;
    if (receiver.kind === ts.SyntaxKind.ThisKeyword || receiver.kind === ts.SyntaxKind.SuperKeyword) {
      return ts.SyntaxKind[receiver.kind];
    }
    const symbol = checker.getSymbolAtLocation(receiver);
    const decl = symbol?.valueDeclaration ?? symbol?.declarations?.[0];
    if (!decl) return "unknown:" + ts.SyntaxKind[receiver.kind];
    if (ts.isParameter(decl)) {
      let parent = call;
      while (parent && !ts.isFunctionLike(parent)) parent = parent.parent;
      const scope = parent === decl.parent ? "own" : "outer";
      return "parameter:" + scope + ":" + (decl.type ? ts.SyntaxKind[decl.type.kind] : "untyped");
    }
    if (ts.isVariableDeclaration(decl)) {
      const kind = decl.type ? "typed" :
        decl.initializer ? ts.SyntaxKind[decl.initializer.kind] : "unknown";
      return "variable:" + kind;
    }
    return ts.SyntaxKind[decl.kind];
  }
  const slots = new Map(key.map(([file, row]) => [JSON.stringify([file, row]), null]));
  if (slots.size !== key.length) throw Error("nonunique control");
  for (const source of program.getSourceFiles()) {
    const file = source.fileName.slice(root.length);
    function visit(n) {
      if (ts.isCallExpression(n)) {
        const row = source.getLineAndCharacterOfPosition(n.getStart(source)).line + 1;
        const id = JSON.stringify([file, row]);
        if (slots.has(id)) {
          if (slots.get(id) !== null) throw Error("multiple calls on a selected line");
          slots.set(id, category(n));
        }
      }
      ts.forEachChild(n, visit);
    }
    visit(source);
  }
  return key.map(site => {
    const label = slots.get(JSON.stringify(site.slice(0, 2)));
    if (!label) throw Error("missing receiver classification");
    return [...site, label];
  });
};
