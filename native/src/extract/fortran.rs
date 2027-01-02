//! Free-form module procedures. Resolve USE association from indexed source,
//! never from ambient .mod files or the compiler's search path.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl DoubleEndedIterator<Item = Node<'_>> {
    (0..n.named_child_count())
        .filter_map(move |i| n.named_child(i))
        .filter(|n| !n.is_extra())
}
fn key(n: Node<'_>, src: &str) -> String {
    src[n.byte_range()].to_ascii_lowercase()
}
fn column(src: &str, at: usize, p: tree_sitter::Point) -> usize {
    src[at - p.column..at].encode_utf16().count()
}

type Target = (String, String);

#[derive(Default)]
struct Scope {
    hidden: BTreeSet<String>,
    local: BTreeMap<String, String>,
    named: BTreeMap<String, BTreeSet<Target>>,
    // A rename without ONLY excludes the original spelling.
    wildcard: Vec<(String, BTreeSet<String>)>,
}
impl Scope {
    fn read(node: Node<'_>, src: &str, owner: &str) -> Self {
        let mut scope = Scope::default();
        for n in children(node) {
            match n.kind() {
                "internal_procedures" => {
                    for (_, _, label) in procedures(node) {
                        scope.local.insert(key(label, src), owner.to_owned());
                    }
                }
                "function_statement" | "subroutine_statement" => {
                    for group in
                        children(n).filter(|c| matches!(c.kind(), "parameters" | "function_result"))
                    {
                        scope.hidden.extend(children(group).map(|id| key(id, src)));
                    }
                }
                "variable_declaration" | "variable_modification" => {
                    let mut cursor = n.walk();
                    for mut d in n.children_by_field_name("declarator", &mut cursor) {
                        while d.kind() != "identifier" {
                            let Some(first) = children(d).next() else {
                                break;
                            };
                            d = first;
                        }
                        scope.hidden.insert(key(d, src));
                    }
                }
                "use_statement" => {
                    let Some(name) = children(n).find(|c| c.kind() == "module_name") else {
                        continue;
                    };
                    let mut module = key(name, src);
                    let prefix = src[n.start_byte()..name.start_byte()].to_ascii_lowercase();
                    if prefix.contains("intrinsic") && !prefix.contains("non_intrinsic") {
                        module.insert(0, '@');
                    }
                    let only = children(n).find(|c| c.kind() == "included_items");
                    let mut renamed = BTreeSet::new();
                    for item in children(only.unwrap_or(n)) {
                        let (local, remote) = match item.kind() {
                            "identifier" => (key(item, src), key(item, src)),
                            "use_alias" => {
                                let (Some(a), Some(b)) = (item.named_child(0), item.named_child(1))
                                else {
                                    continue;
                                };
                                renamed.insert(key(b, src));
                                (key(a, src), key(b, src))
                            }
                            _ => continue,
                        };
                        scope
                            .named
                            .entry(local)
                            .or_default()
                            .insert((module.clone(), remote));
                    }
                    if only.is_none() {
                        scope.wildcard.push((module, renamed));
                    }
                }
                _ => {}
            }
        }
        scope
    }

    fn imports(&self, name: &str) -> BTreeSet<Target> {
        let mut targets = self.named.get(name).cloned().unwrap_or_default();
        for (module, excluded) in &self.wildcard {
            if !excluded.contains(name) {
                targets.insert((module.clone(), name.into()));
            }
        }
        targets
    }
}

fn procedures(unit: Node<'_>) -> impl Iterator<Item = (Node<'_>, Node<'_>, Node<'_>)> {
    children(unit)
        .filter(|v| v.kind() == "internal_procedures")
        .flat_map(children)
        .filter(|v| matches!(v.kind(), "function" | "subroutine"))
        .filter_map(|proc| {
            let head = children(proc).next()?;
            Some((proc, head, head.child_by_field_name("name")?))
        })
}

// Nearest scoping unit wins. An unresolved binding still hides host names.
fn resolve(scopes: &[&Scope], name: &str) -> Option<(Target, bool)> {
    for scope in scopes.iter().rev() {
        if scope.hidden.contains(name) {
            return None;
        }
        let targets = scope.imports(name);
        if let Some(owner) = scope.local.get(name) {
            return targets
                .is_empty()
                .then(|| ((owner.clone(), name.into()), true));
        }
        if !targets.is_empty() {
            return (targets.len() == 1).then(|| (targets.into_iter().next().unwrap(), false));
        }
    }
    None
}

fn calls(
    db: &Connection,
    path: &str,
    id: &str,
    src: &str,
    proc: Node<'_>,
    scopes: &[&Scope],
) -> Res<()> {
    let mut stack: Vec<_> = children(proc).rev().collect();
    let mut insert = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'fort_call',?)")?;
    while let Some(n) = stack.pop() {
        match n.kind() {
            // Inner scopes can rebind a procedure name to an array or dummy.
            "internal_procedures"
            | "block_construct"
            | "associate_statement"
            | "select_type_statement"
            | "select_rank_statement"
            | "interface"
            | "variable_declaration"
            | "variable_modification"
            | "function_statement"
            | "subroutine_statement" => continue,
            "call_expression" | "subroutine_call" => {
                let sub = n.kind() == "subroutine_call";
                let Some(callee) = children(n).next().filter(|v| v.kind() == "identifier") else {
                    stack.extend(children(n).rev());
                    continue;
                };
                let name = key(callee, src);
                if let Some(target) = resolve(scopes, &name) {
                    let args = children(n).find(|c| c.kind() == "argument_list");
                    let arity = args.map_or(0, |v| children(v).count());
                    let site = serde_json::to_string(&(target, sub, arity))?;
                    insert.execute(params![path, id, site, callee.start_position().row + 1])?;
                }
            }
            _ => {}
        }
        stack.extend(children(n).rev());
    }
    Ok(())
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_fortran::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Fortran parser stopped")?;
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
    let bad = root.has_error() || src.lines().any(|line| line.trim_start().starts_with('#'));
    for unit in children(root).filter(|n| n.kind() == "module") {
        let Some(name) = children(unit)
            .find(|v| v.kind() == "module_statement")
            .and_then(|v| children(v).find(|c| c.kind() == "name"))
        else {
            continue;
        };
        let module = key(name, src);
        db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'fort_module',?)")?
            .execute(params![path, file, module, name.start_position().row + 1])?;
        let mut default = true;
        let mut visibility = BTreeMap::new();
        for access in
            children(unit).filter(|v| matches!(v.kind(), "private_statement" | "public_statement"))
        {
            let public = access.kind() == "public_statement";
            if children(access).next().is_none() {
                default = public;
            }
            for item in children(access).filter(|v| v.kind() == "identifier") {
                visibility.insert(key(item, src), public);
            }
        }
        let host = Scope::read(unit, src, &module);
        let write = |proc: Node<'_>,
                     head: Node<'_>,
                     label: Node<'_>,
                     parent: &str,
                     owner: &str,
                     prefix: &str,
                     public: bool|
         -> Res<(String, String)> {
            let member = key(label, src);
            let spelling = &src[label.byte_range()];
            let hash = digest(format!("{path}:{}:{member}", proc.start_byte()).as_bytes());
            let id = format!("function:{}", &hash[..32]);
            let line = proc.start_position().row + 1;
            let qualified = format!("{prefix}::{spelling}");
            put(
                db,
                false,
                path,
                &id,
                "function",
                spelling,
                &qualified,
                line,
                proc.end_position().row + 1,
                column(src, proc.start_byte(), proc.start_position()),
                column(src, proc.end_byte(), proc.end_position()),
                src[head.byte_range()].trim_end(),
                public,
            )?;
            db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
                .execute(params![path, parent, id, line])?;
            if !bad {
                let arity = head
                    .child_by_field_name("parameters")
                    .map_or(0, |v| children(v).count());
                let def =
                    serde_json::to_string(&((owner, member), proc.kind() == "subroutine", arity))?;
                db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'fort_def',?)")?
                    .execute(params![path, id, def, line])?;
            }
            Ok((id, qualified))
        };
        for (proc, head, label) in procedures(unit) {
            let public = *visibility.get(&key(label, src)).unwrap_or(&default);
            let (id, qualified) = write(
                proc,
                head,
                label,
                &file,
                &module,
                &src[name.byte_range()],
                public,
            )?;
            if bad {
                continue;
            }
            let scope = Scope::read(proc, src, &id);
            calls(db, path, &id, src, proc, &[&host, &scope])?;
            // An internal procedure belongs to its containing procedure,
            // not the module's public namespace.
            for (inner, head, label) in procedures(proc) {
                let (nested, _) = write(inner, head, label, &id, &id, &qualified, false)?;
                let child = Scope::read(inner, src, &nested);
                calls(db, path, &nested, src, inner, &[&host, &scope, &child])?;
            }
        }
    }
    Ok(if bad {
        "Fortran syntax errors or preprocessing required; partial results".into()
    } else {
        String::new()
    })
}

pub(crate) fn link(db: &Connection) -> Res<()> {
    let mut modules = BTreeSet::new();
    let mut duplicates = BTreeSet::new();
    let mut defs = BTreeMap::new();
    let mut facts=db.prepare("SELECT r.kind,r.name,s.exported,r.src FROM files f JOIN refs r INDEXED BY refs_path ON f.path=r.path JOIN symbols s ON s.id=r.src WHERE f.lang='fortran' AND r.kind IN ('fort_module','fort_def')")?;
    let mut rows = facts.query([])?;
    while let Some(row) = rows.next()? {
        let text = row.get_ref(1)?.as_str()?;
        if row.get_ref(0)?.as_str()? == "fort_module" {
            if !modules.insert(text.to_owned()) {
                duplicates.insert(text.to_owned());
            }
        } else {
            let (target, sub, arity): (Target, bool, usize) = serde_json::from_str(text)?;
            let def = (row.get::<_, String>(3)?, row.get::<_, bool>(2)?, sub, arity);
            defs.entry(target)
                .and_modify(|slot| *slot = None)
                .or_insert(Some(def));
        }
    }
    let mut sites=db.prepare("SELECT r.path,r.src,r.name,r.line FROM files f JOIN refs r INDEXED BY refs_path ON f.path=r.path WHERE f.lang='fortran' AND f.error='' AND r.kind='fort_call'")?;
    let mut rows = sites.query([])?;
    let mut emit = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    while let Some(row) = rows.next()? {
        let ((target, inside), sub, count): ((Target, bool), bool, usize) =
            serde_json::from_str(row.get_ref(2)?.as_str()?)?;
        if let Some(Some((id, public, is_sub, arity))) = defs.get(&target) {
            if !duplicates.contains(&target.0)
                && (inside || *public)
                && *is_sub == sub
                && *arity == count
            {
                emit.execute(params![
                    row.get_ref(0)?.as_str()?,
                    row.get_ref(1)?.as_str()?,
                    id,
                    row.get_ref(3)?.as_i64()?
                ])?;
            }
        }
    }
    Ok(())
}
