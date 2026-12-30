// The kernel preserves imported paths, but not their local aliases. Recover
// file-scope aliases and explicit receiver types without altering kernel IDs.
use crate::*;
use std::collections::HashMap;
use tree_sitter::Node;

fn uses(node: Node, src: &str) -> Vec<(String, String)> {
    let mut out = Vec::new();
    let mut stack = vec![(node, String::new())];
    let text = |n: Node| &src[n.byte_range()];
    while let Some((n, prefix)) = stack.pop() {
        let get = |key| n.child_by_field_name(key);
        match n.kind() {
            "scoped_use_list" => {
                if let (Some(p), Some(list)) = (get("path"), get("list")) {
                    stack.push((list, format!("{prefix}{}::", text(p))));
                }
            }
            "use_list" => {
                for item in n.named_children(&mut n.walk()) {
                    stack.push((item, prefix.clone()));
                }
            }
            "use_as_clause" => {
                if let (Some(p), Some(alias)) = (get("path"), get("alias")) {
                    if text(alias) != "_" {
                        out.push((format!("{prefix}{}", text(p)), text(alias).to_owned()));
                    }
                }
            }
            "scoped_identifier" | "identifier" => {
                let name = text(n);
                out.push((
                    format!("{prefix}{name}"),
                    name.rsplit("::").next().unwrap().to_owned(),
                ));
            }
            _ => {}
        }
    }
    out
}

// Without type checking, do not propagate a parameter type into nested
// scopes or past binding constructs that may shadow it.
fn calls(node: Node, src: &str) -> Vec<(String, usize)> {
    let mut out = Vec::new();
    let Some(params) = node.child_by_field_name("parameters") else {
        return out;
    };
    let Some(body) = node.child_by_field_name("body") else {
        return out;
    };
    if node.child_by_field_name("type_parameters").is_some() {
        return out;
    }
    let text = |n: Node| &src[n.byte_range()];
    let mut types = HashMap::new();
    for arg in params.named_children(&mut params.walk()) {
        let Some(pat) = arg.child_by_field_name("pattern") else {
            continue;
        };
        let Some(mut ty) = arg.child_by_field_name("type") else {
            continue;
        };
        if ty.kind() == "reference_type" {
            let Some(inner) = ty.child_by_field_name("type") else {
                continue;
            };
            ty = inner;
        }
        if pat.kind() == "identifier" && ty.kind() == "type_identifier" {
            types.insert(text(pat), text(ty));
        }
    }
    if types.is_empty() {
        return out;
    }
    let mut stack = vec![body];
    while let Some(n) = stack.pop() {
        match n.kind() {
            "let_declaration" | "let_condition" | "closure_expression" | "match_expression"
            | "for_expression" | "function_item" | "macro_invocation" => return Vec::new(),
            "call_expression" => {
                if let Some(f) = n
                    .child_by_field_name("function")
                    .filter(|v| v.kind() == "field_expression")
                {
                    if let (Some(recv), Some(method)) = (
                        f.child_by_field_name("value"),
                        f.child_by_field_name("field"),
                    ) {
                        if let Some(ty) = types.get(text(recv)) {
                            out.push((
                                format!("{ty}::{}", text(method)),
                                f.start_position().row + 1,
                            ));
                        }
                    }
                }
            }
            _ => {}
        }
        stack.extend(n.named_children(&mut n.walk()));
    }
    out
}

// An inline module owns its imports. Normalize calls only in its own
// functions, never install these names as file-wide bindings.
fn inline_module(db: &Connection, path: &str, src: &str, body: Node) -> Res<()> {
    let mut aliases: HashMap<String, Option<String>> = HashMap::new();
    for n in body
        .named_children(&mut body.walk())
        .filter(|n| n.kind() == "use_declaration")
    {
        if let Some(arg) = n.child_by_field_name("argument") {
            for (full, alias) in uses(arg, src) {
                aliases
                    .entry(alias)
                    .and_modify(|v| *v = None)
                    .or_insert(Some(full));
            }
        }
    }
    let mut resolve=db.prepare_cached("UPDATE refs SET name=?1 WHERE path=?2 AND kind='calls' AND name=?3
        AND src IN (SELECT id FROM symbols WHERE path=?2 AND start=?4 AND col=?5 AND kind='function')")?;
    for n in body
        .named_children(&mut body.walk())
        .filter(|n| n.kind() == "function_item")
    {
        let start = n.start_position();
        let col = src[n.start_byte() - start.column..n.start_byte()]
            .encode_utf16()
            .count();
        for (alias, full) in &aliases {
            let Some(full) = full.as_ref().filter(|v| v.starts_with("crate::")) else {
                continue;
            };
            resolve.execute(params![full, path, alias, start.row + 1, col])?;
        }
    }
    Ok(())
}

// For ordinary file modules, one super denotes the containing directory.
// Stop at src; never make a path outside the current crate.
fn canonical_import(path: &str, full: String) -> Option<String> {
    if full.starts_with("crate::") {
        return Some(full);
    }
    if !full.starts_with("super::") {
        return None;
    }
    let file = Path::new(path);
    let base = file.ancestors().find(|p| p.ends_with("src"))?;
    let mut module = file.parent()?.strip_prefix(base).ok()?.to_owned();
    if file.file_name()? != "mod.rs" {
        module.push(file.file_stem()?);
    }
    let mut rest = full.as_str();
    while let Some(next) = rest.strip_prefix("super::") {
        if !module.pop() {
            return None;
        }
        rest = next;
    }
    let mut result = String::from("crate::");
    for part in module.iter() {
        result.push_str(part.to_str()?);
        result.push_str("::");
    }
    result.push_str(rest);
    Some(result)
}

pub fn supplement(db: &Connection, path: &str, src: &str) -> Res<()> {
    if !src.contains("use ") && !src.contains('.') && !src.contains("impl ") {
        return Ok(());
    }
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_rust::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Rust parser stopped")?;
    let root = tree.root_node();
    let text = |n: Node| &src[n.byte_range()];
    let mut insert = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,?,?)")?;
    let mut lookup = db.prepare_cached(
        "SELECT min(id) FROM symbols WHERE path=? AND q=? AND start=? HAVING count(*)=1",
    )?;
    for n in root.named_children(&mut root.walk()) {
        if n.has_error() {
            continue;
        }
        let line = n.start_position().row + 1;
        match n.kind() {
            "mod_item" => {
                if let Some(body) = n.child_by_field_name("body") {
                    inline_module(db, path, src, body)?;
                }
            }
            "use_declaration" => {
                if let Some(arg) = n.child_by_field_name("argument") {
                    for (full, alias) in uses(arg, src) {
                        if let Some(full) = canonical_import(path, full) {
                            insert.execute(params![
                                path,
                                format!("file:{path}"),
                                format!("{full} as {alias}"),
                                "rust_use",
                                line
                            ])?;
                        }
                    }
                }
            }
            "function_item" => {
                let Some(name) = n.child_by_field_name("name") else {
                    continue;
                };
                let refs = calls(n, src);
                if refs.is_empty() {
                    continue;
                }
                let mut ids = lookup.query(params![path, text(name), line])?;
                if let Some(id) = ids.next()? {
                    for (target, site) in refs {
                        insert.execute(params![
                            path,
                            id.get::<_, String>(0)?,
                            target,
                            "rust_receiver",
                            site
                        ])?;
                    }
                }
            }
            "impl_item" => {
                let (Some(ty), Some(contract), Some(body)) = (
                    n.child_by_field_name("type"),
                    n.child_by_field_name("trait"),
                    n.child_by_field_name("body"),
                ) else {
                    continue;
                };
                if ty.kind() != "type_identifier" || contract.kind() != "type_identifier" {
                    continue;
                }
                for m in body
                    .named_children(&mut body.walk())
                    .filter(|v| v.kind() == "function_item")
                {
                    let Some(name) = m.child_by_field_name("name") else {
                        continue;
                    };
                    let q = format!("{}::{}", text(ty), text(name));
                    let start = m.start_position().row + 1;
                    let mut ids = lookup.query(params![path, q, start])?;
                    if let Some(id) = ids.next()? {
                        insert.execute(params![
                            path,
                            id.get::<_, String>(0)?,
                            format!("{}::{}", text(contract), text(name)),
                            "rust_override",
                            start
                        ])?;
                    }
                }
            }
            _ => {}
        }
    }
    Ok(())
}

// Resolve the type first. A same-named method in a different module, a
// generic parameter, or an ambiguous import cannot establish dispatch.
pub fn relations(db: &Connection) -> Res<()> {
    let mut refs = db.prepare(
        "SELECT r.path,r.src,r.name,r.kind,r.line FROM refs r
        JOIN files f ON f.path=r.path AND f.lang='rust'
        WHERE r.kind IN ('rust_receiver','rust_override','implements')",
    )?;
    let mut rows = refs.query([])?;
    let mut candidates=db.prepare_cached("
        WITH scope(path,name) AS (
           SELECT ?1,?2 UNION SELECT target,name FROM bindings WHERE path=?1 AND alias=?2
        ), types AS MATERIALIZED (
           SELECT s.id,s.q,s.path FROM scope b CROSS JOIN symbols s INDEXED BY sym_q ON s.path=b.path AND s.q=b.name
           WHERE (CASE WHEN ?3='rust_receiver' THEN s.kind IN ('struct','enum','union') ELSE s.kind='trait' END)
        ), owner AS (SELECT * FROM types WHERE (SELECT count(*) FROM types)=1)
        SELECT id FROM owner WHERE ?4=''
        UNION SELECT m.id FROM owner t CROSS JOIN symbols m INDEXED BY sym_q ON m.path=t.path AND m.q=t.q||'::'||?4
           WHERE ?4<>'' AND m.kind='method'")?;
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,1)")?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let name: String = row.get(2)?;
        let kind: String = row.get(3)?;
        let (ty, method) = if kind == "implements" {
            (name.as_str(), "")
        } else {
            let Some(pair) = name.split_once("::") else {
                continue;
            };
            pair
        };
        let mut hits = candidates.query(params![path, ty, kind, method])?;
        let Some(first) = hits.next()? else {
            continue;
        };
        let dst: String = first.get(0)?;
        if hits.next()?.is_none() {
            let edge = if kind == "rust_receiver" {
                "calls"
            } else {
                "implements"
            };
            insert.execute(params![
                path,
                row.get::<_, String>(1)?,
                dst,
                edge,
                row.get::<_, i64>(4)?
            ])?;
        }
    }
    Ok(())
}
