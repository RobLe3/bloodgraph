// Lookup is case-insensitive, but identities, paths and source sites are not.
// Build the dependency view inside the writer transaction. Never consult a
// compiler search path, installed units or a neighboring project's files.
use crate::*;
use std::collections::{BTreeMap, HashMap};

#[derive(Default)]
struct Unit {
    declared: Option<String>,
    ready: bool,
    module: Option<String>,
    uses: Vec<(String, String, u32)>,
    public: HashSet<String>,
    names: HashMap<String, usize>,
    routines: HashMap<String, Routine>,
}

struct Routine {
    id: String,
    public: bool,
    arity: usize,
    line: u32,
}

struct Site {
    path: String,
    owner: String,
    name: String,
    bare: bool,
    arity: usize,
    line: u32,
}

impl Unit {
    fn target(&self, name: &str, arity: usize) -> Option<&Routine> {
        let target = self.routines.get(name)?;
        (self.names.get(name) == Some(&1) && target.arity == arity).then_some(target)
    }
}

type Files = BTreeMap<String, Unit>;

fn dependency<'a>(
    files: &'a Files,
    index: &HashMap<String, Option<String>>,
    path: &str,
    name: &str,
) -> Option<&'a Unit> {
    let dir = path.rsplit_once('/').map_or("", |(dir, _)| dir);
    let key = format!("{dir}/{name}.pas");
    let unit = files.get(index.get(&key)?.as_ref()?)?;
    (unit.declared.as_deref() == Some(name) && unit.module.is_some()).then_some(unit)
}

fn resolve<'a>(
    files: &'a Files,
    index: &HashMap<String, Option<String>>,
    site: &Site,
) -> Option<&'a str> {
    let caller = files.get(&site.path)?;
    if !caller.ready {
        return None;
    }
    let (prefix, name) = match site.name.split_once('.') {
        Some((prefix, name)) => {
            if caller.names.contains_key(prefix) {
                return None;
            }
            (Some(prefix), name)
        }
        None => {
            if caller.names.contains_key(&site.name) {
                // Parenthesized local calls already belong to lexical_sql.
                let local = caller.target(&site.name, site.arity)?;
                return (site.bare && local.line <= site.line).then_some(local.id.as_str());
            }
            (None, site.name.as_str())
        }
    };
    // Later units take precedence, including implementation uses after
    // interface uses. Do not select an earlier match through an unknown
    // unit, a conflicting declaration or a wrong-arity public routine.
    for (unit, _, _) in caller.uses.iter().rev() {
        if prefix.is_some_and(|p| p != unit) {
            continue;
        }
        let dest = dependency(files, index, &site.path, unit)?;
        if !dest.ready {
            return None;
        }
        if dest.public.contains(name) {
            let target = dest.target(name, site.arity)?;
            return target.public.then_some(target.id.as_str());
        }
        // An implementation-only routine is invisible to importers.
        // For a qualified call we may never fall back to another unit.
        // Other same-name declarations could be public non-routines.
        if prefix.is_some() || (dest.names.contains_key(name) && !dest.routines.contains_key(name))
        {
            return None;
        }
    }
    None
}

pub(super) fn link(db: &Connection) -> Res<()> {
    let mut files = Files::new();
    let mut index = HashMap::new();
    let mut stmt = db.prepare("SELECT path FROM files WHERE lang='pascal' ORDER BY path")?;
    for path in stmt.query_map([], |r| r.get::<_, String>(0))? {
        let path = path?;
        let (dir, base) = path.rsplit_once('/').unwrap_or(("", &path));
        index
            .entry(format!("{dir}/{}", base.to_ascii_lowercase()))
            .and_modify(|p| *p = None)
            .or_insert(Some(path.clone()));
    }
    let mut sites = Vec::new();
    let mut inherited = false;
    let mut stmt = db.prepare(
        "SELECT r.path,r.src,r.name,r.line,r.kind FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang='pascal' AND r.kind IN ('imports','pascal_unit') AND (coalesce(f.error,'')='' OR r.name GLOB 'header *')
         ORDER BY r.path,r.rowid"
    )?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let owner = row.get_ref(1)?.as_str()?;
        let text = row.get_ref(2)?.as_str()?;
        let line = row.get(3)?;
        let file = files.entry(path.to_owned()).or_default();
        if row.get_ref(4)?.as_str()? == "imports" {
            file.uses
                .push((text.to_ascii_lowercase(), owner.to_owned(), line));
            continue;
        }
        let mut parts = text.split(' ');
        let kind = parts.next().ok_or("missing Pascal tag")?;
        let name = parts.next().ok_or("missing Pascal name")?.to_owned();
        match kind {
            "method" => {} // Signatures are joined after inheritance.
            "ancestor" => inherited = true,
            "header" => file.declared = Some(name),
            "unit" => {
                file.declared = Some(name);
                file.ready = true;
            }
            "program" => file.ready = true,
            "public" => {
                file.public.insert(name);
            }
            "local" | "export" => {
                let arity = parts
                    .next()
                    .ok_or("missing Pascal parameter count")?
                    .parse()?;
                file.routines.insert(
                    name,
                    Routine {
                        id: owner.to_owned(),
                        public: kind == "export",
                        arity,
                        line,
                    },
                );
            }
            "call" | "bare" => {
                let arity = parts
                    .next()
                    .ok_or("missing Pascal argument count")?
                    .parse()?;
                sites.push(Site {
                    path: path.to_owned(),
                    owner: owner.to_owned(),
                    name,
                    bare: kind == "bare",
                    arity,
                    line,
                });
            }
            _ => return Err("unknown Pascal fact".into()),
        }
    }
    let mut stmt = db.prepare(
        "SELECT s.path,s.id,s.kind,s.name FROM files f CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
         WHERE f.lang='pascal' AND s.kind NOT IN ('file','import') AND s.q=s.name"
    )?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        if let Some(file) = files.get_mut(row.get_ref(0)?.as_str()?) {
            let name = row.get_ref(3)?.as_str()?.to_ascii_lowercase();
            if row.get_ref(2)?.as_str()? == "module" && file.declared.as_ref() == Some(&name) {
                file.module = Some(row.get(1)?);
            }
            *file.names.entry(name).or_default() += 1;
        }
    }
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,1)")?;
    for (path, file) in &files {
        if !file.ready {
            continue;
        }
        for (name, owner, line) in &file.uses {
            if let Some(unit) = dependency(&files, &index, path, name) {
                insert.execute(params![path, owner, unit.module, "imports", line])?;
            }
        }
    }
    for site in sites {
        if let Some(target) = resolve(&files, &index, &site) {
            insert.execute(params![site.path, site.owner, target, "calls", site.line])?;
        }
    }
    type_links(db)?;
    if inherited {
        ancestor_links(db)?;
    }
    Ok(())
}

// Keep the forward symbol for navigation, never as the implementation.
// A single earlier forward can accompany one complete class in the same
// type section. Additional declarations or different sections are ambiguous.
const TYPE_BODIES: &str = "WITH shapes AS MATERIALIZED (
           SELECT s.path,s.id,s.name,s.start,s.col,
                  substr(r.name,1,instr(r.name,' ')-1) role,
                  substr(r.name,instr(r.name,' ')+1) section
           FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
           JOIN symbols s ON s.id=r.src AND s.path=r.path
           WHERE f.lang='pascal' AND r.kind='pascal_type' AND s.kind='class' AND s.q=s.name
         ), bodies AS (
           SELECT b.*,count(*) AS declarations,
                  sum(CASE WHEN t.role='forward' AND t.section=b.section
                      AND (t.start,t.col)<(b.start,b.col) THEN 1 ELSE 0 END) AS forwards
           FROM shapes b
           JOIN symbols s INDEXED BY sym_path ON s.path=b.path AND s.name=b.name COLLATE NOCASE
           LEFT JOIN shapes t ON t.id=s.id
           WHERE b.role IN ('class','record')
           GROUP BY b.id
         ), complete AS (
           SELECT * FROM bodies WHERE declarations=1
             OR (role='class' AND declarations=2 AND forwards=1)
         )";

fn type_links(db: &Connection) -> Res<()> {
    db.execute_batch(&format!(
        "{TYPE_BODIES}
         INSERT INTO edges
         SELECT r.path,r.src,min(b.id),r.kind,r.line,1
         FROM shapes a JOIN refs r INDEXED BY refs_path ON r.path=a.path AND r.src=a.id
         JOIN complete b ON b.path=r.path AND b.name=r.name COLLATE NOCASE
         WHERE (b.start,b.col)<(a.start,a.col)
           AND ((r.kind='references' AND a.role=b.role||'_helper')
                OR (r.kind='extends' AND a.role='class' AND b.role='class'
                    AND (b.declarations=2 OR b.name!=r.name)))
         GROUP BY r.rowid HAVING count(*)=1;"
    ))?;
    // A bare statement in a simple class helper may target a method on
    // the extended class. The walker excludes locals and with scopes.
    // Require one body, not a match against every method in the project.
    db.execute_batch(
        "INSERT INTO edges
         SELECT r.path,r.src,min(m.id),'calls',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src AND a.path=r.path AND a.kind='method' AND a.sig=''
         JOIN symbols h ON h.path=r.path AND h.q=substr(a.q,1,length(a.q)-length(a.name)-2)
           AND h.kind='class' AND lower(h.sig) LIKE 'class helper for %'
         JOIN edges e ON e.src=h.id AND e.kind='references' AND e.path=h.path
         JOIN symbols b ON b.id=e.dst AND b.path=r.path AND b.kind='class'
         JOIN symbols m ON m.path=r.path AND m.kind='method'
           AND m.q=b.q||'::'||m.name AND m.sig=''
         WHERE f.lang='pascal' AND coalesce(f.error,'')='' AND r.kind='references'
           AND r.name GLOB '{call@*}.*'
           AND r.name=('{call@'||h.q||'}.'||m.name) COLLATE NOCASE
           AND NOT EXISTS (SELECT 1 FROM symbols x INDEXED BY sym_path
               WHERE x.path=r.path AND x.name=m.name COLLATE NOCASE AND x.id!=m.id)
         GROUP BY r.rowid HAVING count(*)=1;",
    )?;
    Ok(())
}

fn ancestor_links(db: &Connection) -> Res<()> {
    // Explicit inherited calls bypass virtual dispatch. Follow only the
    // resolved class edge. An unsupported overload (including defaults)
    // can change the choice: require the entire parent family to be known.
    db.execute_batch(&format!(
        "{TYPE_BODIES}, signatures AS MATERIALIZED (
           SELECT r.path,r.src,r.name
           FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
           WHERE f.lang='pascal' AND r.kind='pascal_unit' AND r.name GLOB 'method *'
         ), methods AS MATERIALIZED (
           SELECT s.path,s.id,s.q,
                  CASE WHEN instr(s.sig,'=')=0 THEN substr(r.name,8) END shape
           FROM files f CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
           LEFT JOIN signatures r ON r.src=s.id AND r.path=s.path
           WHERE f.lang='pascal' AND coalesce(f.error,'')='' AND s.kind='method'
         ), matches AS (
           SELECT r.rowid site,r.path,r.src,r.line,m.id,m.shape,substr(r.name,10) wanted
           FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
           JOIN symbols a ON a.id=r.src AND a.path=r.path AND a.kind='method'
           JOIN complete c ON c.path=a.path AND c.role='class'
             AND a.q=(c.name||'::'||a.name) COLLATE NOCASE
           JOIN edges e ON e.path=c.path AND e.src=c.id AND e.kind='extends'
           JOIN complete b ON b.id=e.dst AND b.path=c.path AND b.role='class'
           JOIN methods m ON m.path=b.path AND m.q=(b.name||'::'||a.name) COLLATE NOCASE
           WHERE f.lang='pascal' AND r.kind='pascal_unit' AND r.name GLOB 'ancestor *'
             AND (b.start,b.col)<(c.start,c.col)
         )
         INSERT INTO edges
         SELECT path,src,min(CASE WHEN shape=wanted THEN id END),'calls',line,1
         FROM matches GROUP BY site HAVING count(shape)=count(*) AND sum(shape=wanted)=1;"
    ))?;
    Ok(())
}
