// A declaration-only edit can affect the lexical call graph without
// changing any receiver, namespace, ancestry or factory evidence.
// Prove that separation from extracted facts, never from a source diff.
use crate::*;

pub fn snapshot(db: &Connection, path: &str) -> Res<bool> {
    if db.query_row(
        "SELECT EXISTS(SELECT 1 FROM files WHERE lang NOT IN ('typescript','tsx') OR error<>'')",
        [],
        |r| r.get::<_, bool>(0),
    )? {
        return Ok(false);
    }
    for table in ["symbols", "refs", "edges", "static_members"] {
        db.execute(
            &format!("CREATE TEMP TABLE before_{table} AS SELECT * FROM main.{table} WHERE path=? ORDER BY rowid"),
            [path],
        )?;
    }
    Ok(true)
}

// Only ordinary, unaliased named imports may mention the changed name.
// Reject re-exports, default imports, namespace picks and type references.
// This is an exclusion test, not a second module resolver.
fn plain_import(sig: &str, name: &str) -> bool {
    let Some((head, tail)) = sig.split_once('{') else {
        return false;
    };
    let Some((member, rest)) = tail.split_once('}') else {
        return false;
    };
    head.trim() == "import"
        && member.trim() == name
        && !rest.contains(name)
        && rest.trim_start().starts_with("from ")
}

fn isolated(db: &Connection, path: &str, name: &str) -> Res<bool> {
    // Look in all modules, not just direct importers. A star barrel
    // can expose a newly added declaration or hide a prior one.
    let mut symbols = db.prepare(
        "SELECT path,kind,name,q,sig FROM symbols
         WHERE instr(q,?1) OR instr(name,?1) OR instr(sig,?1)",
    )?;
    let mut rows = symbols.query([name])?;
    while let Some(row) = rows.next()? {
        let kind = row.get_ref(1)?.as_str()?;
        if kind == "function"
            && row.get_ref(0)?.as_str()? == path
            && row.get_ref(2)?.as_str()? == name
            && row.get_ref(3)?.as_str()? == name
        {
            continue;
        }
        if kind != "import" || !plain_import(row.get_ref(4)?.as_str()?, name) {
            return Ok(false);
        }
    }
    // Even an unqualified call can change which initializer is unique
    // on a shared line. Exclude all such callers with factory evidence.
    Ok(!db.query_row(
        "WITH mentions AS MATERIALIZED (
           SELECT DISTINCT path,name,kind FROM refs WHERE instr(name,?1)
         )
         SELECT EXISTS(SELECT 1 FROM mentions
           WHERE name<>?1 OR kind NOT IN ('imports','calls','callback_calls'))
         OR EXISTS(SELECT 1 FROM mentions m CROSS JOIN refs f INDEXED BY refs_path
           ON f.path=m.path WHERE m.kind<>'imports' AND f.name GLOB '<factory *')",
        [name],
        |r| r.get::<_, bool>(0),
    )?)
}

pub fn eligible(db: &Connection, path: &str) -> Res<bool> {
    if db.query_row(
        "SELECT (SELECT error<>'' FROM files WHERE path=?1)
           OR EXISTS(SELECT 1 FROM temp.before_edges WHERE derived NOT IN (1,3,4) AND kind IN ('calls','callback_calls'))
           OR EXISTS(SELECT 1 FROM edges WHERE derived NOT IN (1,3,4) AND kind IN ('calls','callback_calls'))",
        [path], |r|r.get::<_,bool>(0))? {
        return Ok(false);
    }
    // File end coordinates can move. Only unqualified top-level free
    // functions can appear or disappear; no other symbol field may drift.
    let mut delta = db.prepare(
        "WITH old AS (SELECT * FROM temp.before_symbols),
              current AS (SELECT * FROM symbols WHERE path=?1),
              lost AS (SELECT * FROM old EXCEPT SELECT * FROM current),
              added AS (SELECT * FROM current EXCEPT SELECT * FROM old)
         SELECT id,kind,name,q FROM lost UNION ALL SELECT id,kind,name,q FROM added",
    )?;
    let mut rows = delta.query([path])?;
    let mut names = HashSet::new();
    let mut ids = HashSet::new();
    while let Some(row) = rows.next()? {
        let name = row.get_ref(2)?.as_str()?;
        match row.get_ref(1)?.as_str()? {
            "file" if row.get_ref(0)?.as_str()? == format!("file:{path}") => continue,
            "function"
                if name == row.get_ref(3)?.as_str()?
                    && resolve::identifier(name)
                    && name != "default" =>
            {
                names.insert(name.to_owned());
                ids.insert(row.get::<_, String>(0)?);
            }
            _ => return Ok(false),
        }
    }
    if names.is_empty() || names.len() > 2 {
        return Ok(false);
    }
    // Preserve all reference occurrences, including repeated calls.
    let mut old = db.prepare("SELECT * FROM temp.before_refs ORDER BY rowid")?;
    let mut current = db.prepare("SELECT * FROM refs WHERE path=? ORDER BY rowid")?;
    if !resolve::same_rows(old.query([])?, current.query([path])?)? {
        return Ok(false);
    }
    db.execute_batch("CREATE TEMP TABLE leaf_ids(id TEXT PRIMARY KEY) WITHOUT ROWID")?;
    let mut add = db.prepare("INSERT INTO temp.leaf_ids VALUES(?)")?;
    for id in ids {
        add.execute([id])?;
    }
    if db.query_row(
        "SELECT EXISTS(SELECT * FROM temp.before_static_members EXCEPT SELECT * FROM static_members WHERE path=?1)
          OR EXISTS(SELECT * FROM static_members WHERE path=?1 EXCEPT SELECT * FROM temp.before_static_members)
          OR EXISTS(SELECT 1 FROM temp.before_edges WHERE derived IN (1,3) AND
               (src IN temp.leaf_ids OR dst IN temp.leaf_ids))
          OR EXISTS(SELECT 1 FROM temp.leaf_ids i CROSS JOIN main.edges e INDEXED BY edge_dst
               ON e.dst=i.id WHERE e.derived IN (1,3))
          OR EXISTS(SELECT 1 FROM refs WHERE path=?1 AND src IN temp.leaf_ids)",
        [path], |r|r.get::<_,bool>(0))? { return Ok(false); }
    // Ancestry uses only containment. Compare both multisets after
    // excluding the file's direct ownership of the leaf declarations.
    let contains = "kind='contains' AND NOT (src='file:'||?1 AND dst IN temp.leaf_ids)";
    let mut old=db.prepare(&format!("SELECT src,dst,kind,line,derived FROM temp.before_edges WHERE {contains} ORDER BY 1,2,3,4,5"))?;
    let mut current=db.prepare(&format!("SELECT src,dst,kind,line,derived FROM edges WHERE path=?1 AND {contains} ORDER BY 1,2,3,4,5"))?;
    if !resolve::same_rows(old.query([path])?, current.query([path])?)? {
        return Ok(false);
    }
    for name in names {
        if !isolated(db, path, &name)? {
            return Ok(false);
        }
    }
    Ok(true)
}
