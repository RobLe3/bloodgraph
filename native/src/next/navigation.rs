// Collect syntactic destinations per changed file. A later pass binds them
// against the complete route table, including pages added by another edit.
use crate::*;
use std::collections::HashMap;
use tree_sitter::Node;

fn text<'a>(src: &'a str, n: Node<'_>) -> &'a str {
    &src[n.byte_range()]
}

fn literal(src: &str, n: Node<'_>) -> Option<String> {
    let raw = text(src, n);
    if raw.len() < 2 || raw.len() > 4096 || raw.contains(['\\', '\x1f']) {
        return None;
    }
    let body = raw.get(1..raw.len() - 1)?;
    match n.kind() {
        "string" => Some(body.to_owned()),
        "template_string" => {
            let mut out = String::new();
            for part in n.named_children(&mut n.walk()) {
                match part.kind() {
                    "string_fragment" => out.push_str(text(src, part)),
                    // A hole is a dynamic segment, never an exact path.
                    "template_substitution" => out.push('\x1f'),
                    _ => return None,
                }
            }
            Some(out)
        }
        _ => None,
    }
}

fn href(src: &str, mut n: Node<'_>) -> Option<String> {
    if n.kind() == "jsx_expression" {
        n = n.named_child(0)?;
    }
    if n.kind() == "object" {
        let mut path = None;
        for pair in n.named_children(&mut n.walk()) {
            if pair.kind() != "pair" {
                return None;
            }
            let key = pair.child_by_field_name("key")?;
            match text(src, key).trim_matches(['\'', '"']) {
                "pathname" if path.is_none() => path = pair.child_by_field_name("value"),
                "query" | "hash" | "search" => {}
                _ => return None,
            }
        }
        n = path?;
    }
    let raw = literal(src, n)?;
    let path = raw.split(['?', '#']).next()?;
    if !path.starts_with('/')
        || path.starts_with("//")
        || path.contains(['{', '}'])
        || path
            .split('/')
            .any(|s| s.contains('\x1f') && s != "\x1f" || matches!(s, "." | ".."))
    {
        return None;
    }
    Some(
        if path == "/" {
            path
        } else {
            path.trim_end_matches('/')
        }
        .to_owned(),
    )
}

fn attribute(src: &str, n: Node<'_>) -> Option<String> {
    let parent = n.parent()?;
    let tag = parent.child_by_field_name("name")?;
    if !matches!(text(src, tag), "Link" | "NextLink" | "a")
        || text(src, n.named_child(0)?) != "href"
    {
        return None;
    }
    // A spread or a second href may override the captured attribute.
    for attr in parent.named_children(&mut parent.walk()) {
        if attr.kind() == "jsx_expression"
            || (attr != n
                && attr.kind() == "jsx_attribute"
                && attr
                    .named_child(0)
                    .is_some_and(|key| text(src, key) == "href"))
        {
            return None;
        }
    }
    href(src, n.named_child(1)?)
}

#[derive(Default)]
struct Imports<'a> {
    hooks: HashSet<&'a str>,
    redirects: HashSet<&'a str>,
}

impl<'a> Imports<'a> {
    fn read(src: &'a str, root: Node<'_>) -> Self {
        let mut result = Self::default();
        for stmt in root
            .named_children(&mut root.walk())
            .filter(|n| n.kind() == "import_statement")
        {
            let Some(module) = stmt
                .child_by_field_name("source")
                .and_then(|n| literal(src, n))
            else {
                continue;
            };
            if !matches!(module.as_str(), "next/navigation" | "next/router")
                || stmt.children(&mut stmt.walk()).any(|n| n.kind() == "type")
            {
                continue;
            }
            let Some(clause) = stmt.named_child(0) else {
                continue;
            };
            for list in clause
                .named_children(&mut clause.walk())
                .filter(|n| n.kind() == "named_imports")
            {
                for spec in list.named_children(&mut list.walk()) {
                    let Some(name) = spec.child_by_field_name("name") else {
                        continue;
                    };
                    if spec.children(&mut spec.walk()).any(|n| n.kind() == "type") {
                        continue;
                    }
                    let local = text(src, spec.child_by_field_name("alias").unwrap_or(name));
                    match text(src, name) {
                        "useRouter" => {
                            result.hooks.insert(local);
                        }
                        "redirect" | "permanentRedirect" if module == "next/navigation" => {
                            result.redirects.insert(local);
                        }
                        _ => {}
                    }
                }
            }
        }
        result
    }
}

fn scope(n: Node<'_>) -> bool {
    matches!(
        n.kind(),
        "function_declaration"
            | "function_expression"
            | "arrow_function"
            | "generator_function_declaration"
            | "generator_function"
            | "method_definition"
    )
}

// Only follow a local const initialized by an imported useRouter hook.
// Refuse potentially shadowed names rather than guessing which binding won.
fn router<'a>(src: &'a str, decl: Node<'_>, imports: &Imports<'_>) -> Option<&'a str> {
    if decl.kind() != "variable_declarator" || decl.parent()?.child(0)?.kind() != "const" {
        return None;
    }
    let call = decl.child_by_field_name("value")?;
    let hook = call.child_by_field_name("function")?;
    if call.kind() != "call_expression" || !imports.hooks.contains(text(src, hook)) {
        return None;
    }
    let name = decl.child_by_field_name("name")?;
    (name.kind() == "identifier").then(|| text(src, name))
}

// Cache a block's bindings once even when a menu has many links.
// A value of None is a shadow, not a reason to search an outer scope.
type Bindings<'a> = HashMap<&'a str, Option<usize>>;

fn bindings<'a>(src: &'a str, block: Node<'_>, imports: &Imports<'_>) -> Bindings<'a> {
    let mut names = HashMap::new();
    let mut declare = |decl: Node<'_>| {
        let Some(binding) = decl.child_by_field_name("name") else {
            return;
        };
        let name = text(src, binding);
        if binding.kind() == "identifier" {
            let router_end = router(src, decl, imports).map(|_| decl.end_byte());
            names
                .entry(name)
                .and_modify(|v| *v = None)
                .or_insert(router_end);
        } else {
            for part in name.split(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '$')) {
                names.insert(part, None);
            }
        }
    };
    for stmt in block.named_children(&mut block.walk()) {
        match stmt.kind() {
            "lexical_declaration" | "variable_declaration" => {
                for decl in stmt.named_children(&mut stmt.walk()) {
                    declare(decl)
                }
            }
            "function_declaration" | "class_declaration" => declare(stmt),
            _ => {}
        }
    }
    names
}

fn call<'a>(
    src: &'a str,
    n: Node<'_>,
    imports: &Imports<'_>,
    cache: &mut HashMap<usize, Bindings<'a>>,
) -> Option<String> {
    let f = n.child_by_field_name("function")?;
    let member = f.kind() == "member_expression";
    let name = if member {
        let method = text(src, f.child_by_field_name("property")?);
        if imports.hooks.is_empty() || !matches!(method, "push" | "replace" | "prefetch") {
            return None;
        }
        text(src, f.child_by_field_name("object")?)
    } else {
        let key = text(src, f);
        if !imports.redirects.contains(key) {
            return None;
        }
        key
    };
    let mut parent = n;
    let mut found = false;
    while let Some(scope_node) = parent.parent() {
        if scope_node.kind() == "statement_block" {
            let names = cache
                .entry(scope_node.id())
                .or_insert_with(|| bindings(src, scope_node, imports));
            if member && imports.hooks.iter().any(|hook| names.contains_key(hook)) {
                return None;
            }
            if let Some(binding) = names.get(name) {
                if !member || found || (*binding)? > n.start_byte() {
                    return None;
                }
                found = true;
            }
        }
        if scope(scope_node) {
            if let Some(params) = scope_node
                .child_by_field_name("parameters")
                .or_else(|| scope_node.child_by_field_name("parameter"))
            {
                let mut names = text(src, params)
                    .split(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '$'));
                if names.any(|x| x == name || (member && imports.hooks.contains(x))) {
                    return None;
                }
            }
        }
        if matches!(
            scope_node.kind(),
            "catch_clause" | "for_in_statement" | "for_statement"
        ) {
            return None;
        }
        parent = scope_node;
    }
    if member && !found {
        return None;
    }
    href(src, n.child_by_field_name("arguments")?.named_child(0)?)
}

pub(super) fn capture(db: &Connection, file: &str, lang: &str, src: &str) -> Res<()> {
    if !src.contains("href") && !src.contains("next/navigation") && !src.contains("next/router") {
        return Ok(());
    }
    let mut parser = tree_sitter::Parser::new();
    parser
        .set_language(&codegraph_kernel::grammar_for(lang).ok_or("missing navigation grammar")?)?;
    let tree = parser.parse(src, None).ok_or("route parser stopped")?;
    let root = tree.root_node();
    if root.has_error() {
        return Ok(());
    }
    let imports = Imports::read(src, root);
    // One indexed file scan, not one scan per function. Anonymous or
    // ambiguous owner positions intentionally have no declaration ID.
    let mut locate = db.prepare_cached(
        "SELECT start,col,min(id) FROM symbols WHERE path=? AND kind IN ('function','method')
         GROUP BY start,col HAVING count(*)=1",
    )?;
    let owners = locate
        .query_map([file], |r| {
            Ok((
                (r.get::<_, usize>(0)?, r.get::<_, usize>(1)?),
                r.get::<_, String>(2)?,
            ))
        })?
        .collect::<Result<HashMap<_, _>, _>>()?;
    let mut save = db.prepare_cached("INSERT INTO refs VALUES(?1,?2,?3,'next_href',?4)")?;
    let mut cache = HashMap::new();
    let mut stack = vec![(root, None)];
    // The DFS visits declarations in source order. Count each UTF-16
    // prefix once, including on long lines with many inline callbacks.
    let (mut row, mut byte, mut column) = (0, 0, 0);
    while let Some((n, mut owner)) = stack.pop() {
        let pos = n.start_position();
        if scope(n) {
            // A nested callback without its own symbol must not navigate
            // on behalf of the containing component.
            if pos.row != row {
                row = pos.row;
                byte = n.start_byte() - pos.column;
                column = 0;
            }
            column += src[byte..n.start_byte()].encode_utf16().count();
            byte = n.start_byte();
            owner = owners.get(&(pos.row + 1, column));
        }
        if let Some(id) = owner {
            let dest = match n.kind() {
                "jsx_attribute" => attribute(src, n),
                "call_expression" => call(src, n, &imports, &mut cache),
                _ => None,
            };
            if let Some(href) = dest {
                save.execute(params![file, id, href, pos.row + 1])?;
            }
        }
        let start = stack.len();
        stack.extend(n.named_children(&mut n.walk()).map(|child| (child, owner)));
        stack[start..].reverse();
    }
    Ok(())
}
