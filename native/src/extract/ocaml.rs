//! OCaml compilation units. A value occurrence is not an application. Keep
//! lexical links local and defer qualified applications until all interfaces
//! and implementations are known, including on an interface-only edit.
use super::*;
use std::collections::BTreeMap;
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl Iterator<Item = Node<'_>> {
    (0..n.named_child_count()).filter_map(move |i| n.named_child(i))
}

fn unit(path: &str) -> String {
    let stem = path.rsplit_once('.').unwrap().0;
    let start = stem.rfind('/').map_or(0, |i| i + 1);
    let mut name = stem.to_owned();
    if let Some(first) = name.get_mut(start..start + 1) {
        first.make_ascii_uppercase();
    }
    name
}

fn recursive(n: Node<'_>) -> bool {
    (0..n.child_count()).any(|i| n.child(i).is_some_and(|c| c.kind() == "rec"))
}

fn binds(n: Node<'_>, src: &str, name: &str) -> bool {
    let mut stack = vec![n];
    while let Some(p) = stack.pop() {
        if matches!(p.kind(), "value_name" | "value_pattern") && &src[p.byte_range()] == name {
            return true;
        }
        stack.extend(children(p));
    }
    false
}

// Walk only the enclosing scopes. A let RHS cannot see its own pattern
// unless recursive. A local open may also introduce a module, not just values.
fn shadowed(mut n: Node<'_>, binding: Node<'_>, src: &str, name: &str, qualified: bool) -> bool {
    while let Some(parent) = n.parent() {
        match parent.kind() {
            "local_open_expression"
            | "module_expression"
            | "package_expression"
            | "attribute"
            | "extension"
            | "quoted_extension" => return true,
            "let_expression" => {
                for def in children(parent) {
                    match def.kind() {
                        "open_module" | "module_definition" => return true,
                        "value_definition" if !qualified && (n != def || recursive(def)) => {
                            if children(def).any(|b| {
                                b.child_by_field_name("pattern")
                                    .is_some_and(|p| binds(p, src, name))
                            }) {
                                return true;
                            }
                        }
                        _ => {}
                    }
                }
            }
            "let_binding" | "fun_expression" => {
                for p in children(parent).filter(|p| p.kind() == "parameter") {
                    if qualified && src[p.byte_range()].contains("module") {
                        return true;
                    }
                    if !qualified && binds(p, src, name) {
                        return true;
                    }
                }
            }
            "match_case" | "for_expression" if !qualified => {
                if parent
                    .child_by_field_name("pattern")
                    .is_none_or(|p| binds(p, src, name))
                {
                    return true;
                }
            }
            _ => {}
        }
        if parent == binding {
            break;
        }
        n = parent;
    }
    false
}

fn function(b: Node<'_>) -> bool {
    children(b).any(|p| p.kind() == "parameter")
        || b.child_by_field_name("body")
            .is_some_and(|e| matches!(e.kind(), "fun_expression" | "function_expression"))
}

// Capture a simple module alias at definition time: rebinding its source
// later cannot redirect the alias. None means a local or unknown module.
#[derive(Default)]
struct Modules<'a> {
    aliases: BTreeMap<&'a str, Option<&'a str>>,
    opened: bool,
}
impl<'a> Modules<'a> {
    fn lookup(&self, name: &'a str) -> Option<&'a str> {
        self.aliases
            .get(name)
            .copied()
            .unwrap_or_else(|| (!self.opened).then_some(name))
    }
    fn define(&mut self, def: Node<'_>, src: &'a str) {
        for b in children(def).filter(|n| n.kind() == "module_binding") {
            let Some(name) = children(b).find(|p| p.kind() == "module_name") else {
                continue;
            };
            let target = b
                .child_by_field_name("body")
                .filter(|t| {
                    t.kind() == "module_path"
                        && t.named_child_count() == 1
                        && b.named_child_count() == 2
                        && !recursive(def)
                })
                .and_then(|t| self.lookup(&src[t.byte_range()]));
            self.aliases.insert(&src[name.byte_range()], target);
        }
    }
}

fn calls(
    db: &Connection,
    path: &str,
    src: &str,
    binding: Node<'_>,
    id: &str,
    scope: &BTreeMap<&str, String>,
    units: &Modules<'_>,
) -> Res<()> {
    let Some(body) = binding.child_by_field_name("body") else {
        return Ok(());
    };
    let mut stack = vec![body];
    while let Some(n) = stack.pop() {
        if matches!(
            n.kind(),
            "module_definition" | "attribute" | "item_attribute" | "extension" | "quoted_extension"
        ) {
            continue;
        }
        // A nested function owns its body, even if never invoked.
        if (n.kind() == "let_binding" && function(n))
            || (n != body && matches!(n.kind(), "fun_expression" | "function_expression"))
        {
            continue;
        }
        stack.extend(children(n));
        if n.kind() != "application_expression" {
            continue;
        }
        let Some(mut f) = n.child_by_field_name("function") else {
            continue;
        };
        while f.kind() == "parenthesized_expression" {
            let Some(inner) = f.child_by_field_name("expression") else {
                break;
            };
            f = inner;
        }
        if f.kind() != "value_path" {
            continue;
        }
        let name = &src[f.byte_range()];
        let line = f.start_position().row + 1;
        if let Some((module, value)) = name.split_once('.') {
            let Some(target) = units.lookup(module) else {
                continue;
            };
            if !value.contains('.')
                && module
                    .bytes()
                    .next()
                    .is_some_and(|c| c.is_ascii_uppercase())
                && !shadowed(n, binding, src, module, true)
            {
                db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'ml_apply',?)")?
                    .execute(params![path, id, format!("{target}.{value}"), line])?;
            }
        } else if let Some(dst) = scope.get(name) {
            if !shadowed(n, binding, src, name, false) {
                db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,0)")?
                    .execute(params![path, id, dst, line])?;
            }
        }
    }
    Ok(())
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let interface = path.ends_with(".mli");
    let grammar = if interface {
        tree_sitter_ocaml::LANGUAGE_OCAML_INTERFACE
    } else {
        tree_sitter_ocaml::LANGUAGE_OCAML
    };
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&grammar.into())?;
    let tree = parser.parse(src, None).ok_or("OCaml parser stopped")?;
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
    let unit = unit(path);
    let module = unit.rsplit('/').next().unwrap();
    let column = |pos: usize, col: usize| src[pos - col..pos].encode_utf16().count();
    let mut scope = BTreeMap::new();
    let mut exports = BTreeMap::new();
    let mut units = Modules::default();
    for def in children(root) {
        let mut group = Vec::new();
        match def.kind() {
            "value_definition" => {
                for b in children(def).filter(|n| n.kind() == "let_binding") {
                    let Some(p) = b
                        .child_by_field_name("pattern")
                        .filter(|p| p.kind() == "value_name")
                    else {
                        // Destructuring can hide more than one earlier definition.
                        scope.clear();
                        exports.clear();
                        continue;
                    };
                    group.push((b, p, if function(b) { "function" } else { "variable" }));
                }
            }
            "value_specification" | "external" => {
                if let Some(p) = children(def).find(|p| p.kind() == "value_name") {
                    group.push((def, p, "declaration"));
                }
            }
            "module_definition" => {
                units.define(def, src);
                continue;
            }
            "open_module" => {
                scope.clear();
                units.aliases.clear();
                units.opened = true;
                continue;
            }
            "include_module" | "item_extension" => {
                scope.clear();
                exports.clear();
                units.aliases.clear();
                units.opened = true;
                continue;
            }
            _ => continue,
        }
        let mut changes = Vec::new();
        for (b, p, kind) in group {
            let name = &src[p.byte_range()];
            let hash = digest(format!("{path}:{}:{name}", p.start_byte()).as_bytes());
            let id = format!("{kind}:{}", &hash[..32]);
            let (start, end) = (b.start_position(), b.end_position());
            put(
                db,
                false,
                path,
                &id,
                kind,
                name,
                &format!("{module}::{name}"),
                start.row + 1,
                end.row + 1,
                column(b.start_byte(), start.column),
                column(b.end_byte(), end.column),
                "",
                false,
            )?;
            db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
                .execute(params![path, file, id, start.row + 1])?;
            changes.push((b, name, kind, id));
        }
        // A nonrecursive group sees only the preceding environment.
        // A recursive group sees every member, regardless of textual order.
        let resolve_group = |visible: &BTreeMap<&str, String>| -> Res<()> {
            if !root.has_error() {
                for (b, _, kind, id) in &changes {
                    if *kind == "function" {
                        calls(db, path, src, *b, id, visible, &units)?;
                    }
                }
            }
            Ok(())
        };
        let rec = recursive(def);
        if !rec {
            resolve_group(&scope)?;
        }
        for (_, name, kind, id) in &changes {
            scope.remove(name);
            exports.remove(name);
            if *kind == "function" {
                scope.insert(*name, id.clone());
            }
            if *kind == "function" || interface {
                exports.insert(*name, id.clone());
            }
        }
        if rec {
            resolve_group(&scope)?;
        }
    }
    if root.has_error() {
        return Ok("OCaml syntax tree contains errors; partial results".into());
    }
    for (name, id) in exports {
        db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'ml_public',0)")?
            .execute(params![path, id, name])?;
    }
    Ok(String::new())
}

#[derive(Default)]
struct Unit {
    implementation: Option<String>,
    interface: Option<String>,
    invalid: bool,
}

pub(crate) fn link(db: &Connection) -> Res<()> {
    let mut units = BTreeMap::<String, Unit>::new();
    let mut files = db.prepare("SELECT path,error FROM files WHERE lang='ocaml'")?;
    let mut rows = files.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let item = units.entry(unit(&path)).or_default();
        let slot = if path.ends_with(".mli") {
            &mut item.interface
        } else {
            &mut item.implementation
        };
        item.invalid |= slot.replace(path).is_some() || !row.get::<_, String>(1)?.is_empty();
    }
    let mut refs = db.prepare("SELECT path,src,name,line FROM refs WHERE kind='ml_apply'")?;
    let mut rows = refs.query([])?;
    let mut insert = db.prepare("INSERT INTO edges
        SELECT ?1,?2,r.src,'calls',?3,1 FROM refs r
        WHERE r.path=?4 AND r.kind='ml_public' AND r.name=?5 AND
          (?6 IS NULL OR EXISTS (SELECT 1 FROM refs WHERE path=?6 AND kind='ml_public' AND name=?5))")?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let Some((module, name)) = row.get_ref(2)?.as_str()?.split_once('.') else {
            continue;
        };
        let key = format!("{}{module}", &path[..path.rfind('/').map_or(0, |i| i + 1)]);
        if let Some(Unit {
            implementation: Some(target),
            interface,
            invalid: false,
        }) = units.get(&key)
        {
            if target != path {
                insert.execute(params![
                    path,
                    row.get_ref(1)?.as_str()?,
                    row.get::<_, usize>(3)?,
                    target,
                    name,
                    interface
                ])?;
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ambiguous_unit_basename_or_interface_does_not_bind() -> Res<()> {
        // Exercise case-sensitive filesystems even on a case-insensitive host.
        for extra in ["Paints.ml", "Paints.mli"] {
            let db = Connection::open_in_memory()?;
            db.execute_batch(SCHEMA)?;
            for (p, s) in [
                ("paints.ml", "let shade () = 1"),
                ("paints.mli", "val shade : unit -> int"),
                ("use.ml", "let run () = Paints.shade ()"),
                (
                    extra,
                    if extra.ends_with(".ml") {
                        "let shade () = 2"
                    } else {
                        "val shade : unit -> int"
                    },
                ),
            ] {
                db.execute("INSERT INTO files VALUES(?,'','ocaml','')", [p])?;
                assert_eq!(store(&db, p, s)?, "");
            }
            link(&db)?;
            let count = || {
                db.query_row("SELECT COUNT(*) FROM edges WHERE kind='calls'", [], |r| {
                    r.get::<_, usize>(0)
                })
            };
            assert_eq!(count()?, 0);
            db.execute("DELETE FROM files WHERE path=?", [extra])?;
            link(&db)?;
            assert_eq!(count()?, 1);
        }
        Ok(())
    }
}
