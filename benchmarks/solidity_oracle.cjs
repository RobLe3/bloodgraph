// Developer fixture only. Compile source strings to AST; no import callback,
// bytecode output, deployment or execution. Never resolve a project package.
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const file = path.resolve(process.argv[2]);
const sha = data => crypto.createHash('sha256').update(data).digest('hex');
const compiler = sha(fs.readFileSync(file));
if (compiler !== '81475c98b6d2094a821fd9d7b6278556d8095ccc23e0b8a1029b1c08a89cd4b2')
    throw Error('expected soljson 0.8.30+commit.73712a01');
const solc = require(file);
const sources = {};
for (const name of ['shop/Cart.sol', 'lib/Rates.sol']) {
    const content = fs.readFileSync(path.resolve(__dirname, '../tests/fixtures/solidity', name), 'utf8');
    sources[name] = {content};
}
const input = {language: 'Solidity', sources,
    settings: {outputSelection: {'*': {'': ['ast']}}}};
const compile = solc.cwrap('solidity_compile', 'string', ['string', 'number', 'number']);
const output = JSON.parse(compile(JSON.stringify(input), 0, 0));
const errors = (output.errors || []).filter(e => e.severity === 'error');
if (errors.length) throw Error(JSON.stringify(errors));
function line(name, node) {
    return Buffer.from(sources[name].content).subarray(0, Number(node.src.split(':')[0]))
        .toString().split('\n').length;
}
const targets = new Map(), calls = [];
function visit(name, item, scope = []) {
    if (!item || typeof item !== 'object') return;
    if (item.nodeType === 'ContractDefinition' || item.nodeType === 'FunctionDefinition') {
        scope = scope.concat(item.name);
        targets.set(item.id, [name, scope.join('::'), line(name, item)]);
    }
    if (item.nodeType === 'FunctionCall') {
        calls.push([name, scope.join('::'), line(name, item), item.expression.referencedDeclaration]);
    }
    for (const child of Object.values(item)) visit(name, child, scope);
}
for (const [name, src] of Object.entries(output.sources)) visit(name, src.ast);
console.log(JSON.stringify({compiler, files: Object.entries(sources).map(([name,s]) =>
    ({path: name, sha256: sha(s.content)})), calls: calls.map(([file, owner, at, id]) =>
    [file, owner, at, ...targets.get(id)])}, null, 2));
