// Resolve a closed JS/TS import component with the ordinary resolver.
// Keep the replacement of derived facts in the caller's write transaction.
use crate::*;
use std::collections::HashMap;

fn transfer(
    from: &Connection,
    to: &Connection,
    table: &str,
    paths: &[String],
    predicate: &str,
) -> Res<()> {
    // All identifiers and predicates are internal constants. File names
    // and row values are bound, never interpolated.
    let mut read = from.prepare(&format!("SELECT * FROM {table} WHERE path=? {predicate}"))?;
    let width = read.column_count();
    let slots = vec!["?"; width].join(",");
    let mut put = to.prepare(&format!("INSERT INTO {table} VALUES({slots})"))?;
    for path in paths {
        let mut rows = read.query([path])?;
        while let Some(row) = rows.next()? {
            for i in 0..width {
                put.raw_bind_parameter(
                    i + 1,
                    rusqlite::types::ToSqlOutput::Borrowed(row.get_ref(i)?),
                )?;
            }
            put.raw_execute()?;
        }
    }
    Ok(())
}

pub fn refresh(
    db: &Connection,
    old: &HashMap<String, String>,
    paths: &[String],
    changed: &HashSet<String>,
) -> Res<bool> {
    const CAP: usize = 32;
    let eligible = |p: &str| {
        matches!(
            language(p),
            Some("typescript" | "tsx" | "javascript" | "jsx")
        )
    };
    if changed.len() > CAP || !changed.iter().all(|p| eligible(p)) {
        return Ok(false);
    }
    // A surviving import can acquire or lose its target, or switch between
    // competing targets. Include both resolutions. Imports of removed files
    // no longer contribute outbound facts; forget() already removed those.
    let before = old.keys().map(String::as_str).collect::<HashSet<_>>();
    let after = paths.iter().map(String::as_str).collect::<HashSet<_>>();
    let mut adjacent: HashMap<String, Vec<String>> = HashMap::new();
    let mut imports = db.prepare_cached(modules::DEPENDENCIES)?;
    let mut rows = imports.query([])?;
    while let Some(r) = rows.next()? {
        let parent: String = r.get(0)?;
        let name: String = r.get(1)?;
        let previous = modules::target(&before, &parent, &name);
        let next = modules::target(&after, &parent, &name);
        for file in previous
            .into_iter()
            .chain(next.filter(|_| next != previous))
        {
            adjacent
                .entry(parent.clone())
                .or_default()
                .push(file.to_owned());
            adjacent
                .entry(file.to_owned())
                .or_default()
                .push(parent.clone());
        }
    }
    let mut found = changed.clone();
    let mut stack: Vec<_> = changed.iter().cloned().collect();
    while let Some(p) = stack.pop() {
        for neighbor in adjacent.remove(&p).unwrap_or_default() {
            if found.insert(neighbor.clone()) {
                if found.len() > CAP || !eligible(&neighbor) {
                    return Ok(false);
                }
                stack.push(neighbor);
            }
        }
    }
    let local: Vec<_> = paths
        .iter()
        .filter(|p| found.contains(*p))
        .cloned()
        .collect();
    if local.len() == paths.len() {
        return Ok(false);
    }
    if local.is_empty() {
        return Ok(true);
    }
    // The global bindings pass only follows relative imports for these
    // languages. An alias resolver that adds new dependencies must extend
    // the closure above or opt out of this fast path.
    let mut scratch = Connection::open_in_memory()?;
    let tx = scratch.transaction()?;
    tx.execute_batch(include_str!("schema.sql"))?;
    tx.execute_batch(include_str!("indexes.sql"))?;
    for table in ["files", "symbols", "refs", "static_members"] {
        transfer(db, &tx, table, &local, "")?;
    }
    transfer(db, &tx, "edges", &local, "AND derived=0")?;
    resolve::resolve(&tx, &local)?;
    let mut edges = db.prepare_cached("DELETE FROM edges WHERE path=? AND derived IN (1,3,4)")?;
    let mut bindings = db.prepare_cached("DELETE FROM bindings WHERE path=?")?;
    for p in &local {
        edges.execute([p])?;
        bindings.execute([p])?;
    }
    transfer(&tx, db, "edges", &local, "AND derived IN (1,3,4)")?;
    transfer(&tx, db, "bindings", &local, "")?;
    Ok(true)
}
