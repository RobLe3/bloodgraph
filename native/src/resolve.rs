use crate::*;

// Ordinary src/ crates only. Leave custom module paths, macros and grouped uses unresolved.
fn rust_bindings(db: &Connection, files: &HashSet<&str>) -> Res<()> {
    let mut stmt = db.prepare(
        "SELECT DISTINCT r.path,r.name FROM refs r JOIN files f ON f.path=r.path
         WHERE f.lang='rust' AND r.kind IN ('calls','imports') AND r.name GLOB 'crate::*'",
    )?;
    let mut rows = stmt.query([])?;
    let mut insert = db.prepare_cached("INSERT INTO bindings VALUES(?,?,?,?)")?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let name: String = row.get(1)?;
        let mut parts: Vec<_> = name["crate::".len()..].split("::").collect();
        if parts.len() < 2 || !parts.iter().all(|p| identifier(p)) {
            continue;
        }
        let symbol = parts.pop().unwrap();
        let base = Path::new(&path)
            .ancestors()
            .find(|a| a.ends_with("src"))
            .unwrap_or(Path::new(""));
        let stem = base.join(parts.join("/")).to_string_lossy().into_owned();
        let mut possible = [format!("{stem}.rs"), format!("{stem}/mod.rs")]
            .into_iter()
            .filter(|s| files.contains(s.as_str()));
        let Some(target) = possible.next() else {
            continue;
        };
        if possible.next().is_some() {
            continue;
        }
        insert.execute(params![path, name, target, symbol])?;
        if db.query_row(
            "SELECT EXISTS(SELECT 1 FROM refs WHERE path=? AND name=? AND kind='imports')",
            params![path, name],
            |row| row.get::<_, bool>(0),
        )? {
            insert.execute(params![path, symbol, target, symbol])?;
        }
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
         AND (r.name GLOB 'this.*' OR r.name GLOB 'self.*' OR r.name GLOB 'Self::*')",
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

// Limit inference to explicit, unqualified parameter types and same-file methods.
fn receivers(db: &Connection) -> Res<()> {
    let mut stmt = db.prepare(
        "SELECT r.path,r.src,r.name,r.line,a.sig FROM refs r JOIN files f ON f.path=r.path
         JOIN symbols a ON a.id=r.src WHERE f.lang IN ('typescript','tsx')
         AND r.kind='calls' AND r.name LIKE '%.%'",
    )?;
    let mut rows = stmt.query([])?;
    let mut insert = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(id),'calls',?3,1 FROM symbols
         WHERE path=?1 AND q=?4 AND kind='method' HAVING count(*)=1",
    )?;
    while let Some(row) = rows.next()? {
        let name: String = row.get(2)?;
        let Some((receiver, method)) = name.split_once('.') else {
            continue;
        };
        if !identifier(receiver) || !identifier(method) {
            continue;
        }
        let sig: String = row.get(4)?;
        let Some((args, _)) = sig.strip_prefix('(').and_then(|s| s.split_once(')')) else {
            continue;
        };
        if args.contains(['(', '{', '[', '<', '=']) {
            continue;
        }
        for arg in args.split(',') {
            let Some((param, ty)) = arg.split_once(':') else {
                continue;
            };
            if param.trim() != receiver || !identifier(ty.trim()) {
                continue;
            }
            insert.execute(params![
                row.get::<_, String>(0)?,
                row.get::<_, String>(1)?,
                row.get::<_, i64>(3)?,
                format!("{}::{method}", ty.trim())
            ])?;
            break;
        }
    }
    Ok(())
}

pub fn resolve(db: &Connection, paths: &[String]) -> Res<()> {
    db.execute_batch("DELETE FROM edges WHERE derived=1; DELETE FROM bindings;")?;
    let all: HashSet<_> = paths.iter().map(String::as_str).collect();
    rust_bindings(db, &all)?;
    receivers(db)?;
    owner_calls(db)?;
    let mut imports =
        db.prepare("SELECT path,name,sig FROM symbols WHERE kind='import' AND name LIKE '.%'")?;
    let mut it = imports.query([])?;
    while let Some(row) = it.next()? {
        let (p, m, s): (String, String, String) = (row.get(0)?, row.get(1)?, row.get(2)?);
        let mut path = Path::new(&p).parent().unwrap().to_path_buf();
        let mut valid = true;
        for c in Path::new(&m).components() {
            match c {
                Component::Normal(n) => path.push(n),
                Component::ParentDir => {
                    if !path.pop() {
                        valid = false
                    }
                }
                Component::CurDir => {}
                _ => valid = false,
            }
        }
        if !valid {
            continue;
        }
        let base = path.to_string_lossy();
        let Some(target) = [
            "",
            ".ts",
            ".tsx",
            ".js",
            ".jsx",
            "/index.ts",
            "/index.tsx",
            "/index.js",
            "/index.jsx",
        ]
        .iter()
        .map(|ext| format!("{base}{ext}"))
        .find(|t| all.contains(t.as_str())) else {
            continue;
        };
        if let Some((_, tail)) = s.split_once('{') {
            for binding in tail.split('}').next().unwrap().split(',') {
                let parts: Vec<_> = binding.split_whitespace().collect();
                let (name, alias) = match parts.as_slice() {
                    [a] => (*a, *a),
                    [a, "as", b] => (*a, *b),
                    _ => continue,
                };
                db.prepare_cached("INSERT INTO bindings VALUES(?,?,?,?)")?
                    .execute(params![p, alias, target, name])?;
            }
        }
    }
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
