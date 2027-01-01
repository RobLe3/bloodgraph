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
    Ok(())
}
