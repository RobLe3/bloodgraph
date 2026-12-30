// Named imports and re-exports. No filesystem probing outside the indexed manifest.
use crate::*;
use std::collections::HashMap;

fn target<'a>(files: &HashSet<&'a str>, parent: &str, module: &str) -> Option<&'a str> {
    let mut path = Path::new(parent).parent()?.to_path_buf();
    for part in Path::new(module).components() {
        match part {
            Component::Normal(n) => path.push(n),
            Component::ParentDir => {
                if !path.pop() {
                    return None;
                }
            }
            Component::CurDir => (),
            _ => return None,
        }
    }
    let base = path.to_str()?;
    // An emitted JS specifier may refer to a TS input.
    for (ending, source) in [
        (".js", ".ts"),
        (".js", ".tsx"),
        (".jsx", ".tsx"),
        (".mjs", ".mts"),
        (".cjs", ".cts"),
    ] {
        if let Some(stem) = base.strip_suffix(ending) {
            if let Some(p) = files.get(format!("{stem}{source}").as_str()) {
                return Some(p);
            }
        }
    }
    for suffix in [
        "", ".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs",
    ] {
        if let Some(p) = files.get(format!("{base}{suffix}").as_str()) {
            return Some(p);
        }
    }
    let sep = if base.is_empty() { "" } else { "/" };
    ["ts", "tsx", "js", "jsx"].into_iter().find_map(|ext| {
        files
            .get(format!("{base}{sep}index.{ext}").as_str())
            .copied()
    })
}

type Symbol = (String, String);

#[derive(Default)]
struct Exports {
    direct: HashSet<Symbol>,
    named: HashMap<Symbol, Vec<Symbol>>,
    stars: HashMap<String, Vec<String>>,
}

impl Exports {
    // Follow only names actually requested, with explicit exports shadowing stars.
    fn destinations(&self, first: Symbol) -> HashSet<Symbol> {
        let mut found = HashSet::new();
        let mut seen = HashSet::new();
        let mut todo = vec![first];
        while let Some(key) = todo.pop() {
            if !seen.insert(key.clone()) {
                continue;
            }
            if self.direct.contains(&key) {
                found.insert(key);
                continue;
            }
            if let Some(next) = self.named.get(&key) {
                todo.extend(next.iter().cloned());
            } else if key.1 != "default" {
                if let Some(stars) = self.stars.get(&key.0) {
                    todo.extend(stars.iter().map(|p| (p.clone(), key.1.clone())));
                }
            }
        }
        found
    }
}

pub fn bind(db: &Connection, files: &HashSet<&str>) -> Res<()> {
    let mut exports = Exports::default();
    let mut declarations = db.prepare("SELECT path,name FROM symbols WHERE exported=1")?;
    for item in declarations.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))? {
        exports.direct.insert(item?);
    }
    let mut imports = Vec::new();
    let mut stmt=db.prepare("SELECT path,name,sig FROM symbols WHERE kind='import' AND name LIKE '.%' ORDER BY path,start,col")?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let module: String = row.get(1)?;
        let sig: String = row.get(2)?;
        let Some(dest) = target(files, &path, &module) else {
            continue;
        };
        let sig = sig.trim_start();
        let mut words = sig.split_whitespace();
        let reexport = match words.next() {
            Some("export") => true,
            Some("import") => false,
            _ if sig.starts_with("import{") => false,
            _ if sig.starts_with("export{") => true,
            _ => continue,
        };
        let next = words.next();
        if next == Some("type") {
            continue;
        }
        if reexport && next == Some("*") && words.next() == Some("from") {
            exports.stars.entry(path).or_default().push(dest.to_owned());
            continue;
        }
        let Some((_, tail)) = sig.split_once('{') else {
            continue;
        };
        let Some((names, _)) = tail.split_once('}') else {
            continue;
        };
        for binding in names.split(',') {
            let parts: Vec<_> = binding.split_whitespace().collect();
            let (name, alias) = match parts.as_slice() {
                [a] => (*a, *a),
                [a, "as", b] => (*a, *b),
                _ => continue,
            };
            let key = (path.clone(), alias.to_owned());
            let remote = (dest.to_owned(), name.to_owned());
            if reexport {
                exports.named.entry(key).or_default().push(remote)
            } else {
                imports.push((key, remote))
            }
        }
    }
    let mut insert = db.prepare_cached("INSERT INTO bindings VALUES(?,?,?,?)")?;
    for ((path, alias), remote) in imports {
        let candidates = exports.destinations(remote);
        if candidates.len() == 1 {
            let (dest, name) = candidates.into_iter().next().unwrap();
            insert.execute(params![path, alias, dest, name])?;
        }
    }
    Ok(())
}
