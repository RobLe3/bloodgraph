//! Package calls crossing a source directory. Retain the import spelling,
//! not a guessed target, so changing only metadata or a provider relinks it.
use super::{params, Connection, HashMap, Node, Res};

#[derive(Clone, Copy)]
pub(super) enum Import<'a> {
    JavaType(&'a str),
    Static(&'a str),
    Go(&'a str),
}

#[derive(Default)]
pub(super) struct Imports<'a>(HashMap<&'a str, Option<Import<'a>>>);

impl<'a> Imports<'a> {
    pub(super) fn insert(&mut self, name: &'a str, value: Option<Import<'a>>) {
        self.0
            .entry(name)
            .and_modify(|v| *v = None)
            .or_insert(value);
    }

    pub(super) fn contains(&self, name: &str) -> bool {
        self.0.contains_key(name)
    }

    pub(super) fn get(&self, name: &str) -> Option<Import<'a>> {
        self.0.get(name).copied().flatten()
    }
}

pub(super) fn modifier(item: Node, kind: &str) -> bool {
    item.named_child(0).is_some_and(|n| {
        n.kind() == "modifiers" && n.children(&mut n.walk()).any(|x| x.kind() == kind)
    })
}

#[derive(Default)]
enum Selection {
    #[default]
    Missing,
    Unique(String, String),
    Ambiguous,
}

pub(super) fn link(db: &Connection) -> Res<()> {
    let mut sites = db.prepare(
        "SELECT f.lang,r.path,r.src,r.name,r.line FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang IN ('java','go') AND f.error='' AND r.kind='pkg_import_site'",
    )?;
    let mut rows = sites.query([])?;
    let mut wanted = Vec::new();
    let mut targets = HashMap::new();
    let mut go_owners = HashMap::<String, Option<String>>::new();
    let mut java_owners = HashMap::<String, usize>::new();
    let module: Option<String> = db.query_row(
        "SELECT min(target) FROM workspace_entries WHERE owner='' AND name='go:module'",
        [],
        |r| r.get(0),
    )?;
    while let Some(row) = rows.next()? {
        let lang: String = row.get(0)?;
        let caller: String = row.get(1)?;
        let raw: String = row.get(3)?;
        let key = if lang == "go" {
            let Some((package, symbol)) = raw.split_once(' ') else {
                continue;
            };
            let Some(dir) = module
                .as_deref()
                .and_then(|m| package.strip_prefix(m))
                .and_then(|s| s.strip_prefix('/'))
            else {
                continue;
            };
            if dir.split('/').any(|s| {
                s.is_empty()
                    || s.starts_with(['.', '_'])
                    || matches!(s, "internal" | "vendor" | "testdata")
            }) || caller.rsplit_once('/').is_some_and(|(d, _)| d == dir)
            {
                continue;
            }
            go_owners.insert(dir.to_owned(), None);
            format!("{dir} {symbol}")
        } else {
            let Some((owner, _)) = raw.rsplit_once('.') else {
                continue;
            };
            java_owners.insert(owner.to_owned(), 0);
            raw
        };
        let key = (lang, key);
        targets.insert(key.clone(), Selection::Missing);
        wanted.push((key, caller, row.get::<_, String>(2)?, row.get::<_, i64>(4)?));
    }
    if wanted.is_empty() {
        return Ok(());
    }

    // Only collect destinations requested by at least one import. A duplicate
    // declaration blocks the key independently of file visitation order.
    let mut stmt = db.prepare(
        "SELECT f.lang,r.path,r.src,r.name,r.kind FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.error='' AND ((f.lang='go' AND r.kind IN ('pkg_member','pkg_owner'))
              OR (f.lang='java' AND r.kind IN ('pkg_public','pkg_class')))",
    )?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let lang: String = row.get(0)?;
        let path: String = row.get(1)?;
        let raw: String = row.get(3)?;
        let key = if lang == "go" {
            if row.get_ref(4)?.as_str()? == "pkg_owner" {
                if let Some((dir, _)) = path.rsplit_once('/') {
                    if let Some(owner) = go_owners.get_mut(dir) {
                        if owner.as_ref().is_some_and(|prev| prev != &raw) {
                            *owner = Some(String::new());
                        } else {
                            *owner = Some(raw);
                        }
                    }
                }
                continue;
            }
            let Some((pkg, symbol)) = raw.split_once(' ') else {
                continue;
            };
            let Some((dir, _)) = path.rsplit_once('/') else {
                continue;
            };
            if pkg == "main" || symbol.contains('.') {
                continue;
            }
            format!("{dir} {symbol}")
        } else {
            if row.get_ref(4)?.as_str()? == "pkg_class" {
                if let Some(count) = java_owners.get_mut(&super::java_key(&raw).0.replace(' ', "."))
                {
                    *count += 1;
                }
                continue;
            }
            raw
        };
        if let Some(slot) = targets.get_mut(&(lang, key)) {
            *slot = match slot {
                Selection::Missing => Selection::Unique(path, row.get(2)?),
                _ => Selection::Ambiguous,
            };
        }
    }
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    for (key, caller, src, line) in wanted {
        let unique = if key.0 == "go" {
            key.1.split_once(' ').is_some_and(
                |(dir, _)| matches!(go_owners.get(dir),Some(Some(pkg)) if !pkg.is_empty()),
            )
        } else {
            key.1
                .rsplit_once('.')
                .is_some_and(|(owner, _)| java_owners.get(owner) == Some(&1))
        };
        if !unique {
            continue;
        }
        if let Some(Selection::Unique(dest, id)) = targets.get(&key) {
            if &caller != dest {
                insert.execute(params![caller, src, id, line])?;
            }
        }
    }
    Ok(())
}
