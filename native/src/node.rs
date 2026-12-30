// The client supplies a path selector, never a path for filesystem I/O.
// Resolve it against this transaction's indexed manifest first.
use crate::*;

fn resolve_file(db: &Connection, file: &str, graph: bool) -> Res<String> {
    if file.is_empty()
        || file.len() > 4096
        || Path::new(file)
            .components()
            .any(|c| !matches!(c, Component::Normal(_)))
    {
        return Err("expected an indexed relative path".into());
    }
    // Resolve full project paths first so a nested duplicate cannot make
    // a root-level file impossible to select. Only graph filters permit
    // multi-component suffixes. Never use a substring as a file selector.
    if db.query_row(
        "SELECT EXISTS(SELECT 1 FROM files WHERE path=?1)",
        [file],
        |r| r.get::<_, bool>(0),
    )? {
        return Ok(file.to_owned());
    }
    if !graph && file.contains('/') {
        return Err("file not indexed".into());
    }
    let mut stmt = db.prepare_cached(
        "SELECT path FROM files WHERE substr(path,-length(?1)-1)='/'||?1 LIMIT 2",
    )?;
    let mut matches = stmt.query([file])?;
    let path = matches.next()?.ok_or("file not indexed")?.get(0)?;
    if matches.next()?.is_some() {
        return Err("ambiguous suffix; use the relative path".into());
    }
    Ok(path)
}

pub fn select(db: &Connection, request: &str, verified: &mut Verified) -> Res<Value> {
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
        resolve_file(db, &file, false)?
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
            verified,
        );
    }
    if offset == 0 || !(1..=2000).contains(&limit) {
        return Err("invalid range".into());
    }
    let text = verified.read(db, &path)?;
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

// One cache per stdio process, never shared across workspaces. Re-read
// the entire file even on a hit: mtime and size cannot prove freshness.
#[derive(Default)]
pub struct Verified {
    bytes: usize,
    entries: std::collections::VecDeque<(String, std::rc::Rc<String>)>,
}

impl Verified {
    fn check(&mut self, hash: String, text: String) -> Res<std::rc::Rc<String>> {
        if let Some((_, cached)) = self.entries.iter().find(|(h, _)| h == &hash) {
            if cached.as_str() != text {
                return Err("stale source: run sync".into());
            }
            return Ok(cached.clone());
        }
        if digest(text.as_bytes()) != hash {
            return Err("stale source: run sync".into());
        }
        let data = std::rc::Rc::new(text);
        const CAP: usize = 8 * 1024 * 1024;
        if (4096..=CAP).contains(&data.capacity()) {
            while self.bytes + data.capacity() > CAP || self.entries.len() >= 256 {
                if let Some((_, old)) = self.entries.pop_front() {
                    self.bytes -= old.capacity();
                }
            }
            self.bytes += data.capacity();
            self.entries.push_back((hash, data.clone()));
        }
        Ok(data)
    }

    pub fn read(&mut self, db: &Connection, path: &str) -> Res<std::rc::Rc<String>> {
        let hash: String = db
            .prepare_cached("SELECT hash FROM files WHERE path=?")?
            .query_row([path], |r| r.get(0))?;
        self.check(hash, source(path)?)
    }
}

#[test]
fn check_all_bytes_and_bound_the_session_cache() {
    let mut verified = Verified::default();
    let data = "x".repeat(8192);
    let hash = digest(data.as_bytes());
    let first = verified.check(hash.clone(), data.clone()).unwrap();
    let second = verified.check(hash.clone(), data).unwrap();
    assert!(std::rc::Rc::ptr_eq(&first, &second));
    assert!(verified.check(hash, "y".repeat(8192)).is_err());
    for i in 0..10 {
        let s = i.to_string().repeat(1024 * 1024);
        verified.check(digest(s.as_bytes()), s).unwrap();
        assert!(verified.bytes <= 8 * 1024 * 1024);
    }
}

pub fn graph(db: &Connection, request: &str) -> Res<Value> {
    let (op, query, file, kind, limit, offset, depth, line, direct): (
        String,
        String,
        String,
        String,
        u32,
        u32,
        u32,
        u32,
        bool,
    ) = serde_json::from_str(request)?;
    if !matches!(op.as_str(), "query" | "callers" | "callees" | "impact")
        || !(1..=100).contains(&limit)
        || !(1..=5).contains(&depth)
        || (line != 0 && file.is_empty())
        || ((line != 0 || direct) && !matches!(op.as_str(), "callers" | "callees"))
    {
        return Err("unsupported graph request".into());
    }
    let path = if file.is_empty() {
        String::new()
    } else {
        resolve_file(db, &file, true)?
    };
    let hits = rows_filtered(
        db,
        &op,
        &query,
        Selection {
            path: &path,
            kind: &kind,
            depth,
            line,
            direct,
            limit,
            offset,
            ..Default::default()
        },
        &mut Verified::default(),
    )?;
    if !matches!(op.as_str(), "callers" | "callees") {
        return Ok(hits);
    }
    // A self-edge describes a selected declaration, not a second
    // declaration. Read it in the same snapshot as the first page.
    let mut recursion = Vec::new();
    if offset == 0 {
        // Start with exact declarations rather than materializing a
        // second seed table or walking every edge in the index.
        static SELF_CALLS: std::sync::LazyLock<String> = std::sync::LazyLock::new(|| {
            format!(
                "SELECT s.path,s.start,s.col,s.kind,s.q,min(e.kind='callback_calls')
            FROM symbols s CROSS JOIN edges e ON e.src=s.id AND e.dst=s.id
            WHERE {EXACT} AND (?2='' OR s.path=?2) AND (?3=0 OR s.start=?3)
              AND (e.kind='calls' OR (?4=0 AND e.kind='callback_calls'))
            GROUP BY s.id ORDER BY s.path,s.start,s.col,s.id LIMIT 9"
            )
        });
        let mut stmt = db.prepare_cached(&SELF_CALLS)?;
        let mut rows = stmt.query(params![query, path, line, direct])?;
        while let Some(row) = rows.next()? {
            recursion.push(json!({
                "path":row.get::<_, String>(0)?,
                "first":row.get::<_, usize>(1)?,
                "column":row.get::<_, usize>(2)?,
                "kind":row.get::<_, String>(3)?,
                "qualified":row.get::<_, String>(4)?,
                "callback":row.get::<_, bool>(5)?,
            }));
        }
    }
    let mut page = json!({"recursion":recursion});
    page["hits"] = hits;
    Ok(page)
}
