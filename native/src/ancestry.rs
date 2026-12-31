// Build class ancestry once per resolution transaction. The original
// declaration owns each method; never copy it into a subclass's symbols.
use crate::*;
use std::collections::HashMap;

type Class = (String, String);

pub fn prepare(db: &Connection) -> Res<()> {
    db.execute_batch(
        "CREATE TEMP TABLE IF NOT EXISTS ancestry(
           path TEXT, owner TEXT, base_path TEXT, base TEXT, depth INTEGER,
           PRIMARY KEY(path,owner,depth)) WITHOUT ROWID;
         DELETE FROM temp.ancestry;
         CREATE TEMP TABLE IF NOT EXISTS arrow_owner(src TEXT PRIMARY KEY, method TEXT);
         DELETE FROM temp.arrow_owner;
         WITH RECURSIVE lexical(src,owner,depth) AS (
           SELECT src,src,0 FROM refs WHERE kind='lexical_arrow'
           UNION ALL
           SELECT a.src,e.src,a.depth+1 FROM lexical a JOIN main.edges e ON e.dst=a.owner AND e.kind='contains'
           JOIN symbols p ON p.id=e.src
           WHERE a.depth<32 AND (p.kind='method' OR e.src IN
             (SELECT src FROM refs WHERE kind='lexical_arrow'))
         ) INSERT INTO temp.arrow_owner
           SELECT l.src,min(l.owner) FROM lexical l JOIN symbols s ON s.id=l.owner
           WHERE s.kind='method' GROUP BY l.src HAVING count(*)=1;",
    )?;
    // Class heritage is a value binding. A type-only import, conflicting
    // declaration or competing star exports do not identify a parent.
    let mut stmt = db.prepare_cached(
        "WITH heritage AS MATERIALIZED (
           SELECT s.path,s.q,r.name FROM refs r JOIN symbols s ON s.id=r.src
           JOIN files f ON f.path=s.path WHERE r.kind='extends' AND s.kind='class'
           AND s.q=s.name AND f.lang IN ('typescript','tsx','javascript','jsx')
         ), candidates AS (
           SELECT path,q,path AS dest,name FROM heritage
           UNION ALL SELECT h.path,h.q,b.target,b.name FROM heritage h
           JOIN bindings b ON b.path=h.path AND b.alias=h.name
         ) SELECT c.path,c.q,min(p.path),min(p.q)
           FROM candidates c CROSS JOIN symbols p INDEXED BY sym_q
           ON p.path=c.dest AND p.q=c.name AND p.kind='class' AND p.q=p.name
           GROUP BY c.path,c.q HAVING count(*)=1",
    )?;
    let parents = stmt
        .query_map([], |r| Ok(((r.get(0)?, r.get(1)?), (r.get(2)?, r.get(3)?))))?
        .collect::<Result<HashMap<Class, Class>, _>>()?;
    let mut insert = db.prepare_cached("INSERT INTO temp.ancestry VALUES(?,?,?,?,?)")?;
    'chain: for child in parents.keys() {
        let mut current = child;
        let mut lineage = Vec::new();
        while let Some(parent) = parents.get(current) {
            if parent == child || lineage.contains(&parent) || lineage.len() >= 32 {
                continue 'chain;
            }
            lineage.push(parent);
            current = parent;
        }
        for (i, parent) in lineage.iter().enumerate() {
            insert.execute(params![child.0, child.1, parent.0, parent.1, i + 1])?;
        }
    }
    // A non-method field also shadows the inherited method. Static and
    // instance namespaces are separate. Reject ties at the nearest level.
    db.execute_batch(
        "CREATE TEMP TABLE IF NOT EXISTS inherited(
           path TEXT,owner TEXT,name TEXT,is_static INTEGER,target TEXT,
           PRIMARY KEY(path,owner,name,is_static)) WITHOUT ROWID;
         DELETE FROM temp.inherited;
         WITH members AS (
           SELECT a.path,a.owner,s.name,s.kind,s.id,st.id IS NOT NULL AS is_static,
            rank() OVER(PARTITION BY a.path,a.owner,s.name,st.id IS NOT NULL ORDER BY a.depth) AS priority
           FROM temp.ancestry a CROSS JOIN symbols base INDEXED BY sym_q
             ON base.path=a.base_path AND base.q=a.base AND base.kind='class'
           CROSS JOIN main.edges e INDEXED BY edge_src ON e.src=base.id AND e.kind='contains'
           JOIN symbols s ON s.id=e.dst LEFT JOIN static_members st ON st.id=s.id
           WHERE s.kind IN ('method','property') AND s.name!='constructor'
         ) INSERT INTO temp.inherited
           SELECT path,owner,name,is_static,min(id) FROM members WHERE priority=1
           GROUP BY path,owner,name,is_static HAVING count(*)=1 AND min(kind)='method';",
    )?;
    Ok(())
}
