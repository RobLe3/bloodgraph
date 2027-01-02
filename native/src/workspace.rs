// Conservative subset: a pnpm workspace, an explicit dependency and a package
// root exported under the importing TypeScript project's source condition.
// No project execution, node_modules lookup, guessed package names or paths.
use crate::*;
use std::collections::{BTreeMap, BTreeSet};

pub type Entries = BTreeSet<(String, String, String)>;

pub fn stored(db: &Connection) -> Res<Entries> {
    let mut stmt = db.prepare("SELECT owner,name,target FROM workspace_entries")?;
    let rows = stmt.query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)))?;
    Ok(rows.collect::<Result<_, _>>()?)
}

pub fn replace(db: &Connection, entries: &Entries) -> Res<()> {
    db.execute("DELETE FROM workspace_entries", [])?;
    let mut put = db.prepare("INSERT INTO workspace_entries VALUES(?,?,?)")?;
    for (owner, name, target) in entries {
        put.execute(params![owner, name, target])?;
    }
    Ok(())
}

pub fn metadata(path: &str) -> bool {
    matches!(path.rsplit('/').next(), Some("go.mod" | "go.work"))
        || path == "pnpm-workspace.yaml"
        || path.starts_with("packages/")
            && matches!(
                path.rsplit('/').next(),
                Some("package.json" | "tsconfig.base.json" | "tsconfig.json")
            )
}

// Reject nontrivial membership patterns, negation, aliases and exclusions.
fn members(text: &str) -> bool {
    let mut active = false;
    let mut seen = false;
    let mut included = false;
    for line in text.lines() {
        let s = line.trim();
        if s.is_empty() || s.starts_with('#') {
            continue;
        }
        if !line.starts_with(' ') {
            active = s == "packages:";
            if active {
                if seen {
                    return false;
                }
                seen = true;
            } else if !s.contains(':') || s.contains("packages") {
                return false;
            }
        } else if active {
            let Some(item) = s.strip_prefix("- ") else {
                return false;
            };
            if item == "packages/*" {
                included = true;
            } else if item.starts_with("packages")
                || !item
                    .chars()
                    .all(|c| c.is_ascii_alphanumeric() || "-_/".contains(c))
                    && !item.strip_suffix("/*").is_some_and(|p| {
                        p.chars()
                            .all(|c| c.is_ascii_alphanumeric() || "-_".contains(c))
                    })
            {
                return false;
            }
        }
    }
    included
}

fn condition<'a>(config: &'a Value, base: Option<&'a Value>) -> Option<&'a str> {
    config.as_object()?;
    let inherited = match config.get("extends") {
        None => None,
        Some(s) if s.as_str() == Some("../tsconfig.base.json") => {
            let parent = base?;
            if !parent.is_object() || parent.get("extends").is_some() {
                return None;
            }
            parent.get("compilerOptions")
        }
        _ => return None,
    };
    let local = config.get("compilerOptions");
    for options in [local, inherited].into_iter().flatten() {
        if !options.is_object()
            || ["paths", "baseUrl", "moduleSuffixes"]
                .iter()
                .any(|k| options.get(k).is_some())
            || options
                .get("resolvePackageJsonExports")
                .is_some_and(|v| v.as_bool() != Some(true))
        {
            return None;
        }
    }
    let option = |k: &str| local.and_then(|x| x.get(k)).or_else(|| inherited?.get(k));
    if option("moduleResolution")?.as_str()? != "bundler" {
        return None;
    }
    let [key] = option("customConditions")?.as_array()?.as_slice() else {
        return None;
    };
    let key = key.as_str()?;
    (!key.is_empty() && !matches!(key, "default" | "import" | "require" | "types" | "node"))
        .then_some(key)
}

fn entry(pkg: &Value, condition: &str) -> Option<String> {
    let map = pkg.get("exports")?.get(".")?.as_object()?;
    // serde_json preserve_order is necessary: an earlier default wins.
    let (key, value) = map.iter().next()?;
    if key != condition {
        return None;
    }
    let rel = value.as_str()?.strip_prefix("./")?;
    if rel.contains(['\\', ':', '%', '#', '?'])
        || rel
            .split('/')
            .any(|p| matches!(p, "" | "." | ".." | "node_modules"))
        || !(rel.ends_with(".ts") || rel.ends_with(".tsx"))
        || rel.ends_with(".d.ts")
    {
        return None;
    }
    Some(rel.to_owned())
}

fn text(file: &str) -> Res<String> {
    // Malformed optional metadata cannot justify a link. Do not mask actual I/O
    // failures or treat a disappeared file as a verified empty configuration.
    if fs::metadata(file)?.len() > LIMIT {
        return Ok(String::new());
    }
    match source(file) {
        Err(err)
            if err
                .downcast_ref::<std::io::Error>()
                .is_some_and(|e| e.kind() == std::io::ErrorKind::InvalidData) =>
        {
            Ok(String::new())
        }
        result => result,
    }
}

fn scoped(name: &str) -> bool {
    let Some((scope, leaf)) = name.strip_prefix('@').and_then(|s| s.split_once('/')) else {
        return false;
    };
    [scope, leaf].iter().all(|s| {
        !s.is_empty()
            && !s.starts_with('.')
            && s.chars()
                .all(|c| c.is_ascii_alphanumeric() || "-_.".contains(c))
    })
}

// Only a single, self-contained root module. A nested boundary, workspace,
// replacement or dependency graph needs build context we do not have.
fn go_module(text: &str) -> Option<&str> {
    let mut module = None;
    let mut version = false;
    for line in text.lines() {
        let parts = line.split_whitespace().collect::<Vec<_>>();
        match parts.as_slice() {
            [] => (),
            ["module", name]
                if module.is_none()
                    && name.split('/').all(|s| {
                        !s.is_empty()
                            && !s.starts_with('.')
                            && !s.ends_with('.')
                            && s.bytes()
                                .all(|c| c.is_ascii_alphanumeric() || b"-_.".contains(&c))
                    }) =>
            {
                module = Some(*name)
            }
            ["go", v]
                if !version
                    && v.starts_with("1.")
                    && v[2..]
                        .split('.')
                        .all(|n| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit())) =>
            {
                version = true
            }
            _ => return None,
        }
    }
    module
}

pub fn derive(paths: &[String], metadata: &HashSet<String>) -> Res<Entries> {
    let mut entries = Entries::new();
    if metadata.contains("go.mod")
        && paths.iter().any(|p| p.ends_with(".go"))
        && !metadata
            .iter()
            .any(|p| p.ends_with("/go.mod") || p.ends_with("go.work"))
    {
        if let Some(module) = go_module(&text("go.mod")?) {
            entries.insert((String::new(), "go:module".into(), module.to_owned()));
        }
    }
    if !metadata.contains("pnpm-workspace.yaml") || !members(&text("pnpm-workspace.yaml")?) {
        return Ok(entries);
    }
    let mut packages = BTreeMap::new();
    let mut owners = BTreeMap::new();
    let mut configs = BTreeMap::new();
    for file in metadata {
        if file.ends_with("go.mod") || file.ends_with("go.work") {
            continue;
        }
        let Some((dir, name)) = file.rsplit_once('/') else {
            continue;
        };
        let Some(rest) = dir.strip_prefix("packages/") else {
            continue;
        };
        if rest.contains('/') {
            // Nested projects need their own resolution rules.
            if name == "tsconfig.json" || name == "package.json" {
                return Ok(entries);
            }
            continue;
        }
        let Ok(value) = serde_json::from_str::<Value>(&text(file)?) else {
            return Ok(entries);
        };
        if !value.is_object() {
            return Ok(entries);
        }
        if name == "package.json" {
            if let Some(key) = value.get("name").and_then(Value::as_str) {
                if owners.insert(key.to_owned(), dir).is_some() {
                    return Ok(entries);
                }
            }
            packages.insert(dir, value);
        } else if name == "tsconfig.json" {
            configs.insert(dir, value);
        }
    }
    let base = if metadata.contains("packages/tsconfig.base.json") {
        serde_json::from_str::<Value>(&text("packages/tsconfig.base.json")?).ok()
    } else {
        None
    };
    for (dir, pkg) in &packages {
        let Some(key) = configs
            .get(dir)
            .and_then(|cfg| condition(cfg, base.as_ref()))
        else {
            continue;
        };
        for section in ["dependencies", "devDependencies"] {
            let Some(deps) = pkg.get(section).and_then(Value::as_object) else {
                continue;
            };
            for (name, version) in deps {
                if version.as_str() != Some("workspace:*")
                    || !scoped(name)
                    || [
                        "dependencies",
                        "devDependencies",
                        "optionalDependencies",
                        "peerDependencies",
                    ]
                    .iter()
                    .any(|k| {
                        pkg.get(k)
                            .and_then(|v| v.get(name))
                            .is_some_and(|v| v != version)
                    })
                {
                    continue;
                }
                let Some(&owner) = owners.get(name) else {
                    continue;
                };
                if owner == *dir {
                    continue;
                }
                let Some(rel) = entry(&packages[owner], key) else {
                    continue;
                };
                let path = format!("{owner}/{rel}");
                if paths.binary_search(&path).is_ok() {
                    entries.insert((dir.to_string(), name.clone(), path));
                }
            }
        }
    }
    Ok(entries)
}
