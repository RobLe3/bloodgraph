//! Bash extraction never invokes a shell or expands a project word.
use super::*;
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl Iterator<Item = Node<'_>> {
    (0..n.named_child_count()).filter_map(move |i| n.named_child(i))
}

fn literal<'a>(n: Node<'_>, src: &'a str) -> Option<&'a str> {
    let s = &src[n.byte_range()];
    match n.kind() {
        "word" => Some(s),
        "raw_string" => s.strip_prefix('\'')?.strip_suffix('\''),
        "string" if children(n).all(|c| c.kind() == "string_content") => {
            s.strip_prefix('"')?.strip_suffix('"')
        }
        _ => None,
    }
}

fn command<'a>(n: Node<'_>, src: &'a str) -> Option<&'a str> {
    let name = n.child_by_field_name("name")?;
    if name.named_child_count() != 1 {
        return None;
    }
    literal(name.named_child(0)?, src)
}

fn identifier(s: &str) -> bool {
    !s.is_empty()
        && s.bytes()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, b'_' | b'-' | b'.' | b':'))
}

// A bare "source file.sh" can be redirected by PATH. Never search the
// filesystem or consult the user's environment to choose a provider.
fn source_target<'a>(n: Node<'_>, src: &'a str) -> Option<&'a str> {
    let word = literal(n.child_by_field_name("argument")?, src)?;
    if !word.contains('/') || word.starts_with('-') {
        return None;
    }
    let path = word.trim_start_matches("./");
    (matches!(language(path), Some("bash"))
        && path.split('/').all(|c| !matches!(c, "" | "." | ".."))
        && path
            .chars()
            .all(|c| c.is_alphanumeric() || matches!(c, '/' | '-' | '_' | '.' | ' ')))
    .then_some(path)
}

fn calls(db: &Connection, path: &str, id: &str, body: Node<'_>, src: &str) -> Res<()> {
    let mut stack = vec![body];
    while let Some(n) = stack.pop() {
        // Defining a nested function does not execute its body.
        if n.kind() == "function_definition" {
            continue;
        }
        stack.extend(children(n));
        if n.kind() != "command" {
            continue;
        }
        if let Some(word) = command(n, src).filter(|s| identifier(s)) {
            db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'bash_apply',?)")?
                .execute(params![path, id, word, n.start_position().row + 1])?;
        }
    }
    Ok(())
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_bash::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Bash parser stopped")?;
    let root = tree.root_node();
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
        root.end_position().row + 1,
        0,
        0,
        "",
        false,
    )?;
    let column = |pos: usize, col: usize| src[pos - col..pos].encode_utf16().count();
    let mut fixed_cwd = true;
    for n in children(root) {
        // A background job cannot install functions in the parent shell.
        if n.next_sibling().is_some_and(|s| s.kind() == "&") {
            continue;
        }
        let line = n.start_position().row + 1;
        match n.kind() {
            "command" if !root.has_error() => match command(n, src) {
                Some("cd" | "pushd" | "popd") => fixed_cwd = false,
                Some("source" | ".") if fixed_cwd => {
                    if let Some(target) = source_target(n, src) {
                        db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'bash_source',?)")?
                            .execute(params![path, file, target, line])?;
                    }
                }
                _ => {}
            },
            "unset_command" if !root.has_error() => {
                // Unsetting a function can invalidate an otherwise unique
                // source binding. Do not infer the order of later calls.
                if children(n).any(|p| &src[p.byte_range()] == "-f") {
                    for var in children(n).filter(|p| p.kind() == "variable_name") {
                        db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'bash_mask',?)")?
                            .execute(params![path, file, &src[var.byte_range()], line])?;
                    }
                }
            }
            "function_definition" => {
                let Some(name) = n
                    .child_by_field_name("name")
                    .and_then(|v| literal(v, src))
                    .filter(|s| identifier(s))
                else {
                    continue;
                };
                let Some(body) = n.child_by_field_name("body") else {
                    continue;
                };
                let hash = digest(format!("{path}:{}:{name}", n.start_byte()).as_bytes());
                let id = format!("function:{}", &hash[..32]);
                put(
                    db,
                    false,
                    path,
                    &id,
                    "function",
                    name,
                    name,
                    line,
                    n.end_position().row + 1,
                    column(n.start_byte(), n.start_position().column),
                    column(n.end_byte(), n.end_position().column),
                    src[n.start_byte()..body.start_byte()].trim_end(),
                    false,
                )?;
                db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
                    .execute(params![path, file, id, line])?;
                if !root.has_error() {
                    calls(db, path, &id, body, src)?;
                }
            }
            _ => {}
        }
    }
    Ok(if root.has_error() {
        "Bash syntax tree contains errors; partial results".into()
    } else {
        String::new()
    })
}
