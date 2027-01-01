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

enum CallFact {
    Deferred(String, usize, &'static str),
    Local {
        qualified: String,
        declaration: usize,
        site: usize,
    },
}

// Inspect top-level statements in source order. A simple let shadows the
// previous receiver only after its initializer. Unit constructor names
// are hypotheses until the file graph proves the referenced struct shape.
fn calls<'a>(
    node: Node<'a>,
    src: &'a str,
    fields: &mut Option<fields::Fields<'a>>,
    prelude_box: bool,
    modules: &HashSet<&str>,
    direct_receivers: bool,
) -> Vec<CallFact> {
    let mut out = Vec::new();
    let Some(params) = node.child_by_field_name("parameters") else {
        return out;
    };
    let Some(body) = node.child_by_field_name("body") else {
        return out;
    };
    let text = |n: Node| &src[n.byte_range()];
    // A single, inline trait bound establishes an obligation, not the
    // concrete method selected at monomorphization.
    // A statement-level attribute can remove the call before compilation.
    // Do not infer this new path form in a potentially configured body.
    let plain = children::eligible(node) && !text(body).contains('#');
    let child_calls = !modules.is_empty() && plain;
    let projections = plain && !text(params).contains('#');
    let mut bounds = HashMap::new();
    if let Some(parameters) = node.child_by_field_name("type_parameters") {
        if node
            .named_children(&mut node.walk())
            .any(|x| x.kind() == "where_clause")
        {
            return out;
        }
        for parameter in parameters.named_children(&mut parameters.walk()) {
            if parameter.kind() != "type_parameter" {
                return out;
            }
            let (Some(name), Some(traits)) = (
                parameter.child_by_field_name("name"),
                parameter.child_by_field_name("bounds"),
            ) else {
                return out;
            };
            if traits.named_child_count() != 1 {
                return out;
            }
            let Some(bound) = traits
                .named_child(0)
                .filter(|n| n.kind() == "type_identifier")
            else {
                return out;
            };
            bounds.insert(text(name), text(bound));
        }
    }
    let mut types = HashMap::new();
    let mut locals = HashSet::new();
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
        if pat.kind() != "identifier" {
            return Vec::new();
        }
        locals.insert(text(pat));
        // The standard Box dereferences to its payload. Do not treat
        // arbitrary generic containers or locally bound Box as transparent.
        if prelude_box
            && bounds.is_empty()
            && ty.kind() == "generic_type"
            && ty
                .child_by_field_name("type")
                .is_some_and(|x| text(x) == "Box")
        {
            if let Some(inner) = ty
                .child_by_field_name("type_arguments")
                .filter(|a| a.named_child_count() == 1)
                .and_then(|a| a.named_child(0))
                .filter(|n| n.kind() == "type_identifier")
            {
                types.insert(text(pat), (text(inner), "rust_box"));
            }
        }
        if direct_receivers && child_calls && projections && ty.kind() == "scoped_type_identifier" {
            if let Some(path) = children::parameter(text(ty), modules) {
                types.insert(text(pat), (path, "rust_child_receiver"));
            }
        }
        if ty.kind() == "type_identifier" {
            if let Some(bound) = bounds.get(text(ty)) {
                types.insert(text(pat), (*bound, "rust_bound"));
            } else if bounds.is_empty() {
                types.insert(text(pat), (text(ty), "rust_receiver"));
            }
        }
    }
    let aliases = if child_calls && text(body).contains("use") {
        let Some(map) = children::aliases(body, src, modules) else {
            return Vec::new();
        };
        map
    } else {
        HashMap::new()
    };
    for statement in body.named_children(&mut body.walk()) {
        if !aliases.is_empty() && statement.kind() == "use_declaration" {
            continue;
        }
        let binding = statement.kind() == "let_declaration";
        let value = if binding {
            statement.child_by_field_name("value")
        } else {
            Some(statement)
        };
        let mut stack: Vec<_> = value.into_iter().collect();
        while let Some(n) = stack.pop() {
            match n.kind() {
                "let_declaration" | "let_condition" | "closure_expression" | "match_expression"
                | "for_expression" | "function_item" | "macro_invocation" | "use_declaration"
                | "struct_item" | "const_item" | "static_item" | "mod_item" | "enum_item"
                | "type_item" => return Vec::new(),
                "call_expression" => {
                    if child_calls {
                        if let Some(f) = n
                            .child_by_field_name("function")
                            .filter(|f| f.kind() == "scoped_identifier")
                        {
                            if let Some((module, member)) = text(f).split_once("::") {
                                let module = aliases.get(module).copied().unwrap_or(module);
                                if modules.contains(module) && resolve::identifier(member) {
                                    out.push(CallFact::Deferred(
                                        format!("{module}::{member}"),
                                        f.start_position().row + 1,
                                        "rust_child_call",
                                    ));
                                }
                            }
                        }
                    }
                    // Trait::method(param) names the contract, but the
                    // first argument can also prove one concrete body.
                    if let (Some(f), Some(arg)) = (
                        n.child_by_field_name("function")
                            .filter(|f| f.kind() == "scoped_identifier"),
                        n.child_by_field_name("arguments")
                            .and_then(|a| a.named_child(0))
                            .filter(|a| a.kind() == "identifier"),
                    ) {
                        if let (Some(&(ty, "rust_receiver")), Some(owner), Some(method)) = (
                            types.get(text(arg)),
                            f.child_by_field_name("path")
                                .filter(|p| p.kind() == "identifier"),
                            f.child_by_field_name("name"),
                        ) {
                            out.push(CallFact::Deferred(
                                format!("{ty}::{}::{}", text(owner), text(method)),
                                f.start_position().row + 1,
                                "rust_ufcs",
                            ));
                        }
                    }
                    if let Some(f) = n
                        .child_by_field_name("function")
                        .filter(|v| v.kind() == "field_expression")
                    {
                        if let (Some(recv), Some(method)) = (
                            f.child_by_field_name("value"),
                            f.child_by_field_name("field"),
                        ) {
                            if let Some(&(ty, relation)) = types.get(text(recv)) {
                                let mut key = format!("{ty}::{}", text(method));
                                if relation == "rust_child_receiver" {
                                    let Some(args) = n.child_by_field_name("arguments") else {
                                        continue;
                                    };
                                    let arity = args
                                        .named_children(&mut args.walk())
                                        .filter(|v| !v.is_extra())
                                        .count();
                                    key.push_str(&format!("/{arity}"));
                                }
                                out.push(CallFact::Deferred(
                                    key,
                                    f.start_position().row + 1,
                                    relation,
                                ));
                            } else if projections
                                && matches!(recv.kind(), "field_expression" | "call_expression")
                            {
                                if let Some(root) = node.parent().filter(|n| !n.has_error()) {
                                    let index = fields
                                        .get_or_insert_with(|| fields::Fields::new(root, src));
                                    if let Some((qualified, declaration)) =
                                        index.target(n, recv, &types)
                                    {
                                        out.push(CallFact::Local {
                                            qualified,
                                            declaration,
                                            site: f.start_position().row + 1,
                                        });
                                    }
                                }
                            }
                        }
                    }
                }
                _ => {}
            }
            stack.extend(n.named_children(&mut n.walk()));
        }
        if binding {
            let Some(pat) = statement.child_by_field_name("pattern") else {
                return Vec::new();
            };
            if pat.kind() == "_" {
                continue;
            }
            if pat.kind() != "identifier" || statement.child_by_field_name("alternative").is_some()
            {
                return Vec::new();
            }
            let key = text(pat);
            types.remove(key);
            if statement.child_by_field_name("type").is_none() {
                if let Some(init) =
                    value.filter(|x| x.kind() == "identifier" && !locals.contains(text(*x)))
                {
                    types.insert(key, (text(init), "rust_unit_call"));
                }
            }
            locals.insert(key);
        }
    }
    if !aliases.is_empty() {
        // A local import can change trait lookup too. Do not opt these
        // bodies into the independent receiver and contract solvers.
        out.retain(|fact| matches!(fact, CallFact::Deferred(_, _, "rust_child_call")));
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

// These are coordinates in the kernel's UTF-16 convention, not byte
// offsets. Keep them only until the same-file syntax tree is available.
pub type Site<'a> = (&'a str, &'a str, &'a str, u32, usize);

pub(super) mod children;
mod fields;
mod locals;

pub fn supplement(db: &Connection, path: &str, src: &str, sites: &[Site<'_>]) -> Res<()> {
    if sites.is_empty()
        && !src.contains("use ")
        && !src.contains('.')
        && !src.contains("impl ")
        && !src.contains("struct")
        && !src.contains("mod")
        && !src.contains("pub")
    {
        return Ok(());
    }
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_rust::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Rust parser stopped")?;
    let root = tree.root_node();
    locals::capture(db, path, src, root, sites)?;
    let modules = children::declarations(db, path, src, root)?;
    // A by-value trait method in scope can win before auto-borrowing
    // for an inherent &self method. Do not guess through trait imports.
    let direct_receivers = !modules.is_empty()
        && !root.named_children(&mut root.walk()).any(|n| {
            matches!(
                n.kind(),
                "trait_item"
                    | "use_declaration"
                    | "extern_crate_declaration"
                    | "macro_invocation"
                    | "macro_definition"
            ) || n.kind() == "impl_item" && n.child_by_field_name("trait").is_some()
        });
    let text = |n: Node| &src[n.byte_range()];
    let mut insert = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,?,?)")?;
    let mut lookup = db.prepare_cached(
        "SELECT min(id) FROM symbols WHERE path=? AND q=? AND start=? HAVING count(*)=1",
    )?;
    let mut fields = None;
    let prelude_box = src.contains("Box")
        && !src.contains("no_implicit_prelude")
        && !src.contains("no_std")
        && !root.named_children(&mut root.walk()).any(|n| {
            let item = text(n);
            n.child_by_field_name("name")
                .is_some_and(|name| text(name) == "Box")
                || (n.kind() == "use_declaration" && (item.contains("Box") || item.contains('*')))
        });
    for n in root.named_children(&mut root.walk()) {
        if n.has_error() {
            continue;
        }
        let line = n.start_position().row + 1;
        match n.kind() {
            "struct_item"
                if n.child_by_field_name("body").is_none()
                    && n.child_by_field_name("type_parameters").is_none() =>
            {
                let Some(name) = n.child_by_field_name("name") else {
                    continue;
                };
                let mut ids = lookup.query(params![path, text(name), line])?;
                if let Some(id) = ids.next()? {
                    insert.execute(params![
                        path,
                        id.get::<_, String>(0)?,
                        text(name),
                        "rust_unit",
                        line
                    ])?;
                }
            }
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
                let refs = calls(n, src, &mut fields, prelude_box, &modules, direct_receivers);
                if refs.is_empty() {
                    continue;
                }
                let mut ids = lookup.query(params![path, text(name), line])?;
                if let Some(id) = ids.next()? {
                    let caller = id.get_ref(0)?.as_str()?;
                    for fact in refs {
                        match fact {
                            CallFact::Local {
                                qualified,
                                declaration,
                                site,
                            } => {
                                // This proof depends only on this file. Keep multiplicity
                                // and publish in the same savepoint as its declarations.
                                db.prepare_cached(
                                    "INSERT INTO edges SELECT ?1,?2,min(id),'calls',?3,0
                                     FROM symbols INDEXED BY sym_q
                                     WHERE path=?1 AND q=?4 AND start=?5 AND kind='method'
                                     HAVING count(*)=1",
                                )?
                                .execute(params![
                                    path,
                                    caller,
                                    site,
                                    qualified,
                                    declaration
                                ])?;
                            }
                            CallFact::Deferred(target, site, relation) => {
                                insert.execute(params![path, caller, target, relation, site])?;
                            }
                        }
                    }
                }
            }
            "impl_item" => {
                let (Some(ty), contract, Some(body)) = (
                    n.child_by_field_name("type"),
                    n.child_by_field_name("trait"),
                    n.child_by_field_name("body"),
                ) else {
                    continue;
                };
                // A reference or specialization identifies the trait
                // declaration but cannot justify concrete UFCS dispatch.
                let restricted = ty.kind() != "type_identifier";
                let mut ty = ty;
                if restricted {
                    if contract.is_none() {
                        continue;
                    }
                    for layer in ["reference_type", "generic_type"] {
                        if ty.kind() == layer {
                            if let Some(base) = ty.child_by_field_name("type") {
                                ty = base
                            }
                        }
                    }
                }
                if ty.kind() != "type_identifier"
                    || contract.is_some_and(|c| c.kind() != "type_identifier")
                {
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
                        if let Some(contract) = contract {
                            insert.execute(params![
                                path,
                                id.get::<_, String>(0)?,
                                format!("{}::{}", text(contract), text(name)),
                                if restricted {
                                    "rust_contract"
                                } else {
                                    "rust_override"
                                },
                                start
                            ])?;
                        } else if n.child_by_field_name("type_parameters").is_none()
                            && m.child_by_field_name("parameters")
                                .and_then(|p| p.named_child(0))
                                .is_some_and(|v| text(v) == "&self")
                        {
                            insert.execute(params![
                                path,
                                id.get::<_, String>(0)?,
                                q,
                                "rust_inherent",
                                start
                            ])?;
                        }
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
        WHERE r.kind IN ('rust_receiver','rust_unit_call','rust_bound','rust_override','rust_contract','implements','rust_box','rust_ufcs')",
    )?;
    let mut rows = refs.query([])?;
    let mut candidates=db.prepare_cached("
        WITH scope(path,name) AS (
           SELECT ?1,?2 UNION SELECT target,name FROM bindings WHERE path=?1 AND alias=?2
        ), types AS MATERIALIZED (
           SELECT s.id,s.q,s.path FROM scope b CROSS JOIN symbols s INDEXED BY sym_q ON s.path=b.path AND s.q=b.name
           WHERE (CASE WHEN ?3 IN ('rust_receiver','rust_unit_call') THEN s.kind IN ('struct','enum','union') ELSE s.kind='trait' END)
        ), owner AS (SELECT * FROM types WHERE (SELECT count(*) FROM types)=1)
        SELECT id FROM owner WHERE ?4=''
        UNION SELECT m.id FROM owner t CROSS JOIN symbols m INDEXED BY sym_q ON m.path=t.path AND m.q=t.q||'::'||?4
           WHERE ?4<>'' AND m.kind='method' AND (?3!='rust_unit_call' OR EXISTS(
             SELECT 1 FROM refs u WHERE u.path=t.path AND u.src=t.id AND u.kind='rust_unit'))")?;
    // Restrict disambiguation to same-file receiver and contract
    // declarations. Competing receiver shapes need a coercion solver.
    let mut concrete=db.prepare_cached(
        "INSERT INTO edges
         SELECT ?1,?2,min(m.id),'calls',?3,1
         FROM symbols m INDEXED BY sym_q
         JOIN refs r ON r.src=m.id AND r.path=m.path
         WHERE m.path=?1 AND m.q=?4||'::'||?5 AND m.kind='method'
           AND (SELECT count(*) FROM symbols s WHERE s.path=?1 AND s.q=?4 AND s.kind IN ('struct','enum','union'))=1
           AND NOT EXISTS (SELECT 1 FROM bindings b WHERE b.path=?1 AND b.alias IN (?4,?6))
           AND ((?6='' AND r.kind='rust_inherent' AND NOT EXISTS (
                 SELECT 1 FROM symbols x WHERE x.path=m.path AND x.q=m.q AND x.kind='method'
                 AND x.sig NOT LIKE '(&self)%' AND x.sig NOT LIKE '(&self,%'))
             OR (?6!='' AND r.kind='rust_override' AND r.name=?6||'::'||?5
                AND (m.sig LIKE '(&self)%' OR m.sig LIKE '(&self,%')
                AND (SELECT count(*) FROM symbols s WHERE s.path=?1 AND s.q=?6 AND s.kind='trait')=1))
         HAVING count(*)=1",
    )?;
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
        if matches!(kind.as_str(), "rust_ufcs" | "rust_box") {
            let (contract, member) = method.split_once("::").unwrap_or(("", method));
            concrete.execute(params![
                path,
                row.get_ref(1)?.as_str()?,
                row.get::<_, i64>(4)?,
                ty,
                member,
                contract
            ])?;
            continue;
        }
        let mut hits = candidates.query(params![path, ty, kind, method])?;
        let Some(first) = hits.next()? else {
            continue;
        };
        let dst: String = first.get(0)?;
        if hits.next()?.is_some() {
            if kind == "rust_receiver" {
                concrete.execute(params![
                    path,
                    row.get_ref(1)?.as_str()?,
                    row.get::<_, i64>(4)?,
                    ty,
                    method,
                    ""
                ])?;
            }
        } else {
            let edge = if kind == "rust_bound" {
                "needs"
            } else if matches!(kind.as_str(), "rust_receiver" | "rust_unit_call") {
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
