//! Indexed Zig files only. No package search, build.zig, comptime execution
//! or filesystem access based on strings in the workspace.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl DoubleEndedIterator<Item = Node<'_>> {
    (0..n.named_child_count())
        .filter_map(move |i| n.named_child(i))
        .filter(|n| !n.is_extra())
}
fn token(n: Node<'_>, word: &str) -> bool {
    (0..n.child_count()).any(|i| n.child(i).is_some_and(|c| c.kind() == word))
}
fn name<'a>(n: Node<'_>, key: &str, src: &'a str) -> Option<&'a str> {
    let v = n.child_by_field_name(key)?;
    (v.kind() == "identifier").then(|| &src[v.byte_range()])
}
fn column(n: Node<'_>, src: &str, end: bool) -> usize {
    let (at, p) = if end {
        (n.end_byte(), n.end_position())
    } else {
        (n.start_byte(), n.start_position())
    };
    src[at - p.column..at].encode_utf16().count()
}

fn import(path: &str, n: Node<'_>, src: &str) -> Option<String> {
    if n.kind() != "builtin_function" {
        return None;
    }
    let mut parts = children(n);
    if &src[parts.next()?.byte_range()] != "@import" {
        return None;
    }
    let mut args = children(parts.next()?);
    let literal = args.next()?;
    if literal.kind() != "string" || args.next().is_some() {
        return None;
    }
    let file = src[literal.byte_range()]
        .strip_prefix('"')?
        .strip_suffix('"')?;
    if !file.ends_with(".zig") || file.contains(['\\', ':']) {
        return None;
    }
    let mut result: Vec<_> = path.split('/').collect();
    result.pop();
    for piece in file.split('/') {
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

#[derive(Clone)]
enum Target {
    Module(String),
    Member(String, String),
    Unknown,
}

// Root constants may refer to later constants. Follow only direct aliases,
// never a computed module value or arbitrary field chain.
struct Scope<'a, 't> {
    path: &'a str,
    src: &'a str,
    globals: BTreeMap<&'a str, Option<Node<'t>>>,
    locals: Vec<BTreeMap<&'a str, Target>>,
}
impl<'a, 't> Scope<'a, 't> {
    fn lookup(&self, mut n: Node<'t>) -> Target {
        let mut member = None;
        let mut seen = BTreeSet::new();
        let mut global = false;
        let value = loop {
            match n.kind() {
                "builtin_function" => {
                    break import(self.path, n, self.src).map_or(Target::Unknown, Target::Module)
                }
                "field_expression" if member.is_none() => {
                    let (Some(key), Some(object)) =
                        (name(n, "member", self.src), n.child_by_field_name("object"))
                    else {
                        return Target::Unknown;
                    };
                    member = Some(key);
                    n = object;
                }
                "identifier" => {
                    let key = &self.src[n.byte_range()];
                    if !global {
                        if let Some(local) = self.locals.iter().rev().find_map(|s| s.get(key)) {
                            break local.clone();
                        }
                    }
                    if !seen.insert(key) {
                        return Target::Unknown;
                    }
                    global = true;
                    match self.globals.get(key) {
                        None => break Target::Member(self.path.to_owned(), key.to_owned()),
                        Some(None) => return Target::Unknown,
                        Some(Some(value)) => n = *value,
                    }
                }
                _ => return Target::Unknown,
            }
        };
        match (value, member) {
            (Target::Module(path), Some(field)) => Target::Member(path, field.to_owned()),
            (v, None) => v,
            _ => Target::Unknown,
        }
    }

    fn calls(&mut self, db: &Connection, id: &str, params: Node<'t>, body: Node<'t>) -> Res<()> {
        self.locals.clear();
        self.locals.push(
            children(params)
                .filter_map(|p| name(p, "name", self.src))
                .map(|k| (k, Target::Unknown))
                .collect(),
        );
        enum Action<'t> {
            Visit(Node<'t>),
            Leave,
        }
        use Action::*;
        let mut stack = vec![Visit(body)];
        let mut add = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'zig_call',?)")?;
        while let Some(action) = stack.pop() {
            let Visit(n) = action else {
                self.locals.pop();
                continue;
            };
            match n.kind() {
                "block" => {
                    self.locals.push(BTreeMap::new());
                    stack.push(Leave);
                }
                "struct_declaration"
                | "union_declaration"
                | "enum_declaration"
                | "opaque_declaration"
                | "function_declaration"
                | "test_declaration" => continue,
                "variable_declaration" => {
                    if let Some(key) = name(n, "name", self.src) {
                        let value = n
                            .child_by_field_name("value")
                            .filter(|_| token(n, "const"))
                            .map_or(Target::Unknown, |v| self.lookup(v));
                        self.locals.last_mut().unwrap().insert(key, value);
                    }
                }
                "call_expression" => {
                    if let (Some(function), Some(args)) = (
                        n.child_by_field_name("function"),
                        n.child_by_field_name("arguments"),
                    ) {
                        if let Target::Member(path, key) = self.lookup(function) {
                            let site = serde_json::to_string(&(path, key, children(args).count()))?;
                            add.execute(params![self.path, id, site, n.start_position().row + 1])?;
                        }
                    }
                }
                _ => {}
            }
            stack.extend(children(n).rev().map(Visit));
        }
        Ok(())
    }
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_zig::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Zig parser stopped")?;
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
    let mut scope = Scope {
        path,
        src,
        globals: BTreeMap::new(),
        locals: Vec::new(),
    };
    for n in children(root).filter(|n| n.kind() == "variable_declaration") {
        if let Some(key) = name(n, "name", src) {
            let v = n.child_by_field_name("value").filter(|_| token(n, "const"));
            scope
                .globals
                .entry(key)
                .and_modify(|slot| *slot = None)
                .or_insert(v);
        }
    }
    if !root.has_error() {
        for n in children(root).filter(|n| n.kind() == "variable_declaration" && token(*n, "pub")) {
            let Some(key) = name(n, "name", src) else {
                continue;
            };
            if let Some(Some(value)) = scope.globals.get(key) {
                if let Target::Member(dest, member) = scope.lookup(*value) {
                    let alias = serde_json::to_string(&(key, dest, member))?;
                    db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'zig_alias',?)")?
                        .execute(params![path, file, alias, n.start_position().row + 1])?;
                }
            }
        }
    }
    for n in children(root).filter(|n| n.kind() == "function_declaration") {
        let (Some(key), Some(params), Some(body)) = (
            name(n, "name", src),
            n.child_by_field_name("parameters"),
            n.child_by_field_name("body"),
        ) else {
            continue;
        };
        let line = n.start_position().row + 1;
        let hash = digest(format!("{path}:{}:{key}", n.start_byte()).as_bytes());
        let id = format!("function:{}", &hash[..32]);
        put(
            db,
            false,
            path,
            &id,
            "function",
            key,
            key,
            line,
            n.end_position().row + 1,
            column(n, src, false),
            column(n, src, true),
            src[n.start_byte()..body.start_byte()].trim_end(),
            token(n, "pub"),
        )?;
        db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
            .execute(params![path, file, id, line])?;
        if !root.has_error() && !scope.globals.contains_key(key) {
            db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'zig_arity',?)")?
                .execute(params![
                    path,
                    id,
                    children(params).count().to_string(),
                    line
                ])?;
            scope.calls(db, &id, params, body)?;
        }
    }
    Ok(if root.has_error() {
        "Zig syntax tree contains errors; partial results".into()
    } else {
        String::new()
    })
}

enum Definition {
    Function(String, usize, bool),
    Forward(String, String),
}

pub(crate) fn link(db: &Connection) -> Res<()> {
    // All changes are published in the ordinary graph transaction. Rebuild
    // this small Zig-only table from current facts so upstream aliases and
    // public/private changes cannot leave stale consumers.
    let mut definitions = BTreeMap::<(String, String), Option<Definition>>::new();
    let mut facts = db.prepare(
        "SELECT r.path,r.kind,r.name,s.name,s.exported,s.id
        FROM files f JOIN refs r INDEXED BY refs_path ON f.path=r.path JOIN symbols s ON s.id=r.src
        WHERE f.lang='zig' AND f.error='' AND r.kind IN ('zig_arity','zig_alias')",
    )?;
    let mut rows = facts.query([])?;
    while let Some(r) = rows.next()? {
        let raw = r.get_ref(2)?.as_str()?;
        let (key, def) = if r.get_ref(1)?.as_str()? == "zig_alias" {
            let (key, path, member) = serde_json::from_str::<(String, String, String)>(raw)?;
            (key, Definition::Forward(path, member))
        } else {
            (
                r.get(3)?,
                Definition::Function(r.get(5)?, raw.parse()?, r.get(4)?),
            )
        };
        definitions
            .entry((r.get(0)?, key))
            .and_modify(|v| *v = None)
            .or_insert(Some(def));
    }
    let mut sites=db.prepare("SELECT r.path,r.src,r.name,r.line FROM files f JOIN refs r
        INDEXED BY refs_path ON f.path=r.path WHERE f.lang='zig' AND f.error='' AND r.kind='zig_call'")?;
    let mut rows = sites.query([])?;
    let mut emit = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    while let Some(r) = rows.next()? {
        let path = r.get_ref(0)?.as_str()?;
        let (file, name, count) =
            serde_json::from_str::<(String, String, usize)>(r.get_ref(2)?.as_str()?)?;
        let mut dest = (file, name);
        let mut owner = path;
        let mut seen = BTreeSet::new();
        while let Some((key, Some(def))) = definitions.get_key_value(&dest) {
            match def {
                Definition::Function(id, arity, public) => {
                    if *arity == count && (*public || dest.0 == owner) {
                        emit.execute(params![
                            path,
                            r.get_ref(1)?.as_str()?,
                            id,
                            r.get_ref(3)?.as_i64()?
                        ])?;
                    }
                    break;
                }
                Definition::Forward(next, member) => {
                    if !seen.insert(key) {
                        break;
                    }
                    let target = (next.clone(), member.clone());
                    // Visibility is checked from the alias declaration, not
                    // the caller across a private boundary.
                    owner = &key.0;
                    dest = target;
                }
            }
        }
    }
    Ok(())
}
