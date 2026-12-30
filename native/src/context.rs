// Bound the expansion in one read transaction. Use IDs throughout:
// identically named symbols in different modules are not interchangeable.
use crate::*;
use std::collections::BTreeSet;

pub fn fetch(db: &Connection, request: &str, verified: &mut node::Verified) -> Res<Value> {
    let (query, limit, code): (String, usize, bool) = serde_json::from_str(request)?;
    if !(1..=100).contains(&limit) || query.len() > 4096 || query.trim().is_empty() {
        return Err("invalid context request".into());
    }
    let raw = rows_filtered(
        db,
        "query",
        &query,
        Selection {
            limit: limit.min(3) as u32,
            ..Default::default()
        },
        verified,
    )?;
    let hits = raw.as_array().ok_or("missing search hits")?;
    let mut ids = Vec::new();
    for hit in hits {
        ids.push(hit["id"].as_str().ok_or("missing hit id")?.to_owned());
    }
    let seeds = ids.len();
    let mut more = hits
        .first()
        .and_then(|h| h["matched"].as_u64())
        .unwrap_or(0)
        > seeds as u64;
    let mut neighbors = db.prepare_cached(
        "SELECT src,dst,min(line),kind FROM edges WHERE (src=?1 OR dst=?1)
         AND kind IN ('calls','callback_calls') AND src<>dst GROUP BY src,dst,kind ORDER BY src<>?1,src,dst,kind LIMIT 101",
    )?;
    let mut links = BTreeSet::new();
    for i in 0..seeds {
        let mut rows = neighbors.query([&ids[i]])?;
        let mut count = 0;
        while let Some(row) = rows.next()? {
            count += 1;
            if count > 100 {
                more = true;
                break;
            }
            let a: String = row.get(0)?;
            let b: String = row.get(1)?;
            let next = if a == ids[i] { &b } else { &a };
            if !ids.contains(next) {
                if ids.len() >= limit {
                    more = true;
                    continue;
                }
                ids.push(next.clone());
            }
            links.insert((a, b, row.get::<_, usize>(2)?, row.get::<_, String>(3)?));
        }
    }
    let mut detail = db.prepare_cached(
        "SELECT s.kind,s.name,s.q,s.path,f.lang,s.start,s.end,s.col,s.end_col
         FROM symbols s JOIN files f ON f.path=s.path WHERE s.id=?",
    )?;
    let mut nodes = Vec::new();
    let mut blocks = Vec::new();
    let mut block_indices = Vec::new();
    for (index, id) in ids.into_iter().enumerate() {
        let mut rows = detail.query([&id])?;
        let r = rows.next()?.ok_or("missing context symbol")?;
        let kind: String = r.get(0)?;
        let name: String = r.get(1)?;
        let path: String = r.get(3)?;
        let lang: String = r.get(4)?;
        let start: usize = r.get(5)?;
        let end: usize = r.get(6)?;
        nodes.push(
            json!({"id":id,"kind":kind,"name":name,"qualifiedName":r.get::<_,String>(2)?,
            "filePath":path,"language":lang,"startLine":start,"endLine":end}),
        );
        if !code {
            continue;
        }
        if blocks.len() >= 5 {
            more = true;
            continue;
        }
        let text = verified.read(db, &path)?;
        let export = matches!(lang.as_str(), "typescript" | "javascript" | "tsx" | "jsx")
            && matches!(
                kind.as_str(),
                "function" | "class" | "interface" | "enum" | "type_alias"
            );
        let (body, _) = evidence::slice(
            &text,
            start,
            r.get(7)?,
            end,
            r.get(8)?,
            false,
            export.then_some(name.as_str()),
        )?;
        // Do not report a truncated declaration under its full range.
        if body.encode_utf16().take(1501).count() > 1500 {
            more = true;
            continue;
        }
        block_indices.push(index);
        blocks.push(
            json!({"filePath":path,"startLine":start,"endLine":end,"language":lang,
                           "content":body,"nodeName":name,"nodeKind":kind}),
        );
    }
    let edges: Vec<_> = links
        .into_iter()
        .map(|(a, b, line, kind)| json!({"source":a,"target":b,"kind":kind,"line":line}))
        .collect();
    Ok(
        json!({"nodes":nodes, "edges":edges, "blocks":blocks, "blockIndices":block_indices,"seeds":seeds,"more":more}),
    )
}
