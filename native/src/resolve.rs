use crate::*;

// Ordinary src/ crates only. Leave custom module paths, macros and wildcard uses unresolved.
fn rust_bindings(db: &Connection, files: &HashSet<&str>) -> Res<()> {
    let mut stmt = db.prepare(
        "SELECT DISTINCT r.path,r.name,r.kind FROM refs r JOIN files f ON f.path=r.path
         WHERE f.lang='rust' AND r.kind IN ('calls','rust_use','implements') AND r.name GLOB 'crate::*'",
    )?;
    let mut rows = stmt.query([])?;
    let mut insert = db.prepare_cached("INSERT INTO bindings VALUES(?,?,?,?)")?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let name: String = row.get(1)?;
        let (full, local) = if row.get::<_, String>(2)? == "rust_use" {
            let Some((full, alias)) = name.split_once(" as ") else {
                continue;
            };
            if !identifier(alias) {
                continue;
            }
            (full, alias)
        } else {
            (name.as_str(), name.as_str())
        };
        let mut parts: Vec<_> = full["crate::".len()..].split("::").collect();
        if !parts.iter().all(|p| identifier(p)) {
            continue;
        }
        let symbol = parts.pop().unwrap();
        let base = Path::new(&path)
            .ancestors()
            .find(|a| a.ends_with("src"))
            .unwrap_or(Path::new(""));
        let stem = base.join(parts.join("/")).to_string_lossy().into_owned();
        let choices = if parts.is_empty() {
            [base.join("lib.rs"), base.join("main.rs")].map(|p| p.to_string_lossy().into_owned())
        } else {
            [format!("{stem}.rs"), format!("{stem}/mod.rs")]
        };
        let mut possible = choices.into_iter().filter(|s| files.contains(s.as_str()));
        let Some(target) = possible.next() else {
            continue;
        };
        if possible.next().is_some() {
            continue;
        }
        insert.execute(params![path, local, target, symbol])?;
    }
    Ok(())
}

fn identifier(s: &str) -> bool {
    !s.is_empty() && s.chars().all(|c| c == '_' || c.is_alphanumeric())
}

// Keep the owner's prefix intact. A nested receiver (self.child.send) is
// not the same thing as a call on self, even if both types have a send.
fn owner_calls(db: &Connection) -> Res<()> {
    let mut stmt = db.prepare(
        "SELECT r.path,r.src,r.name,r.line,a.q,f.lang FROM refs r
         JOIN symbols a ON a.id=r.src JOIN files f ON f.path=r.path
         WHERE r.kind='calls' AND a.kind='method'
         AND (r.name GLOB 'this.*' OR r.name GLOB 'self.*' OR r.name GLOB 'Self::*' OR f.lang='ruby')",
    )?;
    let mut rows = stmt.query([])?;
    let mut insert = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(id),'calls',?3,1 FROM symbols
         WHERE path=?1 AND q=?4 AND kind='method' HAVING count(*)=1",
    )?;
    while let Some(row) = rows.next()? {
        let name: String = row.get(2)?;
        let owner: String = row.get(4)?;
        let lang: String = row.get(5)?;
        let Some((prefix, _)) = owner.rsplit_once("::") else {
            continue;
        };
        let method = match lang.as_str() {
            "ruby" => Some(name.strip_prefix("self.").unwrap_or(&name)),
            "rust" => name
                .strip_prefix("self.")
                .or_else(|| name.strip_prefix("Self::")),
            "javascript" | "typescript" | "jsx" | "tsx" => name.strip_prefix("this."),
            _ => None,
        };
        let Some(method) = method.filter(|s| identifier(s)) else {
            continue;
        };
        insert.execute(params![
            row.get::<_, String>(0)?,
            row.get::<_, String>(1)?,
            row.get::<_, i64>(3)?,
            format!("{prefix}::{method}")
        ])?;
    }
    Ok(())
}

// A single named parameter or this.field can supply the static type. Never
// collapse a nested access to this.method, or guess from a global name.
fn parameter_type<'a>(sig: &'a str, receiver: &str) -> Option<&'a str> {
    let (args, _) = sig.strip_prefix('(')?.split_once(')')?;
    if args.contains(['(', '{', '[', '<', '=']) {
        return None;
    }
    args.split(',')
        .filter_map(|arg| arg.split_once(':'))
        .find_map(|(name, ty)| {
            (name.trim() == receiver && identifier(ty.trim())).then_some(ty.trim())
        })
}

fn receivers(db: &Connection) -> Res<()> {
    let mut stmt = db.prepare(
        "SELECT r.path,r.src,r.name,r.line,a.sig,a.q,a.kind FROM refs r
         JOIN files f ON f.path=r.path JOIN symbols a ON a.id=r.src
         WHERE f.lang IN ('typescript','tsx') AND r.kind='calls' AND r.name LIKE '%.%'",
    )?;
    let mut rows = stmt.query([])?;
    let mut field = db.prepare_cached(
        "SELECT min(sig) FROM symbols WHERE path=? AND q=? AND kind='property' HAVING count(*)=1",
    )?;
    let mut insert = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?1,?4 UNION SELECT target,name FROM temp.type_bindings WHERE path=?1 AND alias=?4
         ), owners AS MATERIALIZED (
           SELECT t.q,t.path FROM candidates b CROSS JOIN symbols t INDEXED BY sym_q ON t.path=b.path AND t.q=b.name
           WHERE t.kind IN ('class','interface')
         ) INSERT INTO edges SELECT ?1,?2,min(m.id),'calls',?3,1
           FROM owners o CROSS JOIN symbols m INDEXED BY sym_q ON m.path=o.path AND m.q=o.q||'::'||?5 AND m.kind='method'
           WHERE (SELECT count(*) FROM owners)=1 HAVING count(*)=1",
    )?;
    while let Some(row) = rows.next()? {
        let name: String = row.get(2)?;
        let Some((receiver, method)) = name.rsplit_once('.') else {
            continue;
        };
        if !identifier(method) {
            continue;
        }
        let path: String = row.get(0)?;
        let sig: String = row.get(4)?;
        let property: String;
        let ty = if let Some(key) = receiver.strip_prefix("this.") {
            if !identifier(key) || row.get::<_, String>(6)? != "method" {
                continue;
            }
            let q: String = row.get(5)?;
            let Some((owner, _)) = q.rsplit_once("::") else {
                continue;
            };
            let mut props = field.query(params![path, format!("{owner}::{key}")])?;
            let Some(hit) = props.next()? else {
                continue;
            };
            property = hit.get(0)?;
            let Some((ty, field_name)) = property.split_once(' ') else {
                continue;
            };
            if !identifier(ty) || field_name != key {
                continue;
            }
            ty
        } else {
            if receiver == "this" || !identifier(receiver) {
                continue;
            }
            let Some(ty) = parameter_type(&sig, receiver) else {
                continue;
            };
            ty
        };
        insert.execute(params![
            path,
            row.get::<_, String>(1)?,
            row.get::<_, i64>(3)?,
            ty,
            method
        ])?;
    }
    Ok(())
}

// Effect requirements are contracts, not concrete runtime calls. Only link
// operations inside a matched implementation and its declared interface.
fn blood_contracts(db: &Connection) -> Res<()> {
    db.execute_batch(
        "
        INSERT INTO edges
        SELECT r.path,r.src,min(s.id),r.kind,r.line,1 FROM refs r
        JOIN symbols owner ON owner.id=r.src
        JOIN files f ON f.path=r.path AND f.lang='blood'
        JOIN symbols s ON s.q=r.name
        JOIN files d ON d.path=s.path AND d.lang='blood'
        WHERE (r.kind='needs' AND s.kind='service')
           OR (r.kind='implements' AND ((owner.kind='impl' AND s.kind='trait')
               OR (owner.kind='layer' AND s.kind='service')))
        GROUP BY r.rowid HAVING count(*)=1;

        INSERT INTO edges
        SELECT m.path,m.id,min(op.id),'implements',m.start,1
        FROM edges pair
        JOIN edges child ON child.src=pair.src AND child.kind='contains'
        JOIN symbols m ON m.id=child.dst AND m.kind='function'
        JOIN edges member ON member.src=pair.dst AND member.kind='contains'
        JOIN symbols op ON op.id=member.dst AND op.kind='function' AND op.name=m.name
        JOIN files f ON f.path=m.path AND f.lang='blood'
        WHERE pair.kind='implements' AND pair.derived=1
        GROUP BY m.id HAVING count(DISTINCT op.id)=1;
    ",
    )?;
    Ok(())
}

pub fn resolve(db: &Connection, paths: &[String]) -> Res<()> {
    db.execute_batch("DELETE FROM edges WHERE derived=1; DELETE FROM bindings;")?;
    let all: HashSet<_> = paths.iter().map(String::as_str).collect();
    rust_bindings(db, &all)?;
    rust::relations(db)?;
    blood_contracts(db)?;
    modules::bind(db, &all)?;
    receivers(db)?;
    owner_calls(db)?;
    // Only link calls with a single matching declaration. Never select by global popularity.
    db.execute_batch("WITH choices AS (
      SELECT r.rowid k,r.path,r.src,s.id dst,r.line FROM refs r JOIN symbols s ON s.path=r.path AND s.name=r.name
       JOIN files local ON local.path=r.path AND local.lang!='blood' WHERE r.kind='calls' AND s.kind IN ('function','class','variable','constant')
      UNION ALL
      SELECT r.rowid,r.path,r.src,s.id,r.line FROM refs r JOIN bindings b ON b.path=r.path AND b.alias=r.name
       JOIN symbols s ON s.path=b.target AND s.name=b.name JOIN files target ON target.path=b.target
       WHERE (s.exported=1 OR (target.lang='rust' AND s.kind='function')) AND r.kind='calls'
      UNION ALL
      SELECT r.rowid,r.path,r.src,s.id,r.line FROM refs r JOIN files f ON f.path=r.path AND f.lang='blood'
       JOIN symbols s ON s.q=r.name
       JOIN files dest ON dest.path=s.path AND dest.lang='blood' WHERE r.kind='calls' AND s.kind='function'
    ) INSERT INTO edges SELECT path,src,min(dst),'calls',line,1 FROM choices GROUP BY k HAVING count(DISTINCT dst)=1;")?;
    Ok(())
}
