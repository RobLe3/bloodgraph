// Language-specific bindings over the current manifest. No filesystem
// search, package loading or execution of the project being indexed.
use crate::*;

pub fn link(db: &Connection) -> Res<()> {
    // Limit a bare call to the declaring owner. Overloads require a
    // separate argument-type resolver: never choose by declaration order.
    db.execute_batch(
        "INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'calls',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src
         CROSS JOIN symbols t INDEXED BY sym_path ON t.path=r.path AND t.name=r.name
         WHERE f.lang IN ('java','csharp','scala','solidity','vbnet') AND r.kind='owner_call'
           AND a.kind='method' AND t.kind='method'
           AND substr(a.q,1,length(a.q)-length(a.name))=substr(t.q,1,length(t.q)-length(t.name))
           AND substr(a.q,-length(a.name)-2)='::'||a.name
           AND substr(t.q,-length(t.name)-2)='::'||t.name
           AND NOT EXISTS (SELECT 1 FROM symbols x WHERE x.path=r.path AND x.q=t.q AND x.kind!='method')
         GROUP BY r.rowid HAVING count(*)=1;

         INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'calls',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src
         CROSS JOIN symbols t INDEXED BY sym_q
            ON t.q=substr(a.q,1,instr(a.q,'::')+1)||r.name AND t.path=r.path
         WHERE f.lang='erlang' AND r.kind='calls' AND r.name GLOB '*/[0-9]*'
           AND instr(a.q,'::')>0 AND instr(r.name,':')=0
           AND a.kind='function' AND t.kind='function'
         GROUP BY r.rowid HAVING count(*)=1;

         INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'references',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         CROSS JOIN symbols t INDEXED BY sym_path ON t.path=r.name AND t.kind='file'
         WHERE f.lang='liquid' AND r.kind='references'
           AND (r.name GLOB 'snippets/*.liquid' OR r.name GLOB 'sections/*.liquid')
           AND (r.path NOT GLOB '*/*' OR substr(r.path,1,instr(r.path,'/')-1)
               IN ('sections','snippets','templates','layout','blocks'))
         GROUP BY r.rowid HAVING count(*)=1;",
    )?;
    // Terraform loads one directory as a module. Do not equate equal
    // names in adjacent modules or treat tfvars assignments as definitions.
    let mut refs = db.prepare(
        "SELECT r.path,r.src,r.name,r.line FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang='terraform' AND r.kind='references'
           AND (r.name GLOB 'var.*' OR r.name GLOB 'local.*')",
    )?;
    let mut targets = db.prepare_cached(
        "SELECT s.path,s.id FROM symbols s INDEXED BY sym_q JOIN files f ON f.path=s.path
         WHERE s.q=? AND f.lang='terraform' AND s.path NOT GLOB '*.tfvars' AND s.kind='variable'",
    )?;
    let mut add = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'references',?,1)")?;
    let mut rows = refs.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let mut hits = targets.query([row.get_ref(2)?.as_str()?])?;
        let mut target = None;
        while let Some(hit) = hits.next()? {
            if Path::new(hit.get_ref(0)?.as_str()?).parent() != Path::new(path).parent() {
                continue;
            }
            if target.is_some() {
                target = None;
                break;
            }
            target = Some(hit.get::<_, String>(1)?);
        }
        if let Some(id) = target {
            add.execute(params![
                path,
                row.get_ref(1)?.as_str()?,
                id,
                row.get::<_, i64>(3)?
            ])?;
        }
    }
    Ok(())
}

// Some upstream walkers collapse super.run(), factory().run() and
// run() to the same spelling. Check the original UTF-16 column before
// treating a bare name as a call on the declaring owner.
pub fn owner_site(line: &str, column: usize, name: &str, vb: bool) -> bool {
    if matches!(name, "this" | "super") || !resolve::identifier(name) {
        return false;
    }
    let mut units = 0;
    let Some((at, _)) = line.char_indices().find(|(_, c)| {
        let here = units == column;
        units += c.len_utf16();
        here
    }) else {
        return false;
    };
    let (before, after) = line.split_at(at);
    if vb && after.starts_with("()") {
        // The recovered array rank starts at the parentheses.
        return before
            .trim()
            .strip_suffix(name)
            .is_some_and(|p| p.trim().eq_ignore_ascii_case("return"));
    }
    let Some(rest) = after
        .strip_prefix("this.")
        .unwrap_or(after)
        .strip_prefix(name)
    else {
        return false;
    };
    !before.trim_end().ends_with('.') && rest.trim_start().starts_with('(')
}
