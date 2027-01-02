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
             AND r.kind IN ('jvm_owner','jvm_member','jvm_call')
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
         )
         INSERT INTO edges
         SELECT r.path,r.src,t.dst,'calls',r.line,1 FROM facts r
         JOIN targets t ON r.lang=t.lang AND r.name=t.signature
         JOIN symbols caller ON caller.id=r.src AND caller.kind IN ('function','method')
         WHERE r.kind='jvm_call';",
    )?;
    Ok(())
}
