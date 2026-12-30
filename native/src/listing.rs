use crate::*;
use std::collections::HashMap;

fn owner(path: &str, cache: &mut HashMap<String, Option<String>>) -> String {
    for dir in Path::new(path).ancestors().skip(1) {
        let Some(key) = dir.to_str() else { continue };
        let group = cache.entry(key.to_owned()).or_insert_with(|| {
            for manifest in ["package.json", "composer.json"] {
                let p = dir.join(manifest);
                let Ok(raw) = source(p.to_str()?) else {
                    continue;
                };
                let Ok(data) = serde_json::from_str::<Value>(raw.trim_start_matches('\u{feff}'))
                else {
                    continue;
                };
                let Some(name) = data["name"].as_str().map(str::trim) else {
                    continue;
                };
                if !name.is_empty() && name.len() <= 256 && !name.chars().any(char::is_control) {
                    let location = if key.is_empty() { "." } else { key };
                    return Some(format!("{name} ({location})"));
                }
            }
            None
        });
        if let Some(name) = group {
            return name.clone();
        }
    }
    "No owning package".into()
}

// Match the reference's unanchored path convention. Only * ** and ? have
// special meaning. Build a bounded, non-backtracking expression.
fn glob(pattern: &str) -> Res<regex::Regex> {
    let mut expr = String::new();
    let mut chars = pattern.chars().peekable();
    while let Some(c) = chars.next() {
        match c {
            '*' if chars.next_if_eq(&'*').is_some() => expr.push_str(".*"),
            '*' => expr.push_str("[^/]*"),
            '?' => expr.push_str("[^/]"),
            _ => expr.push_str(&regex::escape(&c.to_string())),
        }
    }
    Ok(regex::RegexBuilder::new(&expr)
        .size_limit(1024 * 1024)
        .build()?)
}

pub fn select(db: &Connection, request: &str) -> Res<Value> {
    let (path, pattern, format): (String, String, String) = serde_json::from_str(request)?;
    let path = path.replace('\\', "/");
    let prefix = path
        .split('/')
        .filter(|s| !matches!(*s, "." | ""))
        .collect::<Vec<_>>()
        .join("/");
    if prefix.split('/').any(|p| p == "..") || pattern.len() > 512 {
        return Err("unsupported path or pattern".into());
    }
    let matcher = glob(&pattern)?;
    let mut stmt = db.prepare_cached(
        "SELECT f.path,f.lang,(SELECT count(*) FROM symbols s WHERE s.path=f.path) FROM files f
        WHERE ?1='' OR f.path=?1 OR substr(f.path,1,length(?1)+1)=?1||'/' ORDER BY f.path",
    )?;
    let mut rows = stmt.query([prefix])?;
    let mut cache = HashMap::new();
    let mut data = Vec::new();
    let mut total = 0;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        if !matcher.is_match(&path) {
            continue;
        }
        total += 1;
        if data.len() >= 1000 {
            continue;
        }
        let lang: String = row.get(1)?;
        let bucket = match format.as_str() {
            "package" => owner(&path, &mut cache),
            "grouped" => lang.clone(),
            _ => String::new(),
        };
        data.push((bucket, path, lang, row.get::<_, usize>(2)?));
    }
    data.sort_unstable();
    let entries=data.into_iter().map(|(bucket,path,lang,count)|json!({"bucket":bucket,"path":path,"lang":lang,"count":count})).collect::<Vec<_>>();
    Ok(json!({"entries":entries,"total":total}))
}
