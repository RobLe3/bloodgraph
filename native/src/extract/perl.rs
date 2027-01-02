//! Package declarations and statically named calls. Never load a module,
//! run a BEGIN block or consult the host interpreter's @INC.
use super::*;
use tree_sitter::Node;

fn children(n: Node<'_>) -> impl Iterator<Item = Node<'_>> {
    (0..n.named_child_count()).filter_map(move |i| n.named_child(i))
}

fn field<'a>(n: Node<'_>, key: &str, src: &'a str) -> Option<&'a str> {
    let name = &src[n.child_by_field_name(key)?.byte_range()];
    let name = if key == "function" {
        name.strip_prefix('&').unwrap_or(name)
    } else {
        name
    };
    name.split("::")
        .all(|part| {
            part.starts_with(|c: char| c == '_' || c.is_ascii_alphabetic())
                && part.bytes().all(|c| c == b'_' || c.is_ascii_alphanumeric())
        })
        .then_some(name)
}

fn qualified(package: &str, name: &str) -> String {
    if name.contains("::") {
        name.to_owned()
    } else {
        format!("{package}::{name}")
    }
}

fn column(n: Node<'_>, src: &str, end: bool) -> usize {
    let (offset, point) = if end {
        (n.end_byte(), n.end_position())
    } else {
        (n.start_byte(), n.start_position())
    };
    src[offset - point.column..offset].encode_utf16().count()
}

// An explicit package on the *declaration* does not change the lexical
// package in which the body is compiled. Keep the two separate.
fn calls(
    db: &Connection,
    path: &str,
    id: &str,
    src: &str,
    package: &str,
    body: Node<'_>,
    hidden: &[&str],
) -> Res<()> {
    let mut stack = vec![body];
    let mut masked = hidden.to_vec();
    let mut sites = vec![];
    while let Some(n) = stack.pop() {
        match n.kind() {
            "anonymous_subroutine_expression" | "anonymous_method_expression" => continue,
            "subroutine_declaration_statement" => {
                if let Some(name) = field(n, "name", src) {
                    masked.push(name);
                }
                continue;
            }
            // No package inference across a change of namespace in a body.
            "package_statement" => return Ok(()),
            "function_call_expression" => {
                if let Some(name) = field(n, "function", src) {
                    sites.push((name, n.start_position().row + 1));
                }
            }
            _ => {}
        }
        stack.extend(children(n));
    }
    let mut add = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'perl_apply',?)")?;
    for (name, line) in sites {
        if !masked.contains(&name) {
            add.execute(params![path, id, qualified(package, name), line])?;
        }
    }
    Ok(())
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&ts_parser_perl::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Perl parser stopped")?;
    let root = tree.root_node();
    let valid = !root.has_error();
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
    let mut scopes = vec![(root, Some("main"), Vec::new())];
    let mut loads = vec![];
    let mut custom_path = false;
    let mut include = None;
    while let Some((scope, mut package, mut hidden)) = scopes.pop() {
        for n in children(scope) {
            match n.kind() {
                "package_statement" => {
                    let name = field(n, "name", src);
                    if let Some(body) = children(n).find(|c| c.kind() == "block") {
                        scopes.push((body, name, hidden.clone()));
                    } else {
                        package = name;
                    }
                }
                "use_statement" => {
                    if let Some(module) = field(n, "module", src) {
                        if module == "lib" {
                            // A single literal project-relative directory. It only
                            // applies to later uses. Reject computed paths, parent
                            // traversal, lists and ambiguous changes to @INC.
                            let folder = n
                                .named_child(1)
                                .and_then(|arg| {
                                    let raw = &src[arg.byte_range()];
                                    raw.strip_prefix('\'')?.strip_suffix('\'')
                                })
                                .filter(|dir| {
                                    dir.split('/').all(|part| {
                                        !matches!(part, "" | "." | "..")
                                            && part.bytes().all(|b| {
                                                b.is_ascii_alphanumeric()
                                                    || matches!(b, b'_' | b'-')
                                            })
                                    })
                                });
                            if scope != root
                                || include.is_some()
                                || n.named_child_count() != 2
                                || folder.is_none()
                            {
                                custom_path = true;
                            }
                            include = folder;
                        } else {
                            let name = module.replace("::", "/");
                            loads.push((
                                match include {
                                    Some(dir) => format!("./{dir}/{name}.pm"),
                                    None => format!("{name}.pm"),
                                },
                                n.start_position().row + 1,
                            ));
                        }
                    }
                }
                "subroutine_declaration_statement" => {
                    let Some(name) = field(n, "name", src) else {
                        continue;
                    };
                    if n.child_by_field_name("lexical").is_some() {
                        hidden.push(name);
                        continue;
                    }
                    let (Some(package), Some(body)) = (package, n.child_by_field_name("body"))
                    else {
                        continue;
                    };
                    let q = qualified(package, name);
                    let hash = digest(format!("{path}:{}:{q}", n.start_byte()).as_bytes());
                    let id = format!("function:{}", &hash[..32]);
                    let line = n.start_position().row + 1;
                    put(
                        db,
                        false,
                        path,
                        &id,
                        "function",
                        name.rsplit("::").next().unwrap(),
                        &q,
                        line,
                        n.end_position().row + 1,
                        column(n, src, false),
                        column(n, src, true),
                        src[n.start_byte()..body.start_byte()].trim_end(),
                        false,
                    )?;
                    db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
                        .execute(params![path, file, id, line])?;
                    if valid {
                        calls(db, path, &id, src, package, body, &hidden)?;
                    }
                }
                _ => {}
            }
        }
    }
    if !valid {
        return Ok("Perl syntax tree contains errors; partial results".into());
    }
    if !custom_path {
        let mut add = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'perl_use',?)")?;
        for (target, line) in loads {
            add.execute(params![path, file, target, line])?;
        }
    }
    Ok(String::new())
}
