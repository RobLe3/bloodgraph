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
        "SELECT r.path,f.lang,r.src,r.name,r.line,r.kind FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang IN ('c','cpp') AND r.kind IN ('c_site','c_header_site')",
    )?;
    let mut visible = db.prepare(
        "SELECT r.name FROM files f JOIN refs r ON r.path=f.path
         WHERE f.path=?1 AND f.error='' AND r.kind='c_prototype' AND r.name GLOB ?2",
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
        let declaration;
        let include = (row.get_ref(5)?.as_str()? == "c_header_site").then(|| sig.to_owned());
        let sig = if include.is_some() {
            if !name
                .bytes()
                .all(|c| c.is_ascii_alphanumeric() || c == b'_' || c == b':')
            {
                continue;
            }
            let header = path
                .rsplit_once('/')
                .map_or_else(|| sig.to_owned(), |(dir, _)| format!("{dir}/{sig}"));
            let mut matches = visible.query(params![header, format!("{name} *")])?;
            let Some(first) = matches.next()? else {
                continue;
            };
            declaration = first.get::<_, String>(0)?;
            if matches.next()?.is_some() {
                continue;
            }
            declaration
                .split_once(' ')
                .ok_or("invalid C header prototype")?
                .1
        } else {
            sig
        };
        let key = key(&path, lang, name.to_owned());
        targets.insert(key.clone(), Target::Missing);
        calls.push((
            key,
            path,
            row.get::<_, String>(2)?,
            sig.to_owned(),
            include,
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
         SELECT s.path,f.lang,s.q,s.id,e.name FROM files f
         CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
         LEFT JOIN evidence e ON e.src=s.id
         WHERE f.lang IN ('c','cpp') AND s.kind='function' AND (s.q=s.name OR (f.lang='cpp' AND s.q LIKE '%::%'))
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
    for (key, path, src, sig, include, line) in calls {
        if let Some(Target::Unique {
            path: provider,
            id: dst,
            signature: definition,
        }) = targets.get(&key)
        {
            // An included provider is proven only when the caller uses
            // that same reviewed header. A different file could change linkage.
            let matches = match definition.split_once(' ') {
                Some((signature, header)) => signature == sig && include.as_deref() == Some(header),
                None => definition == &sig,
            };
            if provider != &path && matches {
                insert.execute(params![path, src, dst, line])?;
            }
        }
    }
    Ok(())
}
