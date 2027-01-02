//! Resolve command sites against statically loaded scripts in one language.
//! File visibility is shared. Only Tcl performs namespace lookup.
use super::*;
use std::collections::{BTreeMap, BTreeSet};

pub(crate) enum Dialect {
    Bash,
    Tcl,
    Perl,
}

#[derive(Default)]
struct Script {
    sources: Vec<String>,
    masked: Vec<String>,
    definitions: Vec<(String, String)>,
    sites: Vec<(String, String, String, usize)>,
}

// The same source can occur in unrelated workspaces inside a monorepo.
// Build a namespace table per caller script, not a project-wide name index.
pub(crate) fn link(db: &Connection, dialect: Dialect) -> Res<()> {
    let (language, call, source, mask) = match dialect {
        Dialect::Perl => ("perl", "perl_apply", "perl_use", None),
        Dialect::Tcl => ("tcl", "tcl_apply", "tcl_source", None),
        Dialect::Bash => ("bash", "bash_apply", "bash_source", Some("bash_mask")),
    };
    let mut scripts = BTreeMap::<String, Script>::new();
    let mut defs = db.prepare(
        "SELECT s.path,s.q,s.id FROM files f JOIN symbols s ON s.path=f.path
        WHERE f.lang=? AND f.error='' AND s.kind='function'",
    )?;
    let mut rows = defs.query([language])?;
    while let Some(r) = rows.next()? {
        scripts
            .entry(r.get(0)?)
            .or_default()
            .definitions
            .push((r.get(1)?, r.get(2)?));
    }
    let mut refs = db.prepare(
        "SELECT r.path,r.src,s.q,r.name,r.line,r.kind FROM refs r
        JOIN symbols s ON s.id=r.src WHERE r.kind IN (?,?,?)",
    )?;
    let mut rows = refs.query(params![call, source, mask])?;
    while let Some(r) = rows.next()? {
        let script = scripts.entry(r.get(0)?).or_default();
        let kind = r.get_ref(5)?.as_str()?;
        if Some(kind) == mask {
            script.masked.push(r.get(3)?);
        } else if kind == source {
            script.sources.push(r.get(3)?);
        } else {
            script
                .sites
                .push((r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?));
        }
    }
    if matches!(dialect, Dialect::Perl) {
        // Resolve paths against *all* indexed Perl files, even broken or
        // empty ones. Never guess @INC ordering or fall through a bad file.
        let mut files = db.prepare("SELECT path FROM files WHERE lang='perl'")?;
        let paths = files
            .query_map([], |r| r.get::<_, String>(0))?
            .collect::<Result<BTreeSet<_>, _>>()?;
        for script in scripts.values_mut() {
            script.sources.retain_mut(|source| {
                if let Some(literal) = source.strip_prefix("./") {
                    if !paths.contains(literal) {
                        return false;
                    }
                    source.drain(..2);
                    return true;
                }
                let lib = format!("lib/{source}");
                match (paths.contains(source), paths.contains(&lib)) {
                    (true, false) => true,
                    (false, true) => {
                        *source = lib;
                        true
                    }
                    _ => false,
                }
            });
        }
    }
    let mut insert = db.prepare("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    for (path, caller) in &scripts {
        if caller.sites.is_empty() {
            continue;
        }
        let mut visible = BTreeMap::new();
        let mut seen = BTreeSet::new();
        let mut stack = vec![path];
        while let Some(script) = stack.pop() {
            if !seen.insert(script) {
                continue;
            }
            if let Some(unit) = scripts.get(script) {
                stack.extend(&unit.sources);
                for name in &unit.masked {
                    visible.insert(name.as_str(), None);
                }
                for (q, id) in &unit.definitions {
                    visible
                        .entry(q.as_str())
                        .and_modify(|slot| *slot = None)
                        .or_insert(Some(id));
                }
            }
        }
        for (id, q, word, line) in &caller.sites {
            if visible.get(q.as_str()) != Some(&Some(id)) {
                continue;
            }
            let target = match dialect {
                Dialect::Bash | Dialect::Perl => visible.get(word.as_str()),
                Dialect::Tcl => {
                    let Some((ns, _)) = q.rsplit_once("::") else {
                        continue;
                    };
                    let primary = tcl::qualify(ns, word);
                    // An ambiguous local command is not permission to fall back.
                    visible.get(primary.as_str()).or_else(|| {
                        if ns.is_empty() || word.starts_with("::") {
                            None
                        } else {
                            visible.get(tcl::qualify("", word).as_str())
                        }
                    })
                }
            };
            if let Some(Some(dst)) = target {
                insert.execute(params![path, id, dst, line])?;
            }
        }
    }
    Ok(())
}
