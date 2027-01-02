// Sibling sources are one candidate compilation scope. Never cross a
// language, directory or declared namespace to find a missing target.
use crate::*;
use std::collections::HashMap;

#[derive(Default)]
struct Scope {
    names: HashMap<String, Option<String>>,
    arities: HashMap<String, usize>,
    calls: Vec<(String, String, String, String, u32)>,
}

pub(super) fn link(db: &Connection) -> Res<()> {
    let mut groups = HashMap::new();
    let mut query = db.prepare(
        "SELECT f.path,f.lang,s.id,s.q,'declaration',NULL,NULL FROM files f
         CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
         WHERE f.lang IN ('csharp','vbnet') AND s.kind NOT IN ('file','namespace','import')
         UNION ALL
         SELECT f.path,f.lang,s.id,s.q,r.kind,r.name,r.line FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols s ON s.id=r.src AND s.path=f.path AND s.kind='method'
         WHERE f.lang IN ('csharp','vbnet') AND r.kind IN ('net_member','net_call')",
    )?;
    let mut rows = query.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let vb = row.get_ref(1)?.as_str()? == "vbnet";
        let directory = path.rsplit_once('/').map_or("", |(dir, _)| dir);
        let scope = groups
            .entry((vb, directory.to_string()))
            .or_insert_with(Scope::default);
        let id: String = row.get(2)?;
        let norm = |s: &str| {
            if vb {
                s.to_ascii_lowercase()
            } else {
                s.to_owned()
            }
        };
        let q = row.get_ref(3)?.as_str()?;
        match row.get_ref(4)?.as_str()? {
            "declaration" => {
                // Check ambiguity before eligibility. A second owner may
                // declare different methods, and private overloads still conflict.
                let key = if q.contains(['[', '@']) {
                    q.split("::")
                        .map(|part| {
                            if vb {
                                part.trim_start_matches('[').trim_end_matches(']')
                            } else {
                                part.trim_start_matches('@')
                            }
                        })
                        .collect::<Vec<_>>()
                        .join("::")
                } else {
                    q.to_owned()
                };
                scope
                    .names
                    .entry(norm(&key))
                    .and_modify(|previous| *previous = None)
                    .or_insert(Some(id));
            }
            "net_member" => {
                scope.arities.insert(id, row.get_ref(5)?.as_str()?.parse()?);
            }
            "net_call" => scope.calls.push((
                path.to_owned(),
                id,
                norm(q),
                norm(row.get_ref(5)?.as_str()?),
                row.get(6)?,
            )),
            _ => unreachable!(),
        }
    }
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    for scope in groups.into_values() {
        for (path, src, q, call, line) in scope.calls {
            let Some((owner, _)) = q.rsplit_once("::") else {
                continue;
            };
            let Some((target, arity)) = call.split_once('/') else {
                continue;
            };
            let Some((receiver, method)) = target.split_once('.') else {
                continue;
            };
            if !matches!(scope.names.get(owner), Some(Some(_)))
                || scope.names.contains_key(&format!("{owner}::{receiver}"))
            {
                continue;
            }
            let class = match owner.rsplit_once("::") {
                Some((ns, _)) => format!("{ns}::{receiver}"),
                None => receiver.to_owned(),
            };
            if !matches!(scope.names.get(&class), Some(Some(_))) {
                continue;
            }
            let Some(Some(dst)) = scope.names.get(&format!("{class}::{method}")) else {
                continue;
            };
            if scope.arities.get(dst) == Some(&arity.parse()?) {
                insert.execute(params![path, src, dst, line])?;
            }
        }
    }
    Ok(())
}
