use super::{Connection, Res};

// Each language has its own package graph. A repeated owner is ambiguous
// even if only one file has the requested member. Resolve call occurrences,
// not distinct lines: foo() + foo() must survive as two edges.
pub(crate) fn link(db: &Connection) -> Res<()> {
    db.execute_batch(
        "WITH facts AS MATERIALIZED (
           SELECT f.lang,r.path,r.name,r.line,r.src,r.kind
           FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
           WHERE f.lang IN ('kotlin','scala') AND f.error=''
             AND r.kind IN ('jvm_owner','jvm_member','jvm_call','jvm_field','jvm_field_call')
         ), owners AS (
           SELECT lang,name,min(path) path FROM facts WHERE kind='jvm_owner'
           GROUP BY lang,name HAVING count(*)=1
         ), members AS (
           SELECT lang,path,line,substr(name,1,instr(name,' ')-1) q,
                  substr(name,instr(name,' ')+1) signature
           FROM facts WHERE kind='jvm_member'
         ), targets AS (
           SELECT t.lang,t.signature,min(s.id) dst FROM members t
           JOIN owners o ON o.path=t.path AND o.lang=t.lang
             AND o.name=substr(t.signature,1,instr(t.signature,' ')-1)
           CROSS JOIN symbols s INDEXED BY sym_q ON s.path=t.path AND s.q=t.q
             AND s.kind='method' AND s.start=t.line
           GROUP BY t.lang,t.signature HAVING count(*)=1
         ), fields AS (
           SELECT f.lang,substr(f.name,1,instr(f.name,' ')-1) field,
                  min(substr(f.name,instr(f.name,' ')+1)) target
           FROM facts f JOIN owners o ON o.path=f.path AND o.lang=f.lang
             AND o.name=substr(f.name,1,instr(f.name,'#')-1)
           WHERE f.kind='jvm_field'
           GROUP BY f.lang,field HAVING count(*)=1
         ), calls AS (
           SELECT path,src,lang,name,line FROM facts WHERE kind='jvm_call'
           UNION ALL
           SELECT c.path,c.src,c.lang,f.target||substr(c.name,instr(c.name,' ')),c.line
           FROM facts c JOIN fields f ON f.lang=c.lang
             AND f.field=substr(c.name,1,instr(c.name,' ')-1)
           WHERE c.kind='jvm_field_call'
         )
         INSERT INTO edges
         SELECT r.path,r.src,t.dst,'calls',r.line,1 FROM calls r
         JOIN targets t ON r.lang=t.lang AND r.name=t.signature
         JOIN symbols caller ON caller.id=r.src AND caller.kind IN ('function','method');",
    )?;
    Ok(())
}

// This is intentionally separate from language-local dispatch. An ordinary
// Scala Obj.m() is not Kotlin's Obj.INSTANCE.m(). A Java interface isn't
// necessarily an annotation. Require the exact syntax proof on both sides.
pub(crate) fn bridge(db: &Connection) -> Res<()> {
    use rusqlite::params;
    use std::{collections::HashMap, path::Path};

    // Include competitors even when they cannot supply a valid destination.
    // Key by package and top-level owner; reject collisions across source sets.
    let mut owners = HashMap::<String, Option<(String, String, i64)>>::new();
    let mut stmt = db.prepare_cached(
        "SELECT r.name,r.path,f.lang,r.line
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang IN ('kotlin','scala') AND r.kind='jvm_owner'
         UNION ALL
         SELECT replace(s.q,'::','.'),s.path,f.lang,s.start
         FROM files f CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
         WHERE f.lang='java' AND s.kind IN ('interface','class','enum')",
    )?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let q: String = row.get(0)?;
        let name = q.strip_prefix("type:").unwrap_or(&q);
        owners
            .entry(name.to_owned())
            .and_modify(|slot| *slot = None)
            .or_insert(Some((row.get(1)?, row.get(2)?, row.get(3)?)));
    }
    let mut declarations = HashMap::new();
    let mut annotations = HashMap::new();
    let mut sites = Vec::new();
    let mut stmt = db.prepare_cached(
        "SELECT r.path,r.src,r.name,r.line,f.lang,s.kind,s.q
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols s ON s.id=r.src AND s.path=r.path
         WHERE f.lang IN ('java','kotlin','scala') AND f.error='' AND r.kind='jvm_bridge'",
    )?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let (file, src, fact, line, lang, kind, q): (
            String,
            String,
            String,
            i64,
            String,
            String,
            String,
        ) = (
            row.get(0)?,
            row.get(1)?,
            row.get(2)?,
            row.get(3)?,
            row.get(4)?,
            row.get(5)?,
            row.get(6)?,
        );
        if matches!(
            (lang.as_str(), kind.as_str()),
            ("kotlin", "class") | ("scala", "method" | "function")
        ) && (fact.starts_with("apply ") || fact.starts_with("use "))
        {
            sites.push((file, src, fact, line));
        } else if fact == "annotation" && lang == "java" && kind == "interface" {
            annotations.insert((file, format!("use {}", q.replace("::", "."))), src);
        } else if lang == "kotlin" {
            declarations.insert((file, fact), line);
        }
    }

    let mut symbol = db.prepare_cached(
        "SELECT CASE WHEN count(*)=1 THEN min(id) END FROM symbols INDEXED BY sym_q
         WHERE path=? AND q=? AND kind=? AND start=?",
    )?;
    let mut edge = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,1)")?;
    for (path, src, fact, line) in sites {
        let peer = |name: &str, lang: &str| {
            let (file, language, start) = owners.get(name)?.as_ref()?;
            (language == lang && Path::new(file).parent() == Path::new(&path).parent())
                .then_some((file, *start))
        };
        let mut emit = |id: &str, kind: &str| edge.execute(params![path, src, id, kind, line]);
        match fact.split_ascii_whitespace().collect::<Vec<_>>().as_slice() {
            ["use", name] => {
                let Some((file, _)) = peer(name, "java") else {
                    continue;
                };
                if let Some(id) = annotations.get(&(file.clone(), fact.clone())) {
                    emit(id, "decorates")?;
                }
            }
            ["apply", object, method, argument, arity] => {
                let Some((host, object_line)) = peer(object, "kotlin") else {
                    continue;
                };
                let Some((file, argument_line)) = peer(argument, "kotlin") else {
                    continue;
                };
                let Some(method_line) = declarations
                    .get(&(host.clone(), format!("method {object} {method} {argument}")))
                else {
                    continue;
                };
                let Some(start) =
                    declarations.get(&(file.clone(), format!("ctor {argument} {arity}")))
                else {
                    continue;
                };
                if *start != argument_line {
                    continue;
                }
                let (Some((pkg, owner)), Some((_, ty))) =
                    (object.rsplit_once('.'), argument.rsplit_once('.'))
                else {
                    continue;
                };
                let mut lookup = |file: &str, q: String, kind: &str, line: i64| {
                    symbol.query_row(params![file, q, kind, line], |r| {
                        r.get::<_, Option<String>>(0)
                    })
                };
                let (Some(receiver), Some(arg), Some(target)) = (
                    lookup(host, format!("{pkg}::{owner}"), "class", object_line)?,
                    lookup(file, format!("{pkg}::{ty}"), "class", argument_line)?,
                    lookup(
                        host,
                        format!("{pkg}::{owner}::{method}"),
                        "method",
                        *method_line,
                    )?,
                ) else {
                    continue;
                };
                emit(&receiver, "references")?;
                emit(&arg, "instantiates")?;
                emit(&target, "calls")?;
            }
            _ => (),
        }
    }
    Ok(())
}
