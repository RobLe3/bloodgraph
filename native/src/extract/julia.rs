//! Julia source scopes. Literal include paths are keys into indexed facts,
//! never instructions to read another file or execute Julia.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl DoubleEndedIterator<Item = Node<'_>> {
    (0..n.named_child_count())
        .filter_map(move |i| n.named_child(i))
        .filter(|n| !n.is_extra())
}
fn ident<'a>(n: Node<'_>, src: &'a str) -> Option<&'a str> {
    (n.kind() == "identifier").then(|| &src[n.byte_range()])
}
fn col(src: &str, at: usize, pos: tree_sitter::Point) -> usize {
    src[at - pos.column..at].encode_utf16().count()
}

fn include(path: &str, n: Node<'_>, src: &str) -> Option<String> {
    let mut parts = children(n);
    if ident(parts.next()?, src)? != "include" {
        return None;
    }
    let mut args = children(parts.next()?);
    let literal = args.next()?;
    if literal.kind() != "string_literal" || args.next().is_some() {
        return None;
    }
    let rel = src[literal.byte_range()]
        .strip_prefix('"')?
        .strip_suffix('"')?;
    if !rel.ends_with(".jl") || rel.contains(['$', ':', '"', '\\', '\n']) {
        return None;
    }
    let mut result: Vec<_> = path.split('/').collect();
    result.pop();
    for piece in rel.split('/') {
        match piece {
            "" => return None,
            "." => {}
            ".." => {
                result.pop()?;
            }
            part => result.push(part),
        }
    }
    Some(result.join("/"))
}

#[derive(Default)]
struct Scope<'a> {
    aliases: BTreeMap<&'a str, BTreeSet<&'a str>>,
    members: BTreeMap<&'a str, BTreeSet<(&'a str, &'a str)>>,
    wildcards: BTreeSet<&'a str>,
    hidden: BTreeSet<&'a str>,
    exports: BTreeSet<&'a str>,
    includes: Vec<String>,
}

fn alias<'a>(node: Node<'_>, src: &'a str) -> Option<(&'a str, &'a str)> {
    let (a, b) = if node.kind() == "import_alias" {
        (children(node).next()?, children(node).last()?)
    } else {
        (node, node)
    };
    let name = |n: Node<'_>| {
        src[n.byte_range()]
            .strip_prefix('.')
            .unwrap_or(&src[n.byte_range()])
    };
    Some((name(a), name(b)))
}
impl<'a> Scope<'a> {
    fn read(path: &str, unit: Node<'_>, src: &'a str) -> Self {
        let mut scope = Scope::default();
        for n in children(unit) {
            match n.kind() {
                "call_expression" => scope.includes.extend(include(path, n, src)),
                "export_statement" => scope
                    .exports
                    .extend(children(n).filter_map(|v| ident(v, src))),
                "assignment" | "const_statement" => {
                    let mut lhs = children(n).next();
                    if n.kind() == "const_statement" {
                        lhs = lhs.and_then(|v| children(v).next())
                    }
                    scope.hidden.extend(lhs.and_then(|v| ident(v, src)));
                }
                "using_statement" | "import_statement" => {
                    for item in children(n) {
                        let mut pieces = children(item);
                        if item.kind() == "selected_import" {
                            let Some(module) = pieces.next() else {
                                continue;
                            };
                            let Some(owner) = src[module.byte_range()].strip_prefix('.') else {
                                for piece in pieces {
                                    if let Some((_, key)) = alias(piece, src) {
                                        scope.hidden.insert(key);
                                    }
                                }
                                continue;
                            };
                            for piece in pieces {
                                if let Some((name, key)) = alias(piece, src) {
                                    scope.members.entry(key).or_default().insert((owner, name));
                                }
                            }
                        } else if let Some((module, key)) = alias(item, src) {
                            if !src[item.byte_range()].starts_with('.') {
                                scope.hidden.insert(key);
                                continue;
                            }
                            scope.aliases.entry(key).or_default().insert(module);
                            if n.kind() == "using_statement" {
                                scope.wildcards.insert(module);
                            }
                        }
                    }
                }
                _ => {}
            }
        }
        scope
    }
    fn target(
        &self,
        n: Node<'_>,
        src: &'a str,
        locals: &BTreeSet<&str>,
    ) -> Option<(&'a str, &'a str)> {
        let root = if n.kind() == "field_expression" {
            n.child_by_field_name("value")?
        } else {
            n
        };
        let name = ident(root, src)?;
        if self.hidden.contains(name) || locals.contains(name) {
            return None;
        }
        if n.kind() == "field_expression" {
            if self.members.contains_key(name) {
                return None;
            }
            let owner = match self.aliases.get(name) {
                Some(choices) if choices.len() == 1 => *choices.first()?,
                Some(_) => return None,
                None => name,
            };
            return Some((owner, ident(children(n).last()?, src)?));
        }
        match self.members.get(name) {
            Some(choices) if choices.len() == 1 => choices.first().copied(),
            Some(_) => None,
            None => Some(("", name)),
        }
    }
}

fn method(n: Node<'_>) -> Option<(Node<'_>, Node<'_>, Node<'_>)> {
    let mut head = children(n).next()?;
    if n.kind() == "function_definition" {
        head = children(head).next()?
    } else if n.kind() != "assignment" {
        return None;
    }
    if head.kind() != "call_expression" {
        return None;
    }
    Some((head, children(head).next()?, children(head).nth(1)?))
}

// A binding anywhere in a function can hide a module or function name.
// Collect locals before publishing sites. Skip scopes that need another
// environment, quoted syntax and macro expansion.
fn calls(
    db: &Connection,
    path: &str,
    id: &str,
    src: &str,
    scope: &Scope<'_>,
    n: Node<'_>,
    params: Node<'_>,
) -> Res<()> {
    let mut locals = BTreeSet::new();
    for param in children(params) {
        let Some(name) =
            ident(param, src).or_else(|| children(param).next().and_then(|v| ident(v, src)))
        else {
            return Ok(());
        };
        locals.insert(name);
    }
    let mut stack: Vec<_> = children(n).skip(1).collect();
    let mut sites = Vec::new();
    while let Some(node) = stack.pop() {
        match node.kind() {
            "let_statement"
            | "quote_expression"
            | "quote_statement"
            | "arrow_function_expression"
            | "macrocall_expression"
            | "for_statement"
            | "while_statement"
            | "comprehension_expression"
            | "do_clause" => continue,
            "function_definition" => return Ok(()),
            "assignment" | "local_statement" => {
                if let Some(lhs) = children(node).next() {
                    if lhs.kind() == "call_expression" {
                        return Ok(());
                    }
                    locals.extend(ident(lhs, src));
                }
            }
            "call_expression" => sites.push(node),
            _ => {}
        }
        stack.extend(children(node).rev());
    }
    let mut add = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'jl_call',?)")?;
    for site in sites {
        let mut pieces = children(site);
        let (Some(receiver), Some(args)) = (pieces.next(), pieces.next()) else {
            continue;
        };
        if pieces.next().is_some()
            || children(args).any(|v| matches!(v.kind(), "splat_expression" | "named_argument"))
        {
            continue;
        }
        if let Some((module, name)) = scope.target(receiver, src, &locals) {
            let text = serde_json::to_string(&(module, name, children(args).count()))?;
            add.execute(params![path, id, text, site.start_position().row + 1])?;
        }
    }
    Ok(())
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_julia::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Julia parser stopped")?;
    let root = tree.root_node();
    let file = format!("file:{path}");
    put(
        db,
        false,
        path,
        &file,
        "file",
        path,
        path,
        1,
        root.end_position().row + 1,
        0,
        0,
        "",
        false,
    )?;
    for unit in
        std::iter::once(root).chain(children(root).filter(|v| v.kind() == "module_definition"))
    {
        let owner = if unit == root {
            ""
        } else {
            let Some(name) = unit.child_by_field_name("name") else {
                continue;
            };
            &src[name.byte_range()]
        };
        let scope = Scope::read(path, unit, src);
        let context =
            serde_json::to_string(&(owner, &scope.includes, &scope.wildcards, &scope.exports))?;
        db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'jl_scope',?)")?
            .execute(params![path, file, context, unit.start_position().row + 1])?;
        for n in children(unit) {
            let Some((head, label, args)) = method(n) else {
                continue;
            };
            let Some(name) = ident(label, src) else {
                continue;
            };
            let arity = children(args).count();
            let hash = digest(format!("{path}:{}:{name}", n.start_byte()).as_bytes());
            let id = format!("function:{}", &hash[..32]);
            let line = n.start_position().row + 1;
            let qualified = if owner.is_empty() {
                name.into()
            } else {
                format!("{owner}.{name}")
            };
            put(
                db,
                false,
                path,
                &id,
                "function",
                name,
                &qualified,
                line,
                n.end_position().row + 1,
                col(src, n.start_byte(), n.start_position()),
                col(src, n.end_byte(), n.end_position()),
                &src[head.byte_range()],
                scope.exports.contains(name),
            )?;
            db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
                .execute(params![path, file, id, line])?;
            if !root.has_error() {
                let def = serde_json::to_string(&(owner, name, arity))?;
                db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'jl_def',?)")?
                    .execute(params![path, id, def, line])?;
                calls(db, path, &id, src, &scope, n, args)?;
            }
        }
    }
    Ok(if root.has_error() {
        "Julia syntax errors; partial results".into()
    } else {
        String::new()
    })
}

#[derive(Default)]
struct Unit {
    includes: Vec<String>,
    wildcards: Vec<String>,
    exports: BTreeSet<String>,
    definitions: BTreeMap<(String, usize), Option<String>>,
    declarations: usize,
}
type Units = BTreeMap<String, BTreeMap<String, Unit>>;

impl Unit {
    // Do not assume a module name determines a filename. Two providers of
    // one module invalidate that binding even if just one has this method.
    fn included<'a>(&self, index: &'a Units, name: &str) -> Option<&'a Unit> {
        let mut providers = self
            .includes
            .iter()
            .filter_map(|path| index.get(path)?.get(name));
        let result = providers.next()?;
        (result.declarations == 1 && providers.next().is_none()).then_some(result)
    }
    fn lookup<'a>(
        &'a self,
        index: &'a Units,
        module: &str,
        key: &(String, usize),
    ) -> Option<&'a str> {
        if self.declarations != 1 {
            return None;
        }
        if !module.is_empty() {
            return self
                .included(index, module)?
                .definitions
                .get(key)?
                .as_deref();
        }
        let mut hit = None;
        let plain = self
            .includes
            .iter()
            .filter_map(|path| index.get(path)?.get(""));
        for unit in std::iter::once(self).chain(plain) {
            if let Some(slot) = unit.definitions.get(key) {
                if hit.is_some() {
                    return None;
                }
                hit = Some(slot.as_deref()?);
            }
        }
        // A using conflict is a name error, not an overload set. A
        // different arity in the second module cannot disambiguate it.
        for module in &self.wildcards {
            let provider = self.included(index, module)?;
            if provider.exports.contains(&key.0) {
                if hit.is_some() {
                    return None;
                }
                hit = Some(provider.definitions.get(key)?.as_deref()?);
            }
        }
        hit
    }
}

pub(crate) fn link(db: &Connection) -> Res<()> {
    let mut units = Units::new();
    let mut owners = BTreeMap::new();
    let mut facts = db.prepare(
        "SELECT r.path,r.kind,r.name,r.src FROM files f
      JOIN refs r INDEXED BY refs_path ON f.path=r.path
      WHERE f.lang='julia' AND r.kind IN ('jl_scope','jl_def')",
    )?;
    let mut rows = facts.query([])?;
    while let Some(row) = rows.next()? {
        let path = units.entry(row.get(0)?).or_default();
        let text = row.get_ref(2)?.as_str()?;
        if row.get_ref(1)?.as_str()? == "jl_scope" {
            let (module, includes, wildcards, exports): (
                String,
                Vec<String>,
                Vec<String>,
                BTreeSet<String>,
            ) = serde_json::from_str(text)?;
            let unit = path.entry(module).or_default();
            unit.declarations += 1;
            unit.includes = includes;
            unit.wildcards = wildcards;
            unit.exports = exports;
        } else {
            let (module, name, count): (String, String, usize) = serde_json::from_str(text)?;
            let id: String = row.get(3)?;
            owners.insert(id.clone(), module.clone());
            path.entry(module)
                .or_default()
                .definitions
                .entry((name, count))
                .and_modify(|slot| *slot = None)
                .or_insert(Some(id));
        }
    }
    let mut sites=db.prepare("SELECT r.path,r.src,r.name,r.line FROM files f JOIN refs r
      INDEXED BY refs_path ON f.path=r.path WHERE f.lang='julia' AND f.error='' AND r.kind='jl_call'")?;
    let mut rows = sites.query([])?;
    let mut emit = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let src = row.get_ref(1)?.as_str()?;
        let (module, name, count): (String, String, usize) =
            serde_json::from_str(row.get_ref(2)?.as_str()?)?;
        let Some(unit) = owners
            .get(src)
            .and_then(|owner| units.get(path)?.get(owner))
        else {
            continue;
        };
        if let Some(id) = unit.lookup(&units, &module, &(name, count)) {
            emit.execute(params![path, src, id, row.get_ref(3)?.as_i64()?])?;
        }
    }
    Ok(())
}
