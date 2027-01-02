//! Static Elixir modules. No Mix, Code.require_file, evaluation or macro expansion.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl DoubleEndedIterator<Item = Node<'_>> {
    (0..n.named_child_count())
        .filter_map(move |i| n.named_child(i))
        .filter(|n| !n.is_extra())
}
fn args(n: Node<'_>) -> Option<Node<'_>> {
    children(n).find(|c| c.kind() == "arguments")
}
fn field<'a>(n: Node<'_>, k: &str, src: &'a str) -> Option<&'a str> {
    n.child_by_field_name(k).map(|c| &src[c.byte_range()])
}
fn keyword<'t>(n: Node<'t>, key: &str, src: &str) -> Option<Node<'t>> {
    children(n)
        .filter(|c| c.kind() == "keywords")
        .flat_map(children)
        .find(|pair| field(*pair, "key", src).is_some_and(|s| s.trim() == key))?
        .child_by_field_name("value")
}
fn col(src: &str, at: usize, pos: tree_sitter::Point) -> usize {
    src[at - pos.column..at].encode_utf16().count()
}

#[derive(Default)]
struct Scope {
    aliases: BTreeMap<String, String>,
    imports: BTreeMap<(String, usize), BTreeSet<String>>,
    unknown_aliases: bool,
    unknown_imports: bool,
}
impl Scope {
    fn expand(&self, name: &str) -> Option<String> {
        if let Some(full) = name.strip_prefix("Elixir.") {
            return Some(full.into());
        }
        if self.unknown_aliases {
            return None;
        }
        let first = name.split('.').next()?;
        let root = self.aliases.get(first).map_or(first, String::as_str);
        Some(format!("{root}{}", &name[first.len()..]))
    }
    fn directive(&mut self, kind: &str, a: Node<'_>, src: &str) -> Option<()> {
        let module = children(a).next().filter(|v| v.kind() == "alias")?;
        let full = self.expand(&src[module.byte_range()])?;
        if kind == "alias" {
            let short = if let Some(value) = keyword(a, "as:", src) {
                if value.kind() != "alias" {
                    return None;
                }
                &src[value.byte_range()]
            } else {
                full.rsplit('.').next()?
            };
            self.aliases.insert(short.into(), full);
        } else {
            let list = keyword(a, "only:", src).filter(|v| v.kind() == "list")?;
            for pair in children(list)
                .filter(|n| n.kind() == "keywords")
                .flat_map(children)
            {
                let name = field(pair, "key", src)?.trim().strip_suffix(':')?;
                let count = field(pair, "value", src)?.parse().ok()?;
                self.imports
                    .entry((name.into(), count))
                    .or_default()
                    .insert(full.clone());
            }
        }
        Some(())
    }
    fn target(
        &self,
        owner: &str,
        t: Node<'_>,
        count: usize,
        src: &str,
    ) -> Option<(String, String, bool)> {
        match t.kind() {
            "identifier" if !self.unknown_imports => {
                let name = &src[t.byte_range()];
                if let Some(imports) = self.imports.get(&(name.into(), count)) {
                    if imports.len() != 1 {
                        return None;
                    }
                    Some((imports.first()?.clone(), name.into(), false))
                } else {
                    Some((owner.into(), name.into(), true))
                }
            }
            "dot" => {
                let left = t.child_by_field_name("left")?;
                let right = t
                    .child_by_field_name("right")
                    .filter(|v| v.kind() == "identifier")?;
                let module = match left.kind() {
                    "alias" => self.expand(&src[left.byte_range()])?,
                    "identifier" if &src[left.byte_range()] == "__MODULE__" => owner.into(),
                    _ => return None,
                };
                Some((module, src[right.byte_range()].into(), false))
            }
            _ => None,
        }
    }

    fn calls(
        &self,
        db: &Connection,
        path: &str,
        id: &str,
        owner: &str,
        body: Node<'_>,
        src: &str,
    ) -> Res<()> {
        let mut stack = vec![body];
        let mut sites = Vec::new();
        while let Some(n) = stack.pop() {
            match n.kind() {
                "unary_operator" if field(n, "operator", src) == Some("&") => continue,
                "call" => {
                    match field(n, "target", src) {
                        Some("quote" | "defmodule" | "def" | "defp" | "defmacro") => continue,
                        // These change bindings within the body. Do not apply
                        // the surrounding environment to an inner directive.
                        Some("alias" | "import" | "use" | "require") => return Ok(()),
                        _ => {}
                    }
                    if let Some(t) = n.child_by_field_name("target") {
                        let piped = n.parent().is_some_and(|p| {
                            field(p, "operator", src) == Some("|>")
                                && p.child_by_field_name("right") == Some(n)
                        });
                        let count = args(n).map_or(0, |a| children(a).count())
                            + usize::from(piped)
                            + usize::from(children(n).any(|c| c.kind() == "do_block"));
                        if let Some((module, name, local)) = self.target(owner, t, count, src) {
                            let site = serde_json::to_string(&((module, name, count), local))?;
                            sites.push((site, n.start_position().row + 1));
                        }
                    }
                }
                _ => {}
            }
            stack.extend(children(n).rev());
        }
        let mut add = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'ex_call',?)")?;
        for (site, line) in sites {
            add.execute(params![path, id, site, line])?;
        }
        Ok(())
    }
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_elixir::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Elixir parser stopped")?;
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
    let mut outer = Scope::default();
    for unit in children(root).filter(|n| n.kind() == "call") {
        let Some(a) = args(unit) else { continue };
        match field(unit, "target", src) {
            Some("alias") => {
                if outer.directive("alias", a, src).is_none() {
                    outer.unknown_aliases = true
                }
                continue;
            }
            Some("defmodule") => {}
            _ => continue,
        }
        let Some(name) = children(a).next().filter(|v| v.kind() == "alias") else {
            continue;
        };
        let Some(owner) = outer.expand(&src[name.byte_range()]) else {
            continue;
        };
        let Some(block) = children(unit).find(|n| n.kind() == "do_block") else {
            continue;
        };
        db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'ex_module',?)")?
            .execute(params![path, file, owner, name.start_position().row + 1])?;
        let mut scope = Scope {
            aliases: outer.aliases.clone(),
            ..Scope::default()
        };
        for item in children(block).filter(|v| v.kind() == "call") {
            let Some(a) = args(item) else { continue };
            let public = match field(item, "target", src) {
                Some("def") => true,
                Some("defp") => false,
                Some(kind @ ("alias" | "import")) => {
                    if scope.directive(kind, a, src).is_none() {
                        if kind == "alias" {
                            scope.unknown_aliases = true
                        } else {
                            scope.unknown_imports = true
                        }
                    }
                    continue;
                }
                Some("use") => {
                    scope.unknown_imports = true;
                    scope.unknown_aliases = true;
                    continue;
                }
                _ => continue,
            };
            let Some(mut head) = children(a).next() else {
                continue;
            };
            if field(head, "operator", src) == Some("when") {
                let Some(lhs) = head.child_by_field_name("left") else {
                    continue;
                };
                head = lhs;
            }
            let Some(label) = head
                .child_by_field_name("target")
                .or_else(|| (head.kind() == "identifier").then_some(head))
                .filter(|v| v.kind() == "identifier")
            else {
                continue;
            };
            let Some(body) = children(item)
                .find(|v| v.kind() == "do_block")
                .or_else(|| keyword(a, "do:", src))
            else {
                continue;
            };
            let name = &src[label.byte_range()];
            let arity = args(head).map_or(0, |v| children(v).count());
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
                &format!("{owner}.{name}/{arity}"),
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
                let def = serde_json::to_string(&(&owner, name, arity))?;
                db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'ex_def',?)")?
                    .execute(params![path, id, def, line])?;
                scope.calls(db, path, &id, &owner, body, src)?;
            }
        }
    }
    Ok(if root.has_error() {
        "Elixir syntax errors; partial results".into()
    } else {
        String::new()
    })
}

type Target = (String, String, usize);
pub(crate) fn link(db: &Connection) -> Res<()> {
    let mut modules = BTreeSet::new();
    let mut duplicates = BTreeSet::new();
    let mut defs = BTreeMap::new();
    let mut facts = db.prepare(
        "SELECT r.kind,r.name,s.exported,r.src FROM files f
      JOIN refs r INDEXED BY refs_path ON f.path=r.path JOIN symbols s ON s.id=r.src
      WHERE f.lang='elixir' AND r.kind IN ('ex_module','ex_def')",
    )?;
    let mut rows = facts.query([])?;
    while let Some(row) = rows.next()? {
        let text = row.get_ref(1)?.as_str()?;
        if row.get_ref(0)?.as_str()? == "ex_module" {
            if !modules.insert(text.to_owned()) {
                duplicates.insert(text.to_owned());
            }
        } else {
            let target: Target = serde_json::from_str(text)?;
            let def = (row.get::<_, String>(3)?, row.get::<_, bool>(2)?);
            defs.entry(target)
                .and_modify(|slot| *slot = None)
                .or_insert(Some(def));
        }
    }
    let mut sites=db.prepare("SELECT r.path,r.src,r.name,r.line FROM files f JOIN refs r
      INDEXED BY refs_path ON f.path=r.path WHERE f.lang='elixir' AND f.error='' AND r.kind='ex_call'")?;
    let mut rows = sites.query([])?;
    let mut emit = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    while let Some(row) = rows.next()? {
        let (target, local): (Target, bool) = serde_json::from_str(row.get_ref(2)?.as_str()?)?;
        if let Some(Some((id, public))) = defs.get(&target) {
            if !duplicates.contains(&target.0) && (local || *public) {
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
