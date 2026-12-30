// JavaScript type evidence: named CommonJS imports/exports, attached JSDoc
// parameters and local const results of a documented this.factory() call.
// No require(), project code or module search outside the manifest.
use crate::*;
use std::collections::HashMap;
use tree_sitter::Node;

fn text<'a>(src: &'a str, n: Node<'_>) -> &'a str {
    &src[n.byte_range()]
}
fn doc<'a>(src: &'a str, n: Node<'_>) -> Option<&'a str> {
    let c = n.prev_named_sibling()?;
    let raw = text(src, c);
    (c.kind() == "comment"
        && raw.starts_with("/**")
        && src[c.end_byte()..n.start_byte()].trim().is_empty())
    .then_some(raw)
}

fn tags(raw: &str) -> impl Iterator<Item = (&str, &str, &str)> {
    raw.lines().filter_map(|line| {
        let line = line
            .trim()
            .trim_start_matches("/**")
            .trim_start_matches('*')
            .trim();
        let (tag, body) = line.split_once('{')?;
        let (ty, tail) = body.split_once('}')?;
        let name = tail
            .split_whitespace()
            .next()
            .unwrap_or("")
            .trim_matches(['[', ']']);
        Some((tag.trim(), ty.trim(), name))
    })
}

fn quoted(s: &str) -> Option<&str> {
    let q = s.chars().next()?;
    let path = s.strip_prefix(q)?.strip_suffix(q)?;
    (matches!(q, '\'' | '"') && path.starts_with('.') && !path.contains([q, '\\'])).then_some(path)
}

type Names<'a> = HashMap<&'a str, Option<(&'a str, &'a str)>>;
fn add<'a>(map: &mut Names<'a>, local: &'a str, file: &'a str, name: &'a str) {
    if resolve::identifier(local) && resolve::identifier(name) {
        map.entry(local)
            .and_modify(|v| *v = None)
            .or_insert(Some((file, name)));
    }
}

fn require<'a>(src: &'a str, stmt: Node<'_>, names: &mut Names<'a>) -> Option<()> {
    if stmt.child(0)?.kind() != "const" {
        return None;
    }
    let binding = stmt.named_child(0)?;
    let object = binding.child_by_field_name("name")?;
    let call = binding.child_by_field_name("value")?;
    if object.kind() != "object_pattern"
        || call.kind() != "call_expression"
        || text(src, call.child_by_field_name("function")?) != "require"
    {
        return None;
    }
    let args = call.child_by_field_name("arguments")?;
    if args.named_child_count() != 1 {
        return None;
    }
    let file = quoted(text(src, args.named_child(0)?))?;
    for child in object.named_children(&mut object.walk()) {
        if child.kind() == "shorthand_property_identifier_pattern" {
            let name = text(src, child);
            add(names, name, file, name);
        }
    }
    Some(())
}

fn method_name<'a>(src: &'a str, n: Node<'_>) -> Option<&'a str> {
    let name = text(src, n.child_by_field_name("name")?);
    resolve::identifier(name).then_some(name)
}

fn factory_type<'a>(
    src: &'a str,
    n: Node<'_>,
    returns: &HashMap<&str, Option<&'a str>>,
) -> Option<&'a str> {
    let call = n.child_by_field_name("value")?;
    if call.kind() != "call_expression" {
        return None;
    }
    let callee = text(src, call.child_by_field_name("function")?);
    returns
        .get(callee.strip_prefix("this.")?)
        .copied()
        .flatten()
}

fn words(raw: &str) -> impl Iterator<Item = &str> {
    raw.split(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '$'))
        .filter(|s| !s.is_empty())
}

fn capture_body(
    db: &Connection,
    path: &str,
    src: &str,
    owner: Node<'_>,
    types: &Names<'_>,
    imports: &Names<'_>,
    returns: &HashMap<&str, Option<&str>>,
) -> Res<()> {
    let Some(body) = owner.child_by_field_name("body") else {
        return Ok(());
    };
    let mut bindings = HashMap::new();
    let mut blocked = HashSet::new();
    let mut params = HashSet::new();
    if let Some(args) = owner.child_by_field_name("parameters") {
        for arg in args.named_children(&mut args.walk()) {
            if arg.kind() == "identifier" {
                params.insert(text(src, arg));
            }
            blocked.extend(words(text(src, arg)).filter(|n| imports.contains_key(n)));
        }
    }
    for (tag, ty, key) in tags(doc(src, owner).unwrap_or("")) {
        if tag == "@param" && params.contains(key) && resolve::identifier(ty) {
            if bindings.insert(key, (ty, body.start_byte())).is_some() {
                blocked.insert(key);
            }
        }
    }
    for stmt in body.named_children(&mut body.walk()) {
        if stmt.kind() != "lexical_declaration"
            || !stmt.child(0).is_some_and(|tok| tok.kind() == "const")
        {
            continue;
        }
        for n in stmt.named_children(&mut stmt.walk()) {
            if let (Some(key), Some(ty)) = (method_name(src, n), factory_type(src, n, returns)) {
                if bindings.insert(key, (ty, n.end_byte())).is_some() {
                    blocked.insert(key);
                }
            }
        }
    }
    if bindings.is_empty() && imports.is_empty() {
        return Ok(());
    }
    // Reassignments and local declarations block a name for the body.
    // Nested parameters shadow only within their own lexical range.
    let mut shadows: HashMap<&str, Vec<std::ops::Range<usize>>> = HashMap::new();
    let mut calls = Vec::new();
    let mut stack = vec![body];
    while let Some(n) = stack.pop() {
        match n.kind() {
            "variable_declarator" => {
                if let Some(lhs) = n.child_by_field_name("name") {
                    if !bindings
                        .get(text(src, lhs))
                        .is_some_and(|(_, end)| *end == n.end_byte())
                    {
                        blocked.extend(words(text(src, lhs)));
                    }
                }
            }
            "assignment_expression"
            | "augmented_assignment_expression"
            | "update_expression"
            | "for_in_statement" => {
                if let Some(lhs) = n
                    .child_by_field_name("left")
                    .or_else(|| n.child_by_field_name("argument"))
                {
                    if !matches!(lhs.kind(), "member_expression" | "subscript_expression") {
                        blocked.extend(words(text(src, lhs)));
                    }
                }
            }
            "arrow_function"
            | "function_expression"
            | "function_declaration"
            | "class_declaration"
            | "catch_clause"
            | "method_definition" => {
                if let Some(name) = n.child_by_field_name("name") {
                    blocked.extend(words(text(src, name)));
                }
                for field in ["parameter", "parameters"] {
                    if let Some(arg) = n.child_by_field_name(field) {
                        for name in words(text(src, arg)) {
                            shadows.entry(name).or_default().push(n.byte_range());
                        }
                    }
                }
            }
            "call_expression" => {
                if let Some(callee) = n.child_by_field_name("function") {
                    calls.push(callee);
                }
            }
            _ => {}
        }
        stack.extend(n.named_children(&mut n.walk()));
    }
    let mut save = db.prepare_cached(
        "INSERT INTO refs SELECT path,src,?4,'js_target',line FROM refs
         WHERE path=?1 AND line=?2 AND name=?3 AND kind IN ('calls','callback_calls')
         GROUP BY path,line HAVING count(*)=1",
    )?;
    for node in calls {
        let raw = text(src, node);
        let (binding, member, origin) = if let Some((recv, member)) = raw.split_once('.') {
            if !resolve::identifier(member) {
                continue;
            }
            let Some((ty, end)) = bindings.get(recv) else {
                continue;
            };
            if node.start_byte() < *end {
                continue;
            }
            (recv, member, types.get(*ty))
        } else {
            (raw, "", imports.get(raw))
        };
        if blocked.contains(binding)
            || shadows
                .get(binding)
                .is_some_and(|ranges| ranges.iter().any(|r| r.contains(&node.start_byte())))
        {
            continue;
        }
        let Some(Some((module, class))) = origin else {
            continue;
        };
        let evidence = json!([module, class, member, raw]).to_string();
        save.execute(params![path, node.start_position().row + 1, raw, evidence])?;
    }
    Ok(())
}

pub fn capture(db: &Connection, path: &str, src: &str) -> Res<()> {
    if !src.contains("@param") && !src.contains("exports.") && !src.contains("require(") {
        return Ok(());
    }
    let mut parser = tree_sitter::Parser::new();
    parser
        .set_language(&codegraph_kernel::grammar_for("javascript").ok_or("missing JS grammar")?)?;
    let tree = parser
        .parse(src, None)
        .ok_or("JS evidence parser stopped")?;
    let root = tree.root_node();
    if root.has_error() {
        return Ok(());
    }
    let mut types = Names::new();
    let mut imports = Names::new();
    let mut objects = Vec::new();
    let mut functions = Vec::new();
    let mut exports = HashMap::new();
    for n in root.named_children(&mut root.walk()) {
        match n.kind() {
            "class_declaration" => {
                if let Some(name) = method_name(src, n) {
                    add(&mut types, name, "", name);
                }
                if let Some(body) = n.child_by_field_name("body") {
                    objects.push(body);
                }
            }
            "function_declaration" => functions.push(n),
            "comment" if text(src, n).starts_with("/**") => {
                for (tag, ty, local) in tags(text(src, n)) {
                    if tag != "@typedef" {
                        continue;
                    }
                    if let Some((value, name)) =
                        ty.strip_prefix("import(").and_then(|v| v.split_once(")."))
                    {
                        if let Some(file) = quoted(value) {
                            add(&mut types, local, file, name);
                        }
                    }
                }
            }
            "lexical_declaration" => {
                require(src, n, &mut imports);
            }
            "expression_statement" => {
                let Some(assign) = n
                    .named_child(0)
                    .filter(|e| e.kind() == "assignment_expression")
                else {
                    continue;
                };
                let (Some(left), Some(right)) = (
                    assign.child_by_field_name("left"),
                    assign.child_by_field_name("right"),
                ) else {
                    continue;
                };
                let lhs = text(src, left);
                if lhs == "module.exports" || lhs == "exports" {
                    return Ok(());
                }
                let Some(key) = lhs.strip_prefix("exports.") else {
                    continue;
                };
                let valid = right.kind() == "identifier" && key == text(src, right);
                exports
                    .entry(key)
                    .and_modify(|v| *v = false)
                    .or_insert(valid);
            }
            _ => {}
        }
    }
    for (key, valid) in exports {
        if valid {
            db.prepare_cached("INSERT INTO refs SELECT path,id,name,'js_export',start FROM symbols
                WHERE path=? AND name=? AND q=name AND kind IN ('class','function') GROUP BY path HAVING count(*)=1")?.execute(params![path,key])?;
        }
    }
    for (key, value) in &imports {
        types.entry(key).and_modify(|v| *v = None).or_insert(*value);
    }
    for body in objects {
        let mut returns = HashMap::new();
        let methods: Vec<_> = body
            .named_children(&mut body.walk())
            .filter(|n| n.kind() == "method_definition")
            .collect();
        for method in &methods {
            let Some(key) = method_name(src, *method) else {
                continue;
            };
            let mut tags = tags(doc(src, *method).unwrap_or(""))
                .filter(|(tag, _, _)| matches!(*tag, "@return" | "@returns"));
            let value = tags
                .next()
                .and_then(|(_, ty, _)| {
                    let ty = ty.strip_suffix("| undefined").unwrap_or(ty).trim();
                    resolve::identifier(ty).then_some(ty)
                })
                .filter(|_| tags.next().is_none());
            returns
                .entry(key)
                .and_modify(|v| *v = None)
                .or_insert(value);
        }
        for method in methods {
            capture_body(db, path, src, method, &types, &imports, &returns)?;
        }
    }
    for n in functions {
        capture_body(db, path, src, n, &types, &imports, &HashMap::new())?;
    }
    Ok(())
}

pub fn link(db: &Connection, files: &HashSet<&str>) -> Res<()> {
    let mut stmt =
        db.prepare_cached("SELECT path,src,name,line FROM refs WHERE kind='js_target'")?;
    let mut rows = stmt.query([])?;
    let mut insert=db.prepare_cached(
       "INSERT INTO edges SELECT ?1,?2,min(dest.id),min(r.kind),?3,1
        FROM symbols owner JOIN symbols dest ON dest.path=owner.path AND
        ((?6='' AND owner.kind='function' AND dest.id=owner.id) OR
         (?6!='' AND owner.kind='class' AND dest.q=owner.q||'::'||?6 AND dest.kind='method'))
        JOIN refs r ON r.src=?2 AND r.path=?1 AND r.line=?3 AND r.name=?7 AND r.kind IN ('calls','callback_calls')
        WHERE owner.path=?4 AND owner.q=?5 AND owner.name=?5
        AND NOT EXISTS (SELECT 1 FROM static_members WHERE id=dest.id)
        AND (?8 OR EXISTS (SELECT 1 FROM refs ex WHERE ex.path=?4 AND ex.src=owner.id AND ex.kind='js_export'))
        HAVING count(*)=1")?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let [file, class, member, raw]: [String; 4] =
            serde_json::from_str(row.get_ref(2)?.as_str()?)?;
        let target = if file.is_empty() {
            path
        } else {
            let Some(file) = modules::target(files, path, &file) else {
                continue;
            };
            file
        };
        insert.execute(params![
            path,
            row.get_ref(1)?.as_str()?,
            row.get::<_, i64>(3)?,
            target,
            class,
            member,
            raw,
            file.is_empty()
        ])?;
    }
    Ok(())
}
