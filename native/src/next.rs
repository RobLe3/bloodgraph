// File-local framework facts are synthesized after ordinary language resolution.
// Never evaluate next.config or a user's JS. A config only opts its own root in.
use crate::*;
use std::collections::{BTreeMap, HashMap};
use std::path::Path;

#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Page,
    Api,
    Handler,
}

fn route(path: &str) -> Option<(Kind, String)> {
    let relative = path.strip_prefix("src/").unwrap_or(path);
    let (dir, file) = relative.split_once('/')?;
    let (bare, ext) = file.rsplit_once('.')?;
    if !matches!(ext, "ts" | "tsx" | "js" | "jsx" | "mjs" | "cjs") {
        return None;
    }
    let mut segments = bare.split('/').collect::<Vec<_>>();
    let leaf = *segments.last()?;
    if segments
        .iter()
        .any(|s| matches!(*s, "__tests__" | "__mocks__" | "node_modules"))
    {
        return None;
    }
    let kind = match dir {
        "app" => {
            segments.pop();
            if segments
                .iter()
                .any(|s| s.starts_with('@') || s.starts_with('_') || s.starts_with("(."))
            {
                return None;
            }
            segments.retain(|s| !s.starts_with('(') || !s.ends_with(')'));
            match leaf {
                "page" => Kind::Page,
                "route" => Kind::Handler,
                _ => return None,
            }
        }
        "pages" => {
            if leaf.starts_with('_')
                || matches!(
                    leaf.rsplit_once('.').map(|x| x.1),
                    Some("test" | "spec" | "stories" | "config" | "d")
                )
            {
                return None;
            }
            if leaf == "index" {
                segments.pop();
            }
            if segments.first() == Some(&"api") {
                Kind::Api
            } else {
                Kind::Page
            }
        }
        _ => return None,
    };
    let mut url = String::new();
    for s in segments {
        url.push('/');
        let rest = s
            .strip_prefix("[[...")
            .and_then(|x| x.strip_suffix("]]"))
            .or_else(|| s.strip_prefix("[...").and_then(|x| x.strip_suffix(']')));
        if let Some(key) = rest.or_else(|| s.strip_prefix('[').and_then(|x| x.strip_suffix(']'))) {
            if key.is_empty() || key.contains(['[', ']', '/']) {
                return None;
            }
            url.push(':');
            url.push_str(key);
            if rest.is_some() {
                url.push('*');
            }
        } else {
            url.push_str(s)
        }
    }
    if url.is_empty() {
        url.push('/');
    }
    Some((kind, url))
}

pub fn activates(path: &str) -> bool {
    if path == "package.json" || path.ends_with("/package.json") {
        let Some(pkg) = source(path)
            .ok()
            .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        else {
            return false;
        };
        return ["dependencies", "devDependencies", "peerDependencies"]
            .iter()
            .any(|k| {
                pkg.get(k)
                    .and_then(|deps| deps.get("next"))
                    .is_some_and(Value::is_string)
            });
    }
    path.rsplit('/').next().is_some_and(|s| {
        matches!(
            s,
            "next.config.js"
                | "next.config.ts"
                | "next.config.mjs"
                | "next.config.cjs"
                | "next.config.cts"
                | "next.config.mts"
        )
    })
}

fn matches_path(pattern: &str, href: &str) -> bool {
    let mut segments = href.split('/');
    for part in pattern.split('/') {
        let Some(value) = segments.next() else {
            return false;
        };
        if part.starts_with(':') {
            if value.is_empty() {
                return false;
            }
            if part.ends_with('*') {
                return true;
            }
        } else if part != value {
            return false;
        }
    }
    segments.next().is_none()
}

// Inspect literal hrefs in the selected component body only. Do not scan
// comments or strings, and don't guess which computed destination wins.
fn links(src: &str, lang: &str, first: usize, last: usize) -> Res<Vec<(String, usize)>> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&codegraph_kernel::grammar_for(lang).ok_or("missing JSX grammar")?)?;
    let tree = parser.parse(src, None).ok_or("route parser stopped")?;
    let mut out = Vec::new();
    let root = tree.root_node();
    let mut stack = Vec::new();
    for child in root.named_children(&mut root.walk()) {
        if child.kind() != "export_statement" {
            continue;
        }
        let Some(decl) = child.child_by_field_name("declaration") else {
            continue;
        };
        if decl.start_position().row + 1 == first
            && decl.end_position().row + 1 == last
            && child
                .children(&mut child.walk())
                .any(|x| x.kind() == "default")
        {
            if let Some(body) = decl.child_by_field_name("body") {
                stack.push(body);
            }
        }
    }
    while let Some(node) = stack.pop() {
        let line = node.start_position().row + 1;
        if line > last || node.end_position().row + 1 < first {
            continue;
        }
        if matches!(
            node.kind(),
            "function_declaration"
                | "function_expression"
                | "generator_function_declaration"
                | "generator_function"
                | "arrow_function"
                | "method_definition"
                | "class_declaration"
        ) {
            continue;
        }
        if node.kind() == "jsx_attribute" {
            let Some(parent) = node.parent() else {
                continue;
            };
            let Some(tag) = parent.child_by_field_name("name") else {
                continue;
            };
            if !matches!(&src[tag.byte_range()], "a" | "Link") {
                continue;
            }
            let (Some(k), Some(v)) = (node.named_child(0), node.named_child(1)) else {
                continue;
            };
            if &src[k.byte_range()] != "href" || v.kind() != "string" {
                continue;
            }
            let raw = &src[v.byte_range()];
            if raw.len() < 3 || !raw.starts_with(['"', '\'']) {
                continue;
            }
            let Some(value) = raw.get(1..raw.len() - 1) else {
                continue;
            };
            let href = value.split(['?', '#']).next().unwrap_or("");
            if href.starts_with('/') && !href.starts_with("//") && !href.contains(['\\', '{', '}'])
            {
                out.push((href.to_owned(), line));
            }
        } else {
            stack.extend(node.named_children(&mut node.walk()));
        }
    }
    Ok(out)
}

pub fn stored(db: &Connection) -> Res<HashSet<String>> {
    Ok(db
        .prepare_cached("SELECT root FROM next_roots")?
        .query_map([], |row| row.get::<_, String>(0))?
        .collect::<Result<_, _>>()?)
}

pub fn refresh(db: &Connection, paths: &[String], active: &HashSet<String>) -> Res<()> {
    db.execute("DELETE FROM next_roots", [])?;
    for dir in active {
        db.prepare_cached("INSERT INTO next_roots VALUES(?)")?
            .execute([dir])?;
    }
    let roots = active.iter().map(Path::new).collect::<HashSet<_>>();
    db.execute_batch(
        "DELETE FROM edges WHERE derived=2;
                      DELETE FROM symbols WHERE kind='route' AND id GLOB 'next:*';",
    )?;
    if roots.is_empty() {
        return Ok(());
    }
    let mut pages: HashMap<&Path, BTreeMap<String, Vec<String>>> = HashMap::new();
    let mut pending = Vec::new();
    let mut verified = node::Verified::default();
    let mut handlers=db.prepare_cached(
        "SELECT s.id,s.name,s.start,s.end,s.col,s.end_col,
            EXISTS(SELECT 1 FROM refs r WHERE r.path=s.path AND r.kind='default_declaration' AND r.name=s.name)
         FROM symbols s JOIN files f ON f.path=s.path
         WHERE s.path=? AND s.kind IN ('class','function') AND s.q=s.name AND s.exported=1 AND f.error=''
         ORDER BY s.start,s.col,s.id")?;
    let mut insert = db.prepare_cached(
        "INSERT INTO symbols(id,path,kind,name,q,start,end,col,end_col,sig,exported)
         VALUES(?1,?2,'route',?3,?4,?5,?6,?7,?8,?3,0)",
    )?;
    let mut edge = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,2)")?;
    for file in paths {
        let path = Path::new(file);
        let Some(root) = path.ancestors().find(|p| roots.contains(*p)) else {
            continue;
        };
        let rel = path
            .strip_prefix(root)?
            .to_str()
            .ok_or("invalid route path")?;
        let Some((kind, url)) = route(rel) else {
            continue;
        };
        let mut rows = handlers.query([file])?;
        let mut seen = HashSet::new();
        while let Some(r) = rows.next()? {
            let target: String = r.get(0)?;
            let name: String = r.get(1)?;
            let default: bool = r.get(6)?;
            let label = match kind {
                Kind::Page if default => url.clone(),
                Kind::Api if default => format!("ANY {url}"),
                Kind::Handler
                    if !default
                        && matches!(
                            name.as_str(),
                            "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "HEAD" | "OPTIONS"
                        ) =>
                {
                    format!("{name} {url}")
                }
                _ => continue,
            };
            if !seen.insert(label.clone()) {
                continue;
            }
            let first: usize = r.get(2)?;
            let last: usize = r.get(3)?;
            let id = format!("next:{}:{file}:{label}", file.len());
            insert.execute(params![
                id,
                file,
                label,
                format!("{file}::route:{label}"),
                first,
                last,
                r.get::<_, usize>(4)?,
                r.get::<_, usize>(5)?
            ])?;
            edge.execute(params![
                file,
                id,
                target,
                if kind == Kind::Page {
                    "calls"
                } else {
                    "references"
                },
                first
            ])?;
            if kind == Kind::Page {
                pages
                    .entry(root)
                    .or_default()
                    .entry(url.clone())
                    .or_default()
                    .push(id);
                let lang = language(file).ok_or("unknown route language")?;
                if matches!(lang, "tsx" | "jsx" | "javascript") {
                    let text = verified.read(db, file)?;
                    if text.contains("href") {
                        for (href, line) in links(&text, lang, first, last)? {
                            pending.push((root, file, target.clone(), href, line));
                        }
                    }
                }
            }
        }
    }
    for (root, file, origin, href, line) in pending {
        let table = &pages[root];
        let ids = if let Some(exact) = table.get(&href) {
            exact
        } else {
            let mut candidates = table
                .iter()
                .filter(|(pattern, _)| pattern.contains(':') && matches_path(pattern, &href));
            let Some((_, ids)) = candidates.next() else {
                continue;
            };
            if candidates.next().is_some() {
                continue;
            }
            ids
        };
        if let [dest] = ids.as_slice() {
            edge.execute(params![file, origin, dest, "navigates", line])?;
        }
    }
    Ok(())
}
