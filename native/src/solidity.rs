// Resolve only named relative imports within the current manifest.
// Do not look for files by basename, load remappings or run build tools.
use crate::*;
use std::collections::HashMap;

fn relative(path: &str, name: &str) -> Option<String> {
    if !name.starts_with("./") && !name.starts_with("../")
        || !name.ends_with(".sol")
        || name.contains(['\\', ':'])
    {
        return None;
    }
    let mut parts: Vec<_> = path.split('/').collect();
    parts.pop();
    for part in name.split('/') {
        match part {
            "" => return None,
            "." => {}
            ".." => {
                parts.pop()?;
            }
            _ => parts.push(part),
        }
    }
    Some(parts.join("/"))
}

#[derive(Default)]
struct Unit {
    names: HashMap<String, usize>,
    imports: HashMap<String, Option<(String, String)>>,
    methods: HashMap<String, Option<String>>,
}

pub(super) fn link(db: &Connection) -> Res<()> {
    let mut units = HashMap::<String, Unit>::new();
    let mut sites = Vec::new();
    let mut query = db.prepare(
        "SELECT f.path,s.q,'declaration',NULL,NULL,NULL FROM files f
         CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
         WHERE f.lang='solidity' AND f.error='' AND s.kind NOT IN ('file','import')
         UNION ALL
         SELECT f.path,s.q,r.kind,r.name,r.src,r.line FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols s ON s.id=r.src AND s.path=f.path
         WHERE f.lang='solidity' AND f.error='' AND r.kind IN ('sol_import','sol_member','sol_call')"
    )?;
    let mut rows = query.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let q: String = row.get(1)?;
        let unit = units.entry(path.clone()).or_default();
        match row.get_ref(2)?.as_str()? {
            "declaration" => *unit.names.entry(q).or_default() += 1,
            "sol_import" => {
                let mut words = row.get_ref(3)?.as_str()?.splitn(3, ' ');
                if let (Some(local), Some(original), Some(uri)) =
                    (words.next(), words.next(), words.next())
                {
                    let dest = relative(&path, uri).map(|p| (p, original.to_string()));
                    unit.imports
                        .entry(local.to_string())
                        .and_modify(|v| *v = None)
                        .or_insert(dest);
                }
            }
            "sol_member" => {
                let sig = row.get_ref(3)?.as_str()?;
                unit.methods
                    .entry(format!("{q} {sig}"))
                    .and_modify(|v| *v = None)
                    .or_insert(Some(row.get(4)?));
            }
            "sol_call" => sites.push((
                path,
                q,
                row.get::<_, String>(3)?,
                row.get::<_, String>(4)?,
                row.get::<_, u32>(5)?,
            )),
            _ => unreachable!(),
        }
    }
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    for (path, q, call, src, line) in sites {
        let unit = &units[&path];
        let mut words = call.split(' ');
        let (Some(role), Some(alias), Some(name), Some(count)) =
            (words.next(), words.next(), words.next(), words.next())
        else {
            continue;
        };
        let Some((owner, _)) = q.rsplit_once("::") else {
            continue;
        };
        if unit.names.contains_key(&format!("{owner}::{alias}")) {
            continue;
        }
        let (dest, original) = match unit.imports.get(alias) {
            Some(Some((from, remote))) if !unit.names.contains_key(alias) => {
                let Some(other) = units.get(from) else {
                    continue;
                };
                (other, remote.as_str())
            }
            None => (unit, alias),
            _ => continue,
        };
        if dest.names.get(original) != Some(&1) {
            continue;
        }
        if let Some(Some(id)) = dest
            .methods
            .get(&format!("{original}::{name} {role} {count}"))
        {
            insert.execute(params![path, src, id, line])?;
        }
    }
    Ok(())
}
