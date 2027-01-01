use crate::*;

// Resolve each imported call against declarations in this file and
// explicitly required files. Prefixes encode byte offsets; refs.line
// remains the source line for navigation. Repeated requires do not
// multiply calls, and equal spellings in unrelated files do not compete.
pub fn link(db: &Connection) -> Res<()> {
    db.execute_batch(
        "WITH sites AS MATERIALIZED (
           SELECT r.path,r.src,r.line,cast(r.name AS INTEGER) pos,
                  substr(r.name,instr(r.name,' ')+1) name
           FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
           WHERE f.lang='php' AND f.error='' AND r.kind='php_call'
         ), callers AS (SELECT DISTINCT path FROM sites),
         loads AS (
           SELECT c.path,substr(r.name,instr(r.name,' ')+1) target,
                  min(cast(r.name AS INTEGER)) pos
           FROM callers c CROSS JOIN refs r INDEXED BY refs_path ON r.path=c.path
           WHERE r.kind='php_require' GROUP BY c.path,target
           UNION ALL SELECT path,path,0 FROM callers
         ), visible AS (
           SELECT l.path,d.name,min(d.src) dst,min(l.pos) pos FROM loads l
           JOIN files p ON p.path=l.target AND p.lang='php' AND p.error=''
           CROSS JOIN refs d INDEXED BY refs_path ON d.path=l.target
           WHERE d.kind IN ('php_declaration','php_conditional')
           GROUP BY l.path,d.name
           HAVING count(*)=1 AND min(d.kind)='php_declaration'
         )
         INSERT INTO edges
         SELECT r.path,r.src,v.dst,'calls',r.line,1 FROM sites r
         JOIN visible v ON v.path=r.path AND v.name=r.name AND v.pos<=r.pos;",
    )?;
    Ok(())
}
