//! Direct applications only. Module identity comes from source declarations,
//! not from guessed Cabal roots or coincidentally similar file names.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl DoubleEndedIterator<Item = Node<'_>> {
    (0..n.named_child_count())
        .filter_map(move |i| n.named_child(i))
        .filter(|n| !n.is_extra())
}
fn text<'a>(n: Node<'_>, k: &str, src: &'a str) -> Option<&'a str> {
    n.child_by_field_name(k).map(|v| &src[v.byte_range()])
}
fn token(n: Node<'_>, word: &str) -> bool {
    (0..n.child_count()).any(|i| n.child(i).is_some_and(|v| v.kind() == word))
}
fn column(src: &str, at: usize, pos: tree_sitter::Point) -> usize {
    src[at - pos.column..at].encode_utf16().count()
}
fn names<'a>(list: Node<'_>, src: &'a str) -> BTreeSet<&'a str> {
    children(list)
        .filter_map(|v| text(v, "variable", src))
        .collect()
}

struct Import<'a> {
    module: &'a str,
    qualifier: &'a str,
    qualified: bool,
    hiding: bool,
    list: Option<BTreeSet<&'a str>>,
}
impl<'a> Import<'a> {
    fn parse(n: Node<'_>, src: &'a str) -> Option<Self> {
        if n.kind() != "import" || n.child_by_field_name("package").is_some() {
            return None;
        }
        let module = text(n, "module", src)?;
        Some(Self {
            module,
            qualifier: text(n, "alias", src).unwrap_or(module),
            qualified: token(n, "qualified"),
            hiding: token(n, "hiding"),
            list: n.child_by_field_name("names").map(|v| names(v, src)),
        })
    }
    fn admits(&self, qualifier: Option<&str>, name: &str) -> bool {
        qualifier.map_or(!self.qualified, |q| q == self.qualifier)
            && self
                .list
                .as_ref()
                .is_none_or(|v| v.contains(name) != self.hiding)
    }
}

fn bound<'a>(node: Node<'_>, src: &'a str) -> BTreeSet<&'a str> {
    let mut result = BTreeSet::new();
    if let Some(patterns) = node.child_by_field_name("patterns") {
        let mut stack = vec![patterns];
        while let Some(p) = stack.pop() {
            if p.kind() == "variable" {
                result.insert(&src[p.byte_range()]);
            } else {
                stack.extend(children(p));
            }
        }
    }
    if let Some(binds) = node.child_by_field_name("binds") {
        result.extend(children(binds).filter_map(|n| text(n, "name", src)));
    }
    result
}

fn calls(
    db: &Connection,
    path: &str,
    id: &str,
    src: &str,
    func: Node<'_>,
    owner: &str,
    imports: &[Import<'_>],
) -> Res<()> {
    let mut locals = vec![bound(func, src)];
    let mut stack: Vec<_> = children(func)
        .filter(|n| n.kind() == "match")
        .map(Some)
        .collect();
    let mut add = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'hs_site',?)")?;
    while let Some(event) = stack.pop() {
        let Some(n) = event else {
            locals.pop();
            continue;
        };
        match n.kind() {
            "lambda" | "let_in" => {
                locals.push(bound(n, src));
                stack.push(None);
                if let Some(expr) = n.child_by_field_name("expression") {
                    stack.push(Some(expr));
                }
                continue;
            }
            "do" | "case" | "list_comprehension" | "quote" | "quasiquote" | "splice"
            | "local_binds" => continue,
            "match" if n.child_by_field_name("guards").is_some() => continue,
            "apply" => {
                // Tree-sitter nests f x y as (f x) y. Visit the two arguments
                // independently, but do not publish the prefix application.
                let mut head = n;
                let mut count = 0;
                while head.kind() == "apply" {
                    let Some(f) = head.child_by_field_name("function") else {
                        break;
                    };
                    if let Some(arg) = head.child_by_field_name("argument") {
                        stack.push(Some(arg));
                    }
                    count += 1;
                    head = f;
                }
                let (qualifier, name) = match head.kind() {
                    "variable" => (None, &src[head.byte_range()]),
                    "qualified" => {
                        let (Some(q), Some(name)) =
                            (text(head, "module", src), text(head, "id", src))
                        else {
                            continue;
                        };
                        (Some(q.trim_end_matches('.')), name)
                    }
                    _ => continue,
                };
                if qualifier.is_none() && locals.iter().any(|scope| scope.contains(name)) {
                    continue;
                }
                let local = qualifier.is_none() || qualifier == Some(owner);
                let modules: BTreeSet<_> = imports
                    .iter()
                    .filter(|v| v.admits(qualifier, name))
                    .map(|v| v.module)
                    .collect();
                if local || !modules.is_empty() {
                    let site = serde_json::to_string(&(owner, local, modules, name, count))?;
                    add.execute(params![path, id, site, head.start_position().row + 1])?;
                }
                continue;
            }
            _ => {}
        }
        stack.extend(children(n).map(Some));
    }
    Ok(())
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_haskell::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Haskell parser stopped")?;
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
    let header = children(root).find(|v| v.kind() == "header");
    let owner = header.and_then(|v| text(v, "module", src)).unwrap_or(&file);
    let public = header
        .and_then(|v| v.child_by_field_name("exports"))
        .map(|v| names(v, src));
    let imports: Vec<_> = root
        .child_by_field_name("imports")
        .into_iter()
        .flat_map(children)
        .filter_map(|n| Import::parse(n, src))
        .collect();
    db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'hs_module',1)")?
        .execute(params![path, file, owner])?;
    // Multiple equations define one function. Keep every body and site.
    let mut groups = BTreeMap::<&str, Vec<Node<'_>>>::new();
    for n in root
        .child_by_field_name("declarations")
        .into_iter()
        .flat_map(children)
        .filter(|v| matches!(v.kind(), "function" | "bind"))
    {
        if let Some(name) = text(n, "name", src) {
            groups.entry(name).or_default().push(n);
        }
    }
    for (name, eqs) in groups {
        let first = eqs[0];
        let last = eqs.last().unwrap();
        let line = first.start_position().row + 1;
        let hash = digest(format!("{path}:{}:{name}", first.start_byte()).as_bytes());
        let id = format!("function:{}", &hash[..32]);
        let exported = public.as_ref().is_none_or(|v| v.contains(name));
        let end = first
            .child_by_field_name("match")
            .map_or(first.end_byte(), |v| v.start_byte());
        let qualified = if owner == file {
            name.to_owned()
        } else {
            format!("{owner}.{name}")
        };
        let arity = |n: Node<'_>| {
            n.child_by_field_name("patterns")
                .map_or(0, |p| children(p).count())
        };
        let count = arity(first);
        put(
            db,
            false,
            path,
            &id,
            if count > 0 { "function" } else { "variable" },
            name,
            &qualified,
            line,
            last.end_position().row + 1,
            column(src, first.start_byte(), first.start_position()),
            column(src, last.end_byte(), last.end_position()),
            src[first.start_byte()..end].trim_end(),
            exported,
        )?;
        db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
            .execute(params![path, file, id, line])?;
        if !root.has_error() && eqs.iter().all(|n| arity(*n) == count) {
            let def = serde_json::to_string(&(owner, count))?;
            db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'hs_def',?)")?
                .execute(params![path, id, def, line])?;
            for n in eqs {
                calls(db, path, &id, src, n, owner, &imports)?;
            }
        }
    }
    Ok(if root.has_error() {
        "Haskell syntax errors; partial results".into()
    } else {
        String::new()
    })
}

struct Definition {
    id: String,
    arity: usize,
    public: bool,
}
#[derive(Default)]
struct Module {
    providers: usize,
    defs: BTreeMap<String, Definition>,
}

type Site = (String, bool, Vec<String>, String, usize);
fn resolve<'a>(
    modules: &'a BTreeMap<String, Module>,
    (owner, local, imports, name, count): Site,
) -> Option<&'a str> {
    let mut candidates = BTreeSet::new();
    if local {
        candidates.insert(owner.as_str());
    }
    candidates.extend(imports.iter().map(String::as_str));
    let mut dest = None;
    for key in candidates {
        let Some(module) = modules.get(key) else {
            continue;
        };
        if module.providers != 1 {
            return None;
        }
        if let Some(def) = module.defs.get(&name) {
            if (local && key == owner) || def.public {
                // Resolve the binding before considering saturation. A
                // competing function of another arity is still ambiguous.
                if dest.is_some() {
                    return None;
                }
                dest = Some(def);
            }
        }
    }
    dest.filter(|d| d.arity == count).map(|d| d.id.as_str())
}

pub(crate) fn link(db: &Connection) -> Res<()> {
    let mut modules = BTreeMap::<String, Module>::new();
    let mut facts = db.prepare(
        "SELECT r.kind,r.name,s.name,s.exported,r.src FROM files f
      JOIN refs r INDEXED BY refs_path ON f.path=r.path JOIN symbols s ON s.id=r.src
      WHERE f.lang='haskell' AND r.kind IN ('hs_module','hs_def')",
    )?;
    let mut rows = facts.query([])?;
    while let Some(row) = rows.next()? {
        let text = row.get_ref(1)?.as_str()?;
        if row.get_ref(0)?.as_str()? == "hs_module" {
            modules.entry(text.into()).or_default().providers += 1;
        } else {
            let (owner, arity): (String, usize) = serde_json::from_str(text)?;
            modules.entry(owner).or_default().defs.insert(
                row.get(2)?,
                Definition {
                    id: row.get(4)?,
                    arity,
                    public: row.get(3)?,
                },
            );
        }
    }
    let mut sites=db.prepare("SELECT r.path,r.src,r.name,r.line FROM files f JOIN refs r
      INDEXED BY refs_path ON f.path=r.path WHERE f.lang='haskell' AND f.error='' AND r.kind='hs_site'")?;
    let mut rows = sites.query([])?;
    let mut emit = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    while let Some(row) = rows.next()? {
        if let Some(id) = resolve(&modules, serde_json::from_str(row.get_ref(2)?.as_str()?)?) {
            emit.execute(params![
                row.get_ref(0)?.as_str()?,
                row.get_ref(1)?.as_str()?,
                id,
                row.get_ref(3)?.as_i64()?
            ])?;
        }
    }
    Ok(())
}
