use crate::*;

// IDs on this wire are dense and valid for this transaction only.
pub fn snapshot(db: &Connection, start: &str, end: &str) -> Res<Value> {
    let lookup = |key: &str| -> Res<i64> {
        let (n, id): (usize, Option<i64>) = db.query_row(
            "SELECT count(*),min(rowid) FROM symbols WHERE id=?1 OR name=?1 OR q=?1",
            [key],
            |r| Ok((r.get(0)?, r.get(1)?)),
        )?;
        if n != 1 {
            return Err("path endpoints must be unique; use symbol IDs".into());
        }
        Ok(id.unwrap())
    };
    let source = lookup(start)?;
    let target = lookup(end)?;
    let mut ids = std::collections::HashMap::new();
    let mut labels = Vec::new();
    let mut stmt = db.prepare(
        "SELECT rowid,q,path,start FROM symbols WHERE rowid IN (?1,?2)
         OR EXISTS(SELECT 1 FROM edges WHERE src=symbols.id AND kind IN ('calls','callback_calls'))
         OR EXISTS(SELECT 1 FROM edges WHERE dst=symbols.id AND kind IN ('calls','callback_calls'))
         ORDER BY rowid LIMIT 100001",
    )?;
    let mut rows = stmt.query([source, target])?;
    while let Some(row) = rows.next()? {
        if labels.len() >= 100000 {
            return Err("path node limit exceeded".into());
        }
        ids.insert(row.get::<_, i64>(0)?, labels.len());
        labels.push(format!(
            "{} ({}:{})",
            row.get::<_, String>(1)?,
            row.get::<_, String>(2)?,
            row.get::<_, usize>(3)?
        ));
    }
    let mut links = Vec::new();
    let mut stmt = db.prepare(
        "SELECT DISTINCT a.rowid,b.rowid FROM edges e JOIN symbols a ON a.id=e.src
         JOIN symbols b ON b.id=e.dst WHERE e.kind IN ('calls','callback_calls') ORDER BY 1,2 LIMIT 500001",
    )?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        if links.len() >= 500000 {
            return Err("path edge limit exceeded".into());
        }
        links.push([ids[&row.get::<_, i64>(0)?], ids[&row.get::<_, i64>(1)?]]);
    }
    Ok(json!({"source":ids[&source],"target":ids[&target],"labels":labels,"links":links}))
}
