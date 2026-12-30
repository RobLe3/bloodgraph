// The client supplies a path selector, never a path for filesystem I/O.
// Resolve it against this transaction's indexed manifest first.
use crate::*;

fn resolve_file(db: &Connection, file: &str) -> Res<String> {
    if file.is_empty()
        || file.len() > 4096
        || Path::new(file)
            .components()
            .any(|c| !matches!(c, Component::Normal(_)))
    {
        return Err("expected an indexed relative path".into());
    }
    let mut stmt=db.prepare_cached(
        "SELECT path FROM files WHERE path=?1 OR (instr(?1,'/')=0 AND substr(path,-length(?1)-1)='/'||?1) LIMIT 2")?;
    let mut matches = stmt.query([file])?;
    let path = matches.next()?.ok_or("file not indexed")?.get(0)?;
    if matches.next()?.is_some() {
        return Err("ambiguous basename; use the relative path".into());
    }
    Ok(path)
}

pub fn select(db: &Connection, request: &str) -> Res<Value> {
    let (symbol, file, line, code, offset, limit, outline): (
        String,
        String,
        u32,
        bool,
        u32,
        u32,
        bool,
    ) = serde_json::from_str(request)?;
    let path = if file.is_empty() && !symbol.is_empty() {
        String::new()
    } else {
        resolve_file(db, &file)?
    };
    if !symbol.is_empty() {
        return rows_filtered(
            db,
            "node",
            &symbol,
            Selection {
                path: &path,
                line,
                code,
                ..Default::default()
            },
        );
    }
    if offset == 0 || !(1..=2000).contains(&limit) {
        return Err("invalid range".into());
    }
    let text = verified(db, &path)?;
    let mut data = Vec::new();
    let mut truncated = false;
    let mut bytes = 0;
    let mut add = |value: String| {
        bytes += value.len() + 1;
        if bytes > 14000 || data.len() >= limit as usize {
            truncated = true;
            return false;
        }
        data.push(value);
        true
    };
    if outline {
        let mut stmt=db.prepare_cached("SELECT start,kind,q FROM symbols WHERE path=? AND start>=? AND kind NOT IN ('file','import','export') ORDER BY start,col,id")?;
        let mut rows = stmt.query(params![path, offset])?;
        while let Some(row) = rows.next()? {
            if !add(format!(
                "{}\t{} {}",
                row.get::<_, usize>(0)?,
                row.get::<_, String>(1)?,
                row.get::<_, String>(2)?
            )) {
                break;
            }
        }
    } else {
        for (i, s) in text
            .split_terminator('\n')
            .enumerate()
            .skip(offset as usize - 1)
        {
            if !add(format!("{}\t{s}", i + 1)) {
                break;
            }
        }
    }
    let mut stmt = db.prepare_cached(
        "SELECT DISTINCT path FROM bindings WHERE target=? AND path<>? ORDER BY path LIMIT 11",
    )?;
    let deps = stmt
        .query_map(params![path, path], |row| row.get::<_, String>(0))?
        .collect::<Result<Vec<_>, _>>()?;
    Ok(json!({"path":path,"data":data,"importers":deps,"truncated":truncated}))
}

pub fn verified(db: &Connection, path: &str) -> Res<String> {
    let hash: String = db.query_row("SELECT hash FROM files WHERE path=?", [path], |r| r.get(0))?;
    let text = source(path)?;
    if digest(text.as_bytes()) != hash {
        return Err("stale source: run sync".into());
    }
    Ok(text)
}

pub fn graph(db: &Connection, request: &str) -> Res<Value> {
    let (op, query, file, kind, limit, offset, depth): (
        String,
        String,
        String,
        String,
        u32,
        u32,
        u32,
    ) = serde_json::from_str(request)?;
    if !matches!(op.as_str(), "query" | "callers" | "callees" | "impact")
        || !(1..=100).contains(&limit)
        || !(1..=5).contains(&depth)
    {
        return Err("unsupported graph request".into());
    }
    let path = if file.is_empty() {
        String::new()
    } else {
        resolve_file(db, &file)?
    };
    rows_filtered(
        db,
        &op,
        &query,
        Selection {
            path: &path,
            kind: &kind,
            depth,
            limit,
            offset,
            ..Default::default()
        },
    )
}
