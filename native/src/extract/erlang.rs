// Kernel references also include inferred OTP dispatch, and its import
// signatures may be truncated. Keep literal call sites separate from both.
use super::*;
use std::collections::{HashMap, HashSet};
use tree_sitter::Node;

fn atom<'a>(n: Node<'_>, field: &str, src: &'a str) -> Option<&'a str> {
    let n = n.child_by_field_name(field)?;
    if n.kind() != "atom" {
        return None;
    }
    let raw = &src[n.byte_range()];
    let name = raw
        .strip_prefix('\'')
        .and_then(|s| s.strip_suffix('\''))
        .unwrap_or(raw);
    (!name.is_empty() && !name.contains([':', '/', '\\'])).then_some(name)
}

fn signature(n: Node<'_>, field: &str, src: &str) -> Option<String> {
    let name = atom(n, field, src)?;
    let args = n.child_by_field_name("args")?;
    let count = args
        .children_by_field_name("args", &mut args.walk())
        .count();
    Some(format!("{name}/{count}"))
}

pub(super) fn capture(db: &Connection, path: &str, src: &str) -> Res<()> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_erlang::LANGUAGE.into())?;
    let tree = parser
        .parse(src, None)
        .ok_or("missing Erlang syntax tree")?;
    let root = tree.root_node();
    let forms: Vec<_> = root.named_children(&mut root.walk()).collect();
    if root.has_error() || forms.iter().any(|f| f.kind().starts_with("pp_")) {
        return Ok(());
    }
    let mut modules = forms.iter().filter(|n| n.kind() == "module_attribute");
    let Some(owner) = modules.next().and_then(|n| atom(*n, "name", src)) else {
        return Ok(());
    };
    if modules.next().is_some() {
        return Ok(());
    }

    let mut imports = HashMap::new();
    let mut exports = HashSet::new();
    let mut bodies = Vec::new();
    for form in forms {
        match form.kind() {
            "export_attribute" | "import_attribute" => {
                for fa in form.children_by_field_name("funs", &mut form.walk()) {
                    let Some(name) = atom(fa, "fun", src) else {
                        continue;
                    };
                    let Some(value) = fa
                        .child_by_field_name("arity")
                        .and_then(|a| a.child_by_field_name("value"))
                    else {
                        continue;
                    };
                    let Ok(count) = src[value.byte_range()].parse::<u8>() else {
                        continue;
                    };
                    let key = format!("{name}/{count}");
                    if form.kind() == "export_attribute" {
                        exports.insert(key);
                    } else {
                        imports
                            .entry(key)
                            .and_modify(|m| *m = None)
                            .or_insert(atom(form, "module", src));
                    }
                }
            }
            "fun_decl" => {
                if let Some(clause) = form.child_by_field_name("clause") {
                    if let Some(key) = signature(clause, "name", src) {
                        bodies.push((key, clause));
                    }
                }
            }
            _ => {}
        }
    }
    let mut record = db.prepare_cached(
        "INSERT INTO refs SELECT path,min(id),?3,?4,?5 FROM symbols
         WHERE path=?1 AND q=?2 AND kind='function' GROUP BY path HAVING count(*)=1",
    )?;
    for (key, _) in &bodies {
        imports.remove(key);
        if exports.remove(key) {
            let q = format!("{owner}::{key}");
            record.execute(params![path, q, owner, "erl_export", 0])?;
        }
    }
    for (key, clause) in bodies {
        let caller = format!("{owner}::{key}");
        let mut pending = vec![clause];
        while let Some(n) = pending.pop() {
            if n.kind() == "macro_call_expr" {
                continue;
            }
            pending.extend(n.named_children(&mut n.walk()));
            if n.kind() != "call" {
                continue;
            }
            let Some(sig) = signature(n, "expr", src) else {
                continue;
            };
            let target = match n.parent().filter(|p| p.kind() == "remote") {
                Some(remote) => remote
                    .child_by_field_name("module")
                    .and_then(|m| atom(m, "module", src)),
                None => imports.get(&sig).copied().flatten(),
            };
            if let Some(module) = target {
                let name = format!("{module}::{sig}");
                record.execute(params![
                    path,
                    caller,
                    name,
                    "erl_remote",
                    n.start_position().row + 1
                ])?;
            }
        }
    }
    Ok(())
}

pub(crate) fn link(db: &Connection) -> Res<()> {
    // Resolve against the complete manifest: even a second provider that
    // doesn't export this arity makes the module ambiguous.
    db.execute_batch(
        "WITH providers AS (
           SELECT s.name,min(s.path) AS path
           FROM files f CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
           WHERE f.lang='erlang' AND f.path GLOB '*.erl' AND s.kind='namespace'
           GROUP BY s.name HAVING count(*)=1
         ), targets AS (
           SELECT s.q,s.id FROM providers p
           JOIN refs e INDEXED BY refs_path ON e.path=p.path AND e.kind='erl_export' AND e.name=p.name
           JOIN symbols s ON s.id=e.src AND s.path=p.path AND s.exported=1
         )
         INSERT INTO edges
         SELECT r.path,r.src,t.id,'calls',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN targets t ON t.q=r.name
         WHERE f.lang='erlang' AND r.kind='erl_remote';"
    )?;
    Ok(())
}
