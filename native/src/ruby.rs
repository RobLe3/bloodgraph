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

// Bind class relationships only where the lexical path itself identifies
// the class. Never search by last segment, infer an instance from a method,
// or fall through a missing nested declaration to a project-wide name.
pub fn scoped_classes(db: &Connection) -> Res<()> {
    let mut replaced = HashSet::new();
    let mut changed = HashSet::new();
    let mut masks = db.prepare(
        "SELECT r.name,r.kind FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang='ruby' AND r.kind IN ('rb_class_replaced','rb_static_changed')",
    )?;
    let mut mutations = masks.query([])?;
    while let Some(row) = mutations.next()? {
        let path: String = row.get(0)?;
        if row.get_ref(1)?.as_str()? == "rb_class_replaced" {
            replaced.insert(path);
        } else {
            changed.insert(path);
        }
    }

    let mut refs = db.prepare(
        "SELECT r.path,r.src,r.name,r.kind,r.line,s.q,s.name,s.start
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols s ON s.id=r.src WHERE f.lang='ruby' AND (
           (r.kind='extends' AND s.kind='class') OR
           (r.kind IN ('references','rb_class_call') AND s.kind IN ('method','function')))",
    )?;
    let mut class = db.prepare_cached(
        "WITH candidate AS (
         SELECT min(t.id) AS id,min(t.start) AS start FROM symbols t INDEXED BY sym_q
         JOIN files f ON f.path=t.path AND f.lang='ruby'
         WHERE t.q IN (?1,'::'||?1) AND t.kind IN ('class','module','variable')
         HAVING count(*)=1 AND min(t.q)=?1 AND min(t.kind)='class' AND min(t.path)=?2)
         SELECT id,start FROM candidate c WHERE EXISTS(SELECT 1 FROM refs r INDEXED BY refs_path
             WHERE r.path=?2 AND r.kind='rb_class' AND r.src=c.id)",
    )?;
    let mut member = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(m.id),'calls',?3,1
         FROM symbols m INDEXED BY sym_q
         JOIN static_members st ON st.id=m.id
         JOIN refs r INDEXED BY refs_path ON r.src=m.id AND r.path=?1 AND r.kind='rb_self_arity'
         WHERE m.path=?1 AND m.q=?4 AND m.kind='method' AND r.name IN (?5,'*')
           AND (SELECT count(*) FROM symbols s INDEXED BY sym_q WHERE s.path=?1 AND s.q=?4 AND s.kind='method')=1
         HAVING count(*)=1"
    )?;
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,1)")?;
    let mut rows = refs.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let source = row.get_ref(1)?.as_str()?;
        let name = row.get_ref(2)?.as_str()?;
        let kind = row.get_ref(3)?.as_str()?;
        let line = row.get::<_, i64>(4)?;
        let q = row.get_ref(5)?.as_str()?;
        let leaf = row.get_ref(6)?.as_str()?;
        let Some(scope) = q.strip_suffix(leaf) else {
            continue;
        };
        let (raw, call) = if kind == "rb_class_call" {
            let Some((receiver, args)) = name.split_once(' ') else {
                continue;
            };
            (receiver, args.split_once(' '))
        } else {
            (name, None)
        };
        let target = raw.strip_prefix("::").unwrap_or(raw);
        if !target.split("::").all(|part| {
            resolve::identifier(part) && part.starts_with(|c: char| c.is_ascii_uppercase())
        }) {
            continue;
        }
        let qualified = if raw == target {
            format!("{scope}{target}")
        } else {
            target.to_owned()
        };
        if changed.contains(&qualified) && kind == "rb_class_call" {
            continue;
        }
        if !replaced.is_empty()
            && (replaced.contains(&qualified)
                || qualified
                    .match_indices("::")
                    .any(|(i, _)| replaced.contains(&qualified[..i])))
        {
            continue;
        }
        let mut candidates = class.query(params![qualified, path])?;
        let Some(found) = candidates.next()? else {
            continue;
        };
        let id = found.get_ref(0)?.as_str()?;
        match (kind, call) {
            ("rb_class_call", Some((method, arity))) if resolve::identifier(method) => {
                member.execute(params![
                    path,
                    source,
                    line,
                    format!("{qualified}::{method}"),
                    arity
                ])?;
            }
            ("extends", _) if found.get::<_, i64>(1)? >= row.get::<_, i64>(7)? => (),
            ("references" | "extends", _) if id != source => {
                insert.execute(params![path, source, id, kind, line])?;
            }
            _ => (),
        }
    }
    Ok(())
}
