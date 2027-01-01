// Single-file Ruby lookup for statically named modules. A missing mixin
// may hide every later method. Never skip past it or guess across files.
use crate::*;

enum Lookup {
    Found(String),
    Absent,
    Unknown,
}

fn visit(
    db: &Connection,
    path: &str,
    owner: &str,
    name: &str,
    expected: &str,
    seen: &mut HashSet<String>,
) -> Res<Lookup> {
    if seen.len() >= 32 || !seen.insert(owner.to_owned()) {
        return Ok(Lookup::Unknown);
    }
    let mut def=db.prepare_cached(
        "SELECT min(id),min(kind) FROM symbols WHERE path=? AND q=? AND kind IN ('class','module') HAVING count(*)=1"
    )?;
    let mut defs = def.query(params![path, owner])?;
    let Some(row) = defs.next()? else {
        return Ok(Lookup::Unknown);
    };
    if !expected.is_empty() && row.get_ref(1)?.as_str()? != expected {
        return Ok(Lookup::Unknown);
    }
    let id: String = row.get(0)?;
    drop(defs);
    drop(def);
    let links = db.prepare_cached(
        "SELECT kind,name FROM refs WHERE path=? AND src=? AND kind IN ('extends','rb_include','rb_prepend','rb_unknown') ORDER BY line DESC,rowid DESC"
    )?.query_map(params![path,id],|r|Ok((r.get::<_,String>(0)?,r.get::<_,String>(1)?)))?.collect::<Result<Vec<_>,_>>()?;
    if links.iter().any(|(k, _)| k == "rb_unknown") {
        return Ok(Lookup::Unknown);
    }
    for (stage, kind) in [
        ("rb_prepend", "module"),
        ("direct", ""),
        ("rb_include", "module"),
        ("extends", "class"),
    ] {
        if stage == "direct" {
            let q = format!("{owner}::{name}");
            let count:i64=db.query_row(
                "SELECT count(*) FROM symbols s WHERE path=? AND q=? AND kind='method' AND NOT EXISTS(SELECT 1 FROM static_members WHERE id=s.id)",
                params![path,q],|r|r.get(0))?;
            if count != 0 {
                return Ok(if count == 1 {
                    Lookup::Found(q)
                } else {
                    Lookup::Unknown
                });
            }
        } else {
            for (_, target) in links.iter().filter(|(k, _)| k == stage) {
                if !resolve::identifier(target) {
                    return Ok(Lookup::Unknown);
                }
                match visit(db, path, target, name, kind, seen)? {
                    Lookup::Absent => (),
                    hit => return Ok(hit),
                }
            }
        }
    }
    Ok(Lookup::Absent)
}

pub fn lookup(
    db: &Connection,
    path: &str,
    owner: &str,
    name: &str,
    caller: &str,
) -> Res<Option<String>> {
    // Includes and prepends affect instance lookup, not class methods.
    let static_call: bool = db.query_row(
        "SELECT EXISTS(SELECT 1 FROM static_members WHERE id=?)",
        [caller],
        |r| r.get(0),
    )?;
    if static_call {
        return Ok(Some(format!("{owner}::{name}")));
    }
    Ok(
        match visit(db, path, owner, name, "", &mut HashSet::new())? {
            Lookup::Found(q) => Some(q),
            _ => None,
        },
    )
}

// Require a unique constant across the explicitly loaded files. A second
// definition (even with different methods) may reopen the first module.
pub fn relative(db: &Connection) -> Res<()> {
    use std::collections::HashMap;
    let mut owners = HashMap::<String, Vec<String>>::new();
    let mut loads = HashMap::<String, HashSet<String>>::new();
    let mut members = HashMap::new();
    let mut sites = Vec::new();
    let mut read=db.prepare(
        "SELECT r.path,r.kind,r.name,r.line FROM files f CROSS JOIN refs r INDEXED BY refs_path
         ON r.path=f.path WHERE f.lang='ruby' AND f.error='' AND r.kind IN ('rb_load','rb_owner','rb_singleton','rb_site')")?;
    let mut rows = read.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let name: String = row.get(2)?;
        let line: i64 = row.get(3)?;
        match row.get_ref(1)?.as_str()? {
            "rb_load" => {
                loads.entry(path).or_default().insert(name);
            }
            "rb_owner" => owners.entry(path).or_default().push(name),
            "rb_singleton" => {
                members.insert((path, name), line);
            }
            _ => sites.push((path, name, line)),
        }
    }
    let mut visible = HashMap::new();
    for (path, files) in loads {
        let mut classes = HashMap::new();
        if files.iter().all(|file| owners.contains_key(file)) {
            for file in files {
                for owner in &owners[&file] {
                    classes
                        .entry(owner.as_str())
                        .and_modify(|v| *v = None)
                        .or_insert(Some(file.clone()));
                }
            }
            visible.insert(path, classes);
        }
    }
    let mut insert = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,min(a.id),min(b.id),'calls',?7,1
         FROM symbols a CROSS JOIN symbols b INDEXED BY sym_q
         JOIN static_members st ON st.id=b.id AND st.path=b.path
         WHERE a.path=?1 AND a.kind='function' AND a.q=?2 AND a.start=?3
          AND b.path=?4 AND b.kind='method' AND b.q=?5 AND b.start=?6
         HAVING count(*)=1",
    )?;
    for (path, site, line) in sites {
        let Some((start, rest)) = site.split_once(' ') else {
            continue;
        };
        let Some((caller, key)) = rest.split_once(' ') else {
            continue;
        };
        let Some((qualified, _)) = key.rsplit_once('/') else {
            continue;
        };
        let Some((owner, _)) = qualified.split_once("::") else {
            continue;
        };
        let Some(Some(provider)) = visible.get(&path).and_then(|classes| classes.get(owner)) else {
            continue;
        };
        let Some(target) = members.get(&(provider.clone(), key.to_owned())) else {
            continue;
        };
        insert.execute(params![
            path,
            caller,
            start.parse::<i64>()?,
            provider,
            qualified,
            target,
            line
        ])?;
    }
    Ok(())
}
