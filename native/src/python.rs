// Static Python imports, independent of the JS export flag. No host paths,
// module execution or fallback to a symbol with the same spelling.
use crate::*;
use rusqlite::OptionalExtension;
use std::collections::HashMap;

enum Item {
    Function(String),
    Import(String, String),
    Blocked,
}

#[derive(Default)]
struct Module {
    names: HashMap<String, Item>,
    opaque: bool,
    stars: Vec<String>,
    bound: Option<String>,
    lazy_key: Option<String>,
}

#[derive(Default)]
struct Modules(HashMap<String, Module>);

impl Modules {
    // One workspace import root. Directory keys end in '/' and have no
    // bindings. Only consider them after excluding both a concrete file
    // and a regular package, including opaque or conflicting ones.
    fn locate(&self, caller: &str, name: &str) -> Option<&str> {
        let rest = name.trim_start_matches('.');
        let dots = name.len() - rest.len();
        let mut path = String::new();
        if dots > 0 {
            let mut parent = caller.rsplit_once('/')?.0;
            for _ in 1..dots {
                parent = parent.rsplit_once('/')?.0;
            }
            path.push_str(parent);
        }
        if !rest.is_empty() {
            for part in rest.split('.') {
                if part.is_empty() || !part.chars().all(|c| c == '_' || c.is_alphanumeric()) {
                    return None;
                }
                if !path.is_empty() {
                    path.push('/');
                }
                path.push_str(part);
            }
        }
        let mut prefix = String::new();
        for part in path.split('/') {
            if !prefix.is_empty() {
                prefix.push('/');
            }
            prefix.push_str(part);
            let package = self.0.get_key_value(&format!("{prefix}/__init__.py"));
            let file = self.0.get_key_value(&format!("{prefix}.py"));
            match (package, file) {
                (Some((p, m)), None) if !m.opaque => {
                    if !m.stars.is_empty() && prefix != path {
                        let child = path[prefix.len() + 1..].split('/').next()?;
                        if m.names.contains_key(child) || m.names.contains_key("__getattr__") {
                            return None;
                        }
                    }
                    if path == prefix {
                        return Some(p);
                    }
                }
                (None, Some((p, m))) if path == prefix && !m.opaque => return Some(p),
                (None, None) => {
                    let (directory, _) = self.0.get_key_value(&format!("{prefix}/"))?;
                    if path == prefix {
                        return Some(directory);
                    }
                }
                _ => return None,
            }
        }
        None
    }

    // Only direct, non-package children of this initializer can supply
    // exclusion evidence. An absent, opaque or ambiguous provider vetoes
    // the whole package. Union all alternatives, including conditional ones.
    fn restrict_packages(&mut self) {
        let packages: Vec<_> = self
            .0
            .iter()
            .filter(|(_, m)| !m.stars.is_empty())
            .map(|(p, _)| p.clone())
            .collect();
        for path in packages {
            let directory = path.strip_suffix("__init__.py").unwrap_or("");
            let masks = self.0[&path]
                .stars
                .iter()
                .try_fold(Vec::new(), |mut keys, spec| {
                    let target = self.locate(&path, spec)?;
                    if directory.is_empty()
                        || target.rsplit_once('/')?.0 != directory.trim_end_matches('/')
                    {
                        return None;
                    }
                    let bound = self.0[target].bound.as_deref()?.strip_prefix("bound ")?;
                    keys.extend(bound.split_ascii_whitespace().map(str::to_owned));
                    Some(keys)
                });
            let module = self.0.get_mut(&path).unwrap();
            if let Some(keys) = masks {
                for key in keys {
                    module.names.insert(key, Item::Blocked);
                }
            } else {
                module.opaque = true;
            }
        }
    }

    fn destination(&self, caller: &str, call: &str) -> Option<&str> {
        let mut path = caller;
        let (call, mut scoped) = if let Some((name, spec)) = call.split_once(' ') {
            (name, Some(spec.split_once(' ')?))
        } else {
            (call, None)
        };
        let mut selector = call.to_owned();
        // Bound cyclic re-exports even when an alias grows at each hop.
        for _ in 0..32 {
            let (key, tail) = selector.split_once('.').unwrap_or((&selector, ""));
            let module = self.0.get(path)?;
            if module.opaque {
                return None;
            }
            let (remote, member) = if let Some(spec) = scoped.take() {
                spec
            } else {
                match module.names.get(key)? {
                    Item::Function(id) => return tail.is_empty().then_some(id),
                    Item::Blocked => return None,
                    Item::Import(remote, member) => (remote.as_str(), member.as_str()),
                }
            };
            let target = self.locate(path, remote)?;
            let next = match member {
                "*" => tail.to_owned(),
                "-" => selector.strip_prefix(remote)?.strip_prefix('.')?.to_owned(),
                _ if tail.is_empty() => member.to_owned(),
                _ => {
                    // from pkg import child: prefer a declared attribute.
                    // Only a missing attribute can name a package child.
                    let package = self.0.get(target)?;
                    let names = &package.names;
                    if (target.ends_with("/__init__.py") || target.ends_with('/'))
                        && (!names.contains_key(member)
                            || matches!(names.get(member), Some(Item::Import(base, child))
                                if base == "." && child == member))
                        && (!names.contains_key("__getattr__")
                            || package.lazy_key.as_deref().is_some_and(|key| key != member))
                    {
                        path = self.locate(target, &format!(".{member}"))?;
                        selector = tail.to_owned();
                        continue;
                    }
                    format!("{member}.{tail}")
                }
            };
            path = target;
            selector = next;
        }
        None
    }
}

pub fn link(db: &Connection) -> Res<()> {
    let mut files = Modules::default();
    let mut paths = db.prepare("SELECT path,error FROM files WHERE lang='python' ORDER BY path")?;
    let mut facts = db.prepare_cached(
        "SELECT name,kind,line FROM refs INDEXED BY refs_path
         WHERE path=? AND kind IN ('py_import','py_function','py_blocked','py_star','py_export_bound','py_lazy_key')",
    )?;
    let mut definition = db.prepare_cached(
        "SELECT min(id) FROM symbols WHERE path=? AND name=? AND kind='function' AND start=?
         HAVING count(*)=1",
    )?;
    let mut rows = paths.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        // Record only ancestors of indexed Python files, never directories
        // found on the host search path. These keys stay out of SQLite.
        for (i, _) in path.rmatch_indices('/') {
            let directory = &path[..=i];
            if files.0.contains_key(directory) {
                break;
            }
            files.0.insert(directory.into(), Module::default());
        }
        let module = files.0.entry(path.into()).or_default();
        module.opaque = !row.get_ref(1)?.as_str()?.is_empty();
        let mut refs = facts.query([path])?;
        while let Some(r) = refs.next()? {
            let name = r.get_ref(0)?.as_str()?;
            let (key, item) = match r.get_ref(1)?.as_str()? {
                "py_star" => {
                    module.stars.push(name.into());
                    continue;
                }
                "py_lazy_key" => {
                    module.lazy_key = Some(name.into());
                    continue;
                }
                "py_export_bound" => {
                    module.bound = Some(name.into());
                    continue;
                }
                "py_function" => {
                    let id = definition
                        .query_row(params![path, name, r.get::<_, i64>(2)?], |r| r.get(0))
                        .optional()?;
                    (name, id.map_or(Item::Blocked, Item::Function))
                }
                "py_import" => {
                    let Some((alias, rest)) = name.split_once(' ') else {
                        continue;
                    };
                    let Some((module, member)) = rest.split_once(' ') else {
                        continue;
                    };
                    (alias, Item::Import(module.into(), member.into()))
                }
                _ => {
                    module.opaque |= name == "*";
                    (name, Item::Blocked)
                }
            };
            module
                .names
                .entry(key.into())
                .and_modify(|v| *v = Item::Blocked)
                .or_insert(item);
        }
    }
    files.restrict_packages();
    let mut calls = db.prepare_cached(
        "SELECT path,src,name,line,kind FROM refs WHERE kind IN ('py_import_call','py_scoped_call') AND src IS NOT NULL ORDER BY rowid",
    )?;
    let mut add = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    let mut unresolved = 0i64;
    let mut rows = calls.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let name = row.get_ref(2)?.as_str()?;
        let local;
        let target = if row.get_ref(4)?.as_str()? == "py_scoped_call" {
            let (key, line) = name.split_once(' ').ok_or("invalid Python call")?;
            local = definition
                .query_row(params![path, key, line.parse::<i64>()?], |r| {
                    r.get::<_, String>(0)
                })
                .optional()?;
            local.as_deref()
        } else {
            let resolved = files.destination(path, name);
            unresolved += i64::from(resolved.is_none());
            resolved
        };
        if let Some(id) = target {
            add.execute(params![
                path,
                row.get_ref(1)?.as_str()?,
                id,
                row.get::<_, i64>(3)?
            ])?;
        }
    }
    // Keep diagnostics separate from immutable extraction facts. Count
    // individual import call references, not lines or distinct endpoints.
    // Publish one summary in the same transaction as the derived edges.
    db.execute_batch(
        "CREATE TABLE IF NOT EXISTS python_coverage(
         slot INTEGER PRIMARY KEY CHECK(slot=1),unresolved INTEGER NOT NULL CHECK(unresolved>=0))",
    )?;
    db.execute(
        "INSERT INTO python_coverage VALUES(1,?1) ON CONFLICT(slot) DO UPDATE
         SET unresolved=excluded.unresolved WHERE unresolved<>excluded.unresolved",
        [unresolved],
    )?;
    Ok(())
}
