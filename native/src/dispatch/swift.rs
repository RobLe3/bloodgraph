//! Bind visible parameter calls only inside a proven SwiftPM target.
use super::{params, Connection, HashMap, Res};
use std::collections::{BTreeSet, HashSet};

pub(crate) fn link(db: &Connection) -> Res<()> {
    let mut targets = BTreeSet::new();
    let mut manifests = db.prepare(
        "SELECT r.path,r.name FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang='swift' AND f.error='' AND r.kind='swift_target'",
    )?;
    let mut rows = manifests.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let root = path
            .strip_suffix("Package.swift")
            .ok_or("invalid Swift manifest")?;
        targets.insert(format!("{root}Sources/{}/", row.get_ref(1)?.as_str()?));
    }
    if targets.is_empty() {
        return Ok(());
    }

    // Resolve each file to exactly one default target, excluding nested
    // packages and alternate manifests. Use only this index's file set.
    let mut files = db.prepare("SELECT path FROM files WHERE lang='swift' ORDER BY path")?;
    let paths = files
        .query_map([], |r| r.get::<_, String>(0))?
        .collect::<Result<Vec<_>, _>>()?;
    let mut excluded = HashSet::new();
    for path in &paths {
        let base = path.rsplit('/').next().unwrap();
        let dir = &path[..path.len() - base.len()];
        if base.starts_with("Package@swift-") || base == "Package.swift" && dir.contains("Sources/")
        {
            for target in &targets {
                if dir.starts_with(target)
                    || base.starts_with("Package@swift-")
                        && target
                            .strip_prefix(dir)
                            .is_some_and(|s| s.starts_with("Sources/"))
                {
                    excluded.insert(target.as_str());
                }
            }
        }
    }

    // Keep only requested keys. Read the sparse method proofs once per file,
    // not once per declaration. Duplicate or incompatible declarations veto
    // a key even if just one method has a supported signature.
    let mut definitions = db.prepare(
        "SELECT q,kind,id FROM symbols INDEXED BY sym_path WHERE path=? AND kind!='file'",
    )?;
    let mut sites = db.prepare(
        "SELECT src,name,line FROM refs INDEXED BY refs_path WHERE path=? AND kind='swift_param'",
    )?;
    let mut members = db.prepare(
        "SELECT src FROM refs INDEXED BY refs_path WHERE path=? AND kind='swift_member'",
    )?;
    let mut add = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    for target in &targets {
        if excluded.contains(target.as_str()) {
            continue;
        }
        let start = paths.partition_point(|p| p < target);
        let files = paths[start..].iter().take_while(|p| p.starts_with(target));
        let mut calls = Vec::new();
        for file in files.clone() {
            let mut rows = sites.query([file])?;
            while let Some(row) = rows.next()? {
                calls.push((
                    file,
                    row.get::<_, String>(0)?,
                    row.get::<_, String>(1)?,
                    row.get::<_, i64>(2)?,
                ));
            }
        }
        if calls.is_empty() {
            continue;
        }
        let mut wanted = HashSet::new();
        for (_, _, key, _) in &calls {
            if let Some((ty, _)) = key.split_once("::") {
                wanted.insert(ty);
                wanted.insert(key.as_str());
            }
        }
        let mut unique = HashMap::new();
        for file in files {
            let methods = members
                .query_map([file], |r| r.get::<_, String>(0))?
                .collect::<Result<HashSet<_>, _>>()?;
            let mut rows = definitions.query([file])?;
            while let Some(row) = rows.next()? {
                let key = row.get_ref(0)?.as_str()?;
                if !wanted.contains(key) {
                    continue;
                }
                let kind = row.get_ref(1)?.as_str()?;
                let id = row.get_ref(2)?.as_str()?;
                let eligible =
                    kind == "struct" || kind == "class" || kind == "method" && methods.contains(id);
                let proof = eligible.then(|| (file, id.to_owned()));
                unique
                    .entry(key.to_owned())
                    .and_modify(|v| *v = None)
                    .or_insert(proof);
            }
        }
        for (file, src, key, line) in &calls {
            let Some((ty, _)) = key.split_once("::") else {
                continue;
            };
            let (Some(Some((owner, _))), Some(Some((provider, id)))) =
                (unique.get(ty), unique.get(key))
            else {
                continue;
            };
            if owner == provider && file != provider {
                add.execute(params![file, src, id, line])?;
            }
        }
    }
    Ok(())
}
