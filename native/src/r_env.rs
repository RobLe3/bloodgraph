// The R adapter certifies function-only providers and scoped invocation
// sites. Join exact manifest paths; never search for an unqualified name.
use crate::*;
use std::collections::{HashMap, HashSet};

pub(super) fn link(db: &Connection) -> Res<()> {
    let mut providers = HashSet::new();
    let mut sites = Vec::new();
    let mut query = db.prepare(
        "SELECT f.path,r.kind,r.name,r.line FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang='r' AND f.error='' AND r.kind IN ('r_provider','r_env_call')",
    )?;
    let mut rows = query.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        if row.get_ref(1)?.as_str()? == "r_provider" {
            providers.insert(path);
        } else {
            sites.push((path, row.get::<_, String>(2)?, row.get::<_, u32>(3)?));
        }
    }
    if sites.is_empty() || providers.is_empty() {
        return Ok(());
    }

    let mut functions = HashMap::<String, HashMap<String, Option<String>>>::new();
    let mut query = db.prepare(
        "SELECT f.path,s.name,s.id FROM files f
         CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
         WHERE f.lang='r' AND f.error='' AND s.kind='function' AND s.name=s.q",
    )?;
    let mut rows = query.query([])?;
    while let Some(row) = rows.next()? {
        functions
            .entry(row.get(0)?)
            .or_default()
            .entry(row.get(1)?)
            .and_modify(|v| *v = None)
            .or_insert(Some(row.get(2)?));
    }
    let lookup = |path: &str, name: &str| functions.get(path)?.get(name)?.as_ref();
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    for (path, site, line) in sites {
        let mut words = site.splitn(3, ' ');
        let (Some(owner), Some(member), Some(file)) = (words.next(), words.next(), words.next())
        else {
            continue;
        };
        if !providers.contains(file) {
            continue;
        }
        if let (Some(src), Some(dst)) = (lookup(&path, owner), lookup(file, member)) {
            insert.execute(params![path, src, dst, line])?;
        }
    }
    Ok(())
}
