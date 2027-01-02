//! F# file modules. Do not execute scripts or evaluate MSBuild projects.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl DoubleEndedIterator<Item = Node<'_>> {
    (0..n.named_child_count())
        .filter_map(move |i| n.named_child(i))
        .filter(|n| !n.is_extra())
}
fn col(src: &str, at: usize, pos: tree_sitter::Point) -> usize {
    src[at - pos.column..at].encode_utf16().count()
}
fn bindings<'a>(node: Node<'_>, src: &'a str) -> BTreeSet<&'a str> {
    let mut names = BTreeSet::new();
    let mut stack = vec![node];
    while let Some(n) = stack.pop() {
        match n.kind() {
            "identifier" => {
                names.insert(&src[n.byte_range()]);
            }
            "simple_type" | "const" => {}
            _ => stack.extend(children(n)),
        }
    }
    names
}

#[derive(Default)]
struct Scope<'a> {
    aliases: BTreeMap<&'a str, &'a str>,
    opens: Vec<&'a str>,
    // Only earlier declarations (and the current recursive binding)
    // can be local targets. Value bindings mask opened functions.
    local: BTreeMap<&'a str, Option<(String, usize)>>,
}
impl Scope<'_> {
    fn calls(
        &self,
        db: &Connection,
        path: &str,
        id: &str,
        src: &str,
        body: Node<'_>,
        patterns: Node<'_>,
    ) -> Res<()> {
        let shadow = bindings(patterns, src);
        let mut stack = vec![(body, 0usize)];
        let mut insert = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'fs_call',?)")?;
        while let Some((n, mut count)) = stack.pop() {
            match n.kind() {
                "declaration_expression"
                | "fun_expression"
                | "function_expression"
                | "match_expression"
                | "for_expression"
                | "quotation_expression"
                | "computation_expression" => continue,
                "application_expression" => {
                    // f a b is one application with two argument groups.
                    let mut parts = children(n);
                    let Some(head) = parts.next() else { continue };
                    for arg in parts {
                        stack.push((arg, 0));
                        count += 1;
                    }
                    stack.push((head, count));
                    continue;
                }
                "infix_expression" => {
                    let mut parts = children(n);
                    if let (Some(left), Some(op), Some(right)) =
                        (parts.next(), parts.next(), parts.next())
                    {
                        if &src[op.byte_range()] == "|>" {
                            stack.push((left, 0));
                            stack.push((right, count + 1));
                            continue;
                        }
                    }
                }
                "paren_expression" if count > 0 => {
                    if let Some(inner) = children(n).next() {
                        stack.push((inner, count));
                    }
                    continue;
                }
                "long_identifier_or_op" | "dot_expression" if count > 0 => {
                    let text = &src[n.byte_range()];
                    if !text
                        .chars()
                        .all(|c| c.is_alphanumeric() || matches!(c, '_' | '.' | '\''))
                    {
                        continue;
                    }
                    let root = text.split('.').next().unwrap();
                    if shadow.contains(root) {
                        continue;
                    }
                    let (sources, name) =
                        if let Some((module, name)) = text.rsplit_once('.') {
                            if self.local.contains_key(root) {
                                continue;
                            }
                            (
                                vec![self.aliases.get(module).copied().unwrap_or(module)],
                                name,
                            )
                        } else {
                            if let Some(local) = self.local.get(text) {
                                if let Some((dest, arity)) = local {
                                    if *arity == count {
                                        db.prepare_cached(
                                            "INSERT INTO edges VALUES(?,?,?,'calls',?,0)",
                                        )?
                                        .execute(
                                            params![path, id, dest, n.start_position().row + 1],
                                        )?;
                                    }
                                }
                                continue;
                            }
                            (self.opens.iter().rev().copied().collect(), text)
                        };
                    if !sources.is_empty() {
                        let site = serde_json::to_string(&(sources, name, count))?;
                        insert.execute(params![path, id, site, n.start_position().row + 1])?;
                    }
                    continue;
                }
                _ => {}
            }
            stack.extend(children(n).map(|child| (child, 0)));
        }
        Ok(())
    }
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_fsharp::LANGUAGE_FSHARP.into())?;
    let tree = parser.parse(src, None).ok_or("F# parser stopped")?;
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
    for unit in children(root).filter(|v| v.kind() == "named_module") {
        let Some(label) = unit.child_by_field_name("name") else {
            continue;
        };
        let module = &src[label.byte_range()];
        let mut scope = Scope::default();
        db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'fs_module',?)")?
            .execute(params![path, file, module, label.start_position().row + 1])?;
        for item in children(unit) {
            match item.kind() {
                "import_decl" => {
                    if let Some(name) = children(item).find(|v| v.kind() == "long_identifier") {
                        scope.opens.push(&src[name.byte_range()]);
                    }
                    continue;
                }
                // A short abbreviation like module R = Rates is parsed as
                // a module_defn, unlike module R = Billing.Rates.
                "module_abbrev" | "module_defn" => {
                    if let (Some(name), Some(target)) =
                        (children(item).next(), item.child_by_field_name("block"))
                    {
                        if matches!(target.kind(), "long_identifier" | "long_identifier_or_op")
                            && name.start_position().row == target.start_position().row
                            && children(item).count() == 2
                        {
                            scope
                                .aliases
                                .insert(&src[name.byte_range()], &src[target.byte_range()]);
                        } else {
                            scope.local.insert(&src[name.byte_range()], None);
                        }
                    }
                    continue;
                }
                "declaration_expression" => {}
                _ => continue,
            }
            let Some(decl) = children(item).find(|v| v.kind() == "function_or_value_defn") else {
                continue;
            };
            let Some(head) = children(decl).next() else {
                continue;
            };
            if head.kind() == "value_declaration_left" {
                for name in bindings(head, src) {
                    scope.local.insert(name, None);
                }
                continue;
            }
            if head.kind() != "function_declaration_left" {
                continue;
            }
            let (Some(label), Some(patterns), Some(body)) = (
                children(head).find(|v| v.kind() == "identifier"),
                children(head).find(|v| v.kind() == "argument_patterns"),
                decl.child_by_field_name("body"),
            ) else {
                continue;
            };
            let name = &src[label.byte_range()];
            let arity = children(patterns).count();
            let public = !children(head)
                .any(|v| v.kind() == "access_modifier" && &src[v.byte_range()] != "public");
            let hash = digest(format!("{path}:{}:{name}", item.start_byte()).as_bytes());
            let id = format!("function:{}", &hash[..32]);
            let line = item.start_position().row + 1;
            put(
                db,
                false,
                path,
                &id,
                "function",
                name,
                &format!("{module}.{name}"),
                line,
                item.end_position().row + 1,
                col(src, item.start_byte(), item.start_position()),
                col(src, item.end_byte(), item.end_position()),
                &src[head.byte_range()],
                public,
            )?;
            db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
                .execute(params![path, file, id, line])?;
            if !root.has_error() {
                let def = serde_json::to_string(&(module, name, arity))?;
                db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'fs_def',?)")?
                    .execute(params![path, id, def, line])?;
                if (0..decl.child_count()).any(|i| decl.child(i).is_some_and(|c| c.kind() == "rec"))
                {
                    scope.local.insert(name, Some((id.clone(), arity)));
                }
                scope.calls(db, path, &id, src, body, patterns)?;
                scope.local.insert(name, Some((id, arity)));
            }
        }
    }
    Ok(if root.has_error() {
        "F# syntax errors; partial results".into()
    } else {
        String::new()
    })
}

#[derive(Default)]
struct Module {
    providers: usize,
    functions: BTreeMap<String, Option<(String, usize, bool)>>,
}
pub(crate) fn link(db: &Connection) -> Res<()> {
    let mut modules = BTreeMap::<String, Module>::new();
    let mut facts = db.prepare(
        "SELECT r.kind,r.name,s.exported,r.src FROM files f
      JOIN refs r INDEXED BY refs_path ON f.path=r.path JOIN symbols s ON s.id=r.src
      WHERE f.lang='fsharp' AND r.kind IN ('fs_module','fs_def')",
    )?;
    let mut rows = facts.query([])?;
    while let Some(row) = rows.next()? {
        let text = row.get_ref(1)?.as_str()?;
        if row.get_ref(0)?.as_str()? == "fs_module" {
            modules.entry(text.into()).or_default().providers += 1;
        } else {
            let (owner, name, count): (String, String, usize) = serde_json::from_str(text)?;
            modules
                .entry(owner)
                .or_default()
                .functions
                .entry(name)
                .and_modify(|v| *v = None)
                .or_insert(Some((row.get(3)?, count, row.get(2)?)));
        }
    }
    let mut sites=db.prepare("SELECT r.path,r.src,r.name,r.line FROM files f JOIN refs r
      INDEXED BY refs_path ON f.path=r.path WHERE f.lang='fsharp' AND f.error='' AND r.kind='fs_call'")?;
    let mut rows = sites.query([])?;
    let mut emit = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    while let Some(row) = rows.next()? {
        let (sources, name, count): (Vec<String>, String, usize) =
            serde_json::from_str(row.get_ref(2)?.as_str()?)?;
        for source in sources {
            let Some(module) = modules.get(&source) else {
                continue;
            };
            if module.providers != 1 {
                break;
            }
            let Some(candidate) = module.functions.get(&name) else {
                continue;
            };
            let Some((dest, arity, public)) = candidate else {
                break;
            };
            if !public {
                continue;
            }
            if *arity == count {
                emit.execute(params![
                    row.get_ref(0)?.as_str()?,
                    row.get_ref(1)?.as_str()?,
                    dest,
                    row.get_ref(3)?.as_i64()?
                ])?;
            }
            break;
        }
    }
    Ok(())
}
