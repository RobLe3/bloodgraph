// Link only a visible, fixed prototype to a unique sibling external
// definition. Never resolve a free C/C++ call from a bare name alone.
use crate::*;
use std::collections::HashMap;

enum Target {
    Missing,
    Unique {
        path: String,
        id: String,
        signature: String,
    },
    Ambiguous,
}

fn key(path: &str, lang: String, name: String) -> (String, String, String) {
    (
        path.rsplit_once('/').map_or("", |(dir, _)| dir).to_owned(),
        lang,
        name,
    )
}

fn source(path: &str, lang: &str) -> bool {
    matches!(
        (lang, path.rsplit_once('.').map(|(_, ext)| ext)),
        ("c", Some("c")) | ("cpp", Some("cc" | "cpp" | "cxx" | "C"))
    )
}

pub fn link(db: &Connection) -> Res<()> {
    let mut sites = db.prepare(
        "SELECT r.path,f.lang,r.src,r.name,r.line FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang IN ('c','cpp') AND r.kind='c_site'",
    )?;
    let mut rows = sites.query([])?;
    let mut calls = Vec::new();
    let mut targets = HashMap::new();
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let lang: String = row.get(1)?;
        if !source(&path, &lang) {
            continue;
        }
        let site: String = row.get(3)?;
        let (name, sig) = site.split_once(' ').ok_or("invalid C linkage site")?;
        let key = key(&path, lang, name.to_owned());
        targets.insert(key.clone(), Target::Missing);
        calls.push((
            key,
            path,
            row.get::<_, String>(2)?,
            sig.to_owned(),
            row.get::<_, i64>(4)?,
        ));
    }
    if calls.is_empty() {
        return Ok(());
    }

    // Unclassified definitions block a link; only proven file-local
    // functions are irrelevant. A type mismatch must not break a tie.
    let mut defs = db.prepare(
        "WITH evidence AS MATERIALIZED (
           SELECT r.src,r.kind,r.name FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
           WHERE f.lang IN ('c','cpp') AND r.kind IN ('c_external','c_internal')
         )
         SELECT s.path,f.lang,s.name,s.id,e.name FROM files f
         CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
         LEFT JOIN evidence e ON e.src=s.id
         WHERE f.lang IN ('c','cpp') AND s.kind='function' AND s.q=s.name
         AND e.kind IS NOT 'c_internal'")?;
    let mut rows = defs.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let lang: String = row.get(1)?;
        let candidate = source(&path, &lang);
        if let Some(slot) = targets.get_mut(&key(&path, lang, row.get(2)?)) {
            *slot = match (&*slot, candidate, row.get::<_, Option<String>>(4)?) {
                (Target::Missing, true, Some(signature)) => Target::Unique {
                    path,
                    id: row.get(3)?,
                    signature,
                },
                _ => Target::Ambiguous,
            };
        }
    }
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?1,?2,?3,'calls',?4,1)")?;
    for (key, path, src, sig, line) in calls {
        if let Some(Target::Unique {
            path: provider,
            id: dst,
            signature: definition,
        }) = targets.get(&key)
        {
            if provider != &path && definition == &sig {
                insert.execute(params![path, src, dst, line])?;
            }
        }
    }
    Ok(())
}
