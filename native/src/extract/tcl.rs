//! Tcl: resolve literal commands, never evaluate scripts or run a Tcl interpreter.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl Iterator<Item = Node<'_>> {
    (0..n.named_child_count()).filter_map(move |i| n.named_child(i))
}

fn name<'s>(n: Node<'_>, src: &'s str) -> Option<&'s str> {
    let value = &src[n.byte_range()];
    (n.kind() == "simple_word"
        && value
            .strip_prefix("::")
            .unwrap_or(value)
            .split("::")
            .all(|part| {
                !part.is_empty()
                    && part
                        .chars()
                        .all(|c| c.is_alphanumeric() || matches!(c, '_' | '-'))
            }))
    .then_some(value)
}

fn qualify(ns: &str, word: &str) -> String {
    if word.starts_with("::") {
        word.to_owned()
    } else {
        format!("{ns}::{word}")
    }
}

// A command name can be a sequence of tokens. A literal prefix in
// "read$mode" is not a call to "read".
fn command<'s>(n: Node<'_>, src: &'s str) -> Option<&'s str> {
    let mut cursor = n.walk();
    let mut parts = n.children_by_field_name("name", &mut cursor);
    let literal = name(parts.next()?, src)?;
    parts.next().is_none().then_some(literal)
}

fn source_target<'s>(n: Node<'_>, src: &'s str) -> Option<&'s str> {
    let args = n.child_by_field_name("arguments")?;
    if args.named_child_count() != 1 {
        return None;
    }
    let arg = args.named_child(0)?;
    let raw = &src[arg.byte_range()];
    let text = match arg.kind() {
        "simple_word" => raw,
        "quoted_word" => raw.strip_prefix('"')?.strip_suffix('"')?,
        "braced_word" | "braced_word_simple" => raw.strip_prefix('{')?.strip_suffix('}')?,
        _ => return None,
    };
    let path = text.trim_start_matches("./");
    // Match indexed paths only, relative to the project working directory.
    // Never open files from script text.
    (path.ends_with(".tcl")
        && path.split('/').all(|part| !matches!(part, "" | "." | ".."))
        && path
            .chars()
            .all(|c| c.is_alphanumeric() || matches!(c, '/' | '_' | '-' | '.' | ' ')))
    .then_some(path)
}

fn valid_script(root: Node<'_>, src: &str) -> bool {
    // Tcl accepts EOF after a complete command. The grammar inserts a
    // missing newline at the root. Tolerate only that single token; keep
    // every other syntax diagnostic, including errors inside proc bodies.
    !root.has_error()
        || (!src.ends_with('\n') && root.child_count() > 0 && {
            let last = root.child_count() - 1;
            root.child(last)
                .is_some_and(|c| c.is_missing() && c.kind() == "\n" && c.start_byte() == src.len())
                && (0..last).all(|i| root.child(i).is_some_and(|c| !c.has_error()))
        })
}

// The scanner can emit a spurious concatenation before ';'. Only retry
// parser-recognized separators, never a global string replacement. Equal
// byte widths keep original text slices valid. Keep the original error
// tree unless this accounts for every error.
fn parse(src: &str) -> Res<tree_sitter::Tree> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_tcl::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Tcl parser stopped")?;
    if src.contains(';') && !valid_script(tree.root_node(), src) {
        let mut retry = None;
        let mut stack = vec![tree.root_node()];
        while let Some(n) = stack.pop() {
            if n.kind() == ";" && !n.is_missing() && &src[n.byte_range()] == ";" {
                retry.get_or_insert_with(|| src.as_bytes().to_vec())[n.start_byte()] = b'\n';
            } else {
                stack.extend((0..n.child_count()).filter_map(|i| n.child(i)));
            }
        }
        if let Some(text) = retry {
            let alternative = parser.parse(text, None).ok_or("Tcl parser stopped")?;
            if valid_script(alternative.root_node(), src) {
                return Ok(alternative);
            }
        }
    }
    Ok(tree)
}

// Physical positions always refer to the unmodified source.
struct Lines(Vec<usize>);
impl Lines {
    fn number(&self, offset: usize) -> usize {
        self.0.partition_point(|&start| start <= offset)
    }
    fn column(&self, src: &str, offset: usize) -> usize {
        src[self.0[self.number(offset) - 1]..offset]
            .encode_utf16()
            .count()
    }
}

fn applications(
    db: &Connection,
    path: &str,
    id: &str,
    body: Node<'_>,
    src: &str,
    lines: &Lines,
) -> Res<()> {
    let mut stack = vec![body];
    while let Some(n) = stack.pop() {
        // Braced arguments are data, even when the grammar happens to
        // parse them as commands. Only the known proc body is a script.
        if n != body
            && matches!(
                n.kind(),
                "braced_word" | "braced_word_simple" | "procedure" | "namespace" | "comment"
            )
        {
            continue;
        }
        if n.kind() == "command" {
            if let Some(word) = command(n, src) {
                db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'tcl_apply',?)")?
                    .execute(params![path, id, word, lines.number(n.start_byte())])?;
            }
        }
        stack.extend(children(n));
    }
    Ok(())
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let tree = parse(src)?;
    let root = tree.root_node();
    let valid = valid_script(root, src);
    let lines = Lines(
        std::iter::once(0)
            .chain(src.match_indices('\n').map(|(i, _)| i + 1))
            .collect(),
    );
    let file = format!("file:{path}");
    put(
        db,
        false,
        path,
        &file,
        "file",
        path,
        path,
        1,
        lines.number(src.len()),
        0,
        0,
        "",
        false,
    )?;
    let mut scopes = vec![(root, String::new())];
    let mut loads = vec![];
    let mut static_paths = true;
    while let Some((scope, ns)) = scopes.pop() {
        for n in children(scope) {
            match n.kind() {
                "namespace" => {
                    let Some(words) = n.named_child(0).filter(|w| w.named_child_count() == 3)
                    else {
                        continue;
                    };
                    let (op, target, body) = (
                        words.named_child(0).unwrap(),
                        words.named_child(1).unwrap(),
                        words.named_child(2).unwrap(),
                    );
                    if name(op, src) == Some("eval") && body.kind() == "braced_word" {
                        if let Some(namespace) = name(target, src) {
                            scopes.push((body, qualify(&ns, namespace)));
                        }
                    }
                }
                "command" if scope == root => match command(n, src) {
                    Some("cd" | "::cd") => static_paths = false,
                    Some("source" | "::source") => match source_target(n, src) {
                        Some(target) => loads.push((target, lines.number(n.start_byte()))),
                        None => static_paths = false,
                    },
                    _ => {}
                },
                "procedure" => {
                    let Some(word) = n.child_by_field_name("name").and_then(|p| name(p, src))
                    else {
                        continue;
                    };
                    let Some(body) = n
                        .child_by_field_name("body")
                        .filter(|p| p.kind() == "braced_word")
                    else {
                        continue;
                    };
                    let q = qualify(&ns, word);
                    let short = q.rsplit("::").next().unwrap();
                    let hash = digest(format!("{path}:{}:{q}", n.start_byte()).as_bytes());
                    let id = format!("function:{}", &hash[..32]);
                    let start = lines.number(n.start_byte());
                    put(
                        db,
                        false,
                        path,
                        &id,
                        "function",
                        short,
                        &q,
                        start,
                        lines.number(n.end_byte()),
                        lines.column(src, n.start_byte()),
                        lines.column(src, n.end_byte()),
                        src[n.start_byte()..body.start_byte()].trim_end(),
                        false,
                    )?;
                    db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
                        .execute(params![path, file, id, start])?;
                    if valid {
                        applications(db, path, &id, body, src, &lines)?;
                    }
                }
                _ => {}
            }
        }
    }
    if !valid {
        return Ok("Tcl syntax tree contains errors; partial results".into());
    }
    if static_paths {
        for (target, line) in loads {
            db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'tcl_source',?)")?
                .execute(params![path, file, target, line])?;
        }
    }
    Ok(String::new())
}

#[derive(Default)]
struct Script {
    sources: Vec<String>,
    definitions: Vec<(String, String)>,
    sites: Vec<(String, String, String, usize)>,
}

// The same source can occur in unrelated workspaces inside a monorepo.
// Build a namespace table per caller script, not a project-wide name index.
pub(crate) fn link(db: &Connection) -> Res<()> {
    let mut scripts = BTreeMap::<String, Script>::new();
    let mut defs = db.prepare(
        "SELECT s.path,s.q,s.id FROM files f JOIN symbols s ON s.path=f.path
        WHERE f.lang='tcl' AND f.error='' AND s.kind='function'",
    )?;
    let mut rows = defs.query([])?;
    while let Some(r) = rows.next()? {
        scripts
            .entry(r.get(0)?)
            .or_default()
            .definitions
            .push((r.get(1)?, r.get(2)?));
    }
    let mut refs = db.prepare(
        "SELECT r.path,r.src,s.q,r.name,r.line,r.kind FROM refs r
        JOIN symbols s ON s.id=r.src WHERE r.kind IN ('tcl_apply','tcl_source')",
    )?;
    let mut rows = refs.query([])?;
    while let Some(r) = rows.next()? {
        let script = scripts.entry(r.get(0)?).or_default();
        if r.get_ref(5)?.as_str()? == "tcl_source" {
            script.sources.push(r.get(3)?);
        } else {
            script
                .sites
                .push((r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?));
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
            let Some((ns, _)) = q.rsplit_once("::") else {
                continue;
            };
            let primary = qualify(ns, word);
            // An ambiguous local command is not permission to fall back.
            let target = visible.get(primary.as_str()).or_else(|| {
                if ns.is_empty() || word.starts_with("::") {
                    None
                } else {
                    visible.get(qualify("", word).as_str())
                }
            });
            if let Some(Some(dst)) = target {
                insert.execute(params![path, id, dst, line])?;
            }
        }
    }
    Ok(())
}
