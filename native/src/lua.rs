use crate::*;

// Resolve only the conventional single-file module in this workspace.
// A Lua name is relative to the project root; Luau ./ is relative to
// the importing file. No evaluation, package search or global fallback.
pub fn link(db: &Connection) -> Res<()> {
    let mut loaders = db.prepare(
        "SELECT f.path,f.lang,r.name FROM files f CROSS JOIN refs r INDEXED BY refs_path
         ON r.path=f.path WHERE f.lang IN ('lua','luau') AND f.error='' AND r.kind='lua_loader'",
    )?;
    // In Luau even a directory without an init module conflicts with
    // the file. The binary range [stem/,stem0) covers every indexed
    // descendant, including paths that contain SQL wildcard characters.
    let mut publish = db.prepare(
        "INSERT INTO edges
         SELECT c.path,c.src,s.id,'calls',c.line,1
         FROM files f
         JOIN refs t ON t.path=f.path AND t.kind='lua_table'
         JOIN symbols s ON s.path=t.path AND s.kind='function' AND s.start=t.line
               AND s.name=substr(t.name,instr(t.name,' ')+1)
         JOIN refs c ON c.path=?1 AND c.kind='calls' AND c.src IS NOT NULL
               AND c.name=?2||'.'||substr(t.name,1,instr(t.name,' ')-1)
         WHERE f.path=?3||'.'||?4 AND f.error='' AND f.lang=?4 AND f.path!=c.path
           AND NOT EXISTS (SELECT 1 FROM files WHERE path=?3||'/init.'||?4)
           AND (?4='lua' OR (
               NOT EXISTS (SELECT 1 FROM files WHERE path=?3||'.lua')
               AND NOT EXISTS (SELECT 1 FROM files
                               WHERE path>=?3||'/' AND path<?3||'0')))",
    )?;
    let mut rows = loaders.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let lang = row.get_ref(1)?.as_str()?;
        let (alias, name) = row
            .get_ref(2)?
            .as_str()?
            .split_once(' ')
            .ok_or("invalid Lua loader")?;
        let base = if lang == "luau" {
            // init represents its directory, not an ordinary sibling.
            if name == "init" || path.rsplit('/').next() == Some("init.luau") {
                continue;
            }
            &path[..path.rfind('/').map_or(0, |i| i + 1)]
        } else {
            ""
        };
        publish.execute(params![path, alias, format!("{base}{name}"), lang])?;
    }
    Ok(())
}
