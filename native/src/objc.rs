use crate::*;
use std::collections::HashMap;

// A directory is an upper bound on this join, not evidence that two
// files are built together. Both sites must import the declaring header.
#[derive(Default)]
struct Scope {
    owners: HashMap<String, Option<String>>,
    imports: HashMap<String, HashMap<String, i64>>,
    declarations: HashMap<String, Option<(String, String)>>,
    definitions: HashMap<String, Option<(String, String, String, i64)>>,
    sites: Vec<(String, String, String, i64)>,
}

fn unique<T>(table: &mut HashMap<String, Option<T>>, key: String, value: Option<T>) {
    table.entry(key).and_modify(|v| *v = None).or_insert(value);
}

pub fn link(db: &Connection) -> Res<()> {
    let mut query = db.prepare(
        "SELECT r.path,r.kind,r.src,r.name,r.line FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang='objc' AND r.kind IN ('objc_owner','objc_blocked','objc_import',
               'objc_declaration','objc_definition','objc_site')
         AND (r.kind!='objc_definition' OR r.src IN (SELECT id FROM static_members))",
    )?;
    let mut scopes = HashMap::<String, Scope>::new();
    let mut rows = query.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let (dir, file) = path.rsplit_once('/').unwrap_or(("", &path));
        let scope = scopes.entry(dir.to_owned()).or_default();
        let name: String = row.get(3)?;
        let line: i64 = row.get(4)?;
        match row.get_ref(1)?.as_str()? {
            "objc_owner" => unique(&mut scope.owners, name, Some(path)),
            "objc_blocked" => unique(&mut scope.owners, name, None),
            "objc_import" => {
                let first = scope
                    .imports
                    .entry(path)
                    .or_default()
                    .entry(name)
                    .or_insert(line);
                *first = (*first).min(line);
            }
            "objc_site" => scope.sites.push((path, row.get(2)?, name, line)),
            kind => {
                let (key, sig) = name.split_once(' ').ok_or("bad Objective-C signature")?;
                if kind == "objc_declaration" {
                    unique(
                        &mut scope.declarations,
                        key.into(),
                        Some((file.into(), sig.into())),
                    );
                } else {
                    unique(
                        &mut scope.definitions,
                        key.into(),
                        Some((path, row.get(2)?, sig.into(), line)),
                    );
                }
            }
        }
    }
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?1,?2,?3,'calls',?4,1)")?;
    for scope in scopes.into_values() {
        for (path, src, key, line) in scope.sites {
            let Some((owner, _)) = key.split_once('.') else {
                continue;
            };
            let (
                Some(Some(provider)),
                Some(Some((header, signature))),
                Some(Some((file, dst, sig, decl))),
            ) = (
                scope.owners.get(owner),
                scope.declarations.get(&key),
                scope.definitions.get(&key),
            )
            else {
                continue;
            };
            let visible = |p: &str, at: i64| {
                scope
                    .imports
                    .get(p)
                    .and_then(|imports| imports.get(header))
                    .is_some_and(|n| *n < at)
            };
            if path != *provider
                && provider == file
                && sig == signature
                && visible(&path, line)
                && visible(file, *decl)
            {
                insert.execute(params![path, src, dst, line])?;
            }
        }
    }
    Ok(())
}
