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
