//! Same-file Rust relations require both the kernel site and the syntax
//! that binds it. No type lookup beyond this file survives an edit.
use super::{params, Connection, HashMap, HashSet, Node, Res, Site};

// Only a zero-argument inherent factory returning Self can establish the
// receiver in this form. A method of a different return class may have
// the same name. The method bodies need not be executed or type checked.
fn inherent_chains<'a>(
    root: Node<'a>,
    src: &'a str,
) -> HashMap<(&'a str, &'a str), Option<(bool, usize)>> {
    let mut methods = HashMap::new();
    for imp in root
        .named_children(&mut root.walk())
        .filter(|n| n.kind() == "impl_item")
    {
        if imp.child_by_field_name("trait").is_some()
            || imp.child_by_field_name("type_parameters").is_some()
        {
            continue;
        }
        let (Some(ty), Some(body)) = (
            imp.child_by_field_name("type"),
            imp.child_by_field_name("body"),
        ) else {
            continue;
        };
        if ty.kind() != "type_identifier" {
            continue;
        }
        for item in body
            .named_children(&mut body.walk())
            .filter(|n| n.kind() == "function_item")
        {
            let (Some(name), Some(args)) = (
                item.child_by_field_name("name"),
                item.child_by_field_name("parameters"),
            ) else {
                continue;
            };
            let signature =
                if args.has_error() || item.child_by_field_name("type_parameters").is_some() {
                    None
                } else if args.named_child_count() == 0
                    && item
                        .child_by_field_name("return_type")
                        .is_some_and(|t| &src[t.byte_range()] == "Self")
                {
                    Some(true)
                } else if args.named_child(0).is_some_and(|p| {
                    p.kind() == "self_parameter" && &src[p.byte_range()] == "&self"
                }) {
                    Some(false)
                } else {
                    None
                };
            methods
                .entry((&src[ty.byte_range()], &src[name.byte_range()]))
                .and_modify(|v| *v = None)
                .or_insert(signature.map(|factory| (factory, item.start_position().row + 1)));
        }
    }
    methods
}

// The kernel records only the last segment of a struct expression.
// Recover the exact two-part path at that site, not a same-named variant
// in another enum. Match arms and destructuring patterns are not creation.
fn record_variant<'a>(
    root: Node<'a>,
    src: &'a str,
    at: tree_sitter::Point,
    name: &str,
) -> Option<&'a str> {
    let owner = root.named_descendant_for_point_range(at, at)?;
    let path = owner.parent()?;
    let expression = path.parent()?;
    if owner.kind() != "identifier"
        || owner.start_position() != at
        || path.kind() != "scoped_type_identifier"
        || path.child_by_field_name("path") != Some(owner)
        || expression.kind() != "struct_expression"
        || expression.child_by_field_name("name") != Some(path)
        || &src[path.child_by_field_name("name")?.byte_range()] != name
    {
        return None;
    }
    // Do not assume a build configuration or expand attributes.
    let mut scope = expression;
    while let Some(parent) = scope.parent() {
        if !super::children::plain(scope)
            || (parent.kind() == "block"
                && parent
                    .named_children(&mut parent.walk())
                    .any(|n| n.kind() == "inner_attribute_item"))
        {
            return None;
        }
        scope = parent;
    }
    let ty = &src[owner.byte_range()];
    visible_local(owner, ty, src, false).then_some(ty)
}

pub(super) fn capture(
    db: &Connection,
    path: &str,
    src: &str,
    root: Node,
    sites: &[Site<'_>],
) -> Res<()> {
    if sites.is_empty() {
        return Ok(());
    }
    let mut defs = HashMap::new();
    let mut variants = HashMap::new();
    let plain_file = !root.has_error()
        && !root
            .named_children(&mut root.walk())
            .any(|n| n.kind() == "inner_attribute_item");
    for item in root.named_children(&mut root.walk()) {
        let kind = match item.kind() {
            "struct_item" => "struct",
            "enum_item" => "enum",
            "function_item" => "function",
            _ => continue,
        };
        let Some(name) = item.child_by_field_name("name") else {
            continue;
        };
        let key = &src[name.byte_range()];
        if kind == "enum" && plain_file && super::children::plain(item) {
            if let Some(body) = item.child_by_field_name("body") {
                for variant in body.named_children(&mut body.walk()) {
                    if variant.kind() == "enum_variant"
                        && super::children::plain(variant)
                        && variant
                            .child_by_field_name("body")
                            .is_some_and(|fields| fields.kind() == "field_declaration_list")
                    {
                        if let Some(id) = variant.child_by_field_name("name") {
                            variants
                                .entry((key, &src[id.byte_range()]))
                                .and_modify(|v| *v = None)
                                .or_insert(Some(variant.start_position().row + 1));
                        }
                    }
                }
            }
        }
        defs.entry(key)
            .and_modify(|v| *v = None)
            .or_insert(Some((kind, item.start_position().row + 1)));
    }
    if defs.is_empty() {
        return Ok(());
    }
    let lines = src.split('\n').collect::<Vec<_>>();
    let mut insert = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(t.id),?6,?7,0 FROM symbols t INDEXED BY sym_q
          WHERE t.path=?1 AND t.q=?3 AND t.kind=?4 AND t.start=?5
          HAVING count(*)=1 AND min(t.id)<>?2",
    )?;
    let mut seen = HashSet::new();
    let mut methods = None;
    for &(owner, site_name, kind, line, col) in sites {
        let name = if kind == "calls" {
            let Some((head, _)) = site_name.split_once("::") else {
                continue;
            };
            head
        } else {
            site_name
        };
        let check_variant = kind == "instantiates" && !variants.is_empty();
        let definition = defs.get(name).copied().flatten();
        if definition.is_none() && !check_variant {
            continue;
        }
        let Some(row) = line.checked_sub(1).map(|v| v as usize) else {
            continue;
        };
        let Some(content) = lines.get(row) else {
            continue;
        };
        let column = if content.is_ascii() {
            col
        } else {
            let mut units = 0;
            let Some((at, _)) = content.char_indices().find(|(_, ch)| {
                let hit = units == col;
                units += ch.len_utf16();
                hit
            }) else {
                continue;
            };
            at
        };
        let at = tree_sitter::Point { row, column };
        if check_variant && column < content.len() {
            if let Some(ty) = record_variant(root, src, at, name) {
                if let (Some(Some(("enum", _))), Some(Some(start))) =
                    (defs.get(ty), variants.get(&(ty, name)))
                {
                    let qualified = format!("{ty}::{name}");
                    insert.execute(params![
                        path,
                        owner,
                        qualified,
                        "enum_member",
                        start,
                        kind,
                        line
                    ])?;
                }
                continue;
            }
        }
        let Some((target, start)) = definition else {
            continue;
        };
        if !content.get(column..).is_some_and(|s| s.starts_with(name)) {
            continue;
        }
        let end = tree_sitter::Point {
            row,
            column: column + name.len(),
        };
        let Some(node) = root.named_descendant_for_point_range(at, end) else {
            continue;
        };
        if node.start_position() != at || node.end_position() != end || node.has_error() {
            continue;
        }
        let Some(parent) = node.parent() else {
            continue;
        };
        if kind == "calls" {
            if target != "struct"
                || parent.kind() != "scoped_identifier"
                || parent.child_by_field_name("path") != Some(node)
            {
                continue;
            }
            let Some(factory) = parent.child_by_field_name("name") else {
                continue;
            };
            let Some(init) = parent
                .parent()
                .filter(|n| n.kind() == "call_expression" && !n.has_error())
            else {
                continue;
            };
            if !init
                .child_by_field_name("arguments")
                .is_some_and(|v| v.named_child_count() == 0)
            {
                continue;
            }
            let Some(field) = init.parent().filter(|n| {
                n.kind() == "field_expression" && n.child_by_field_name("value") == Some(init)
            }) else {
                continue;
            };
            if &src[field.byte_range()] != site_name
                || !field.parent().is_some_and(|n| {
                    n.kind() == "call_expression"
                        && n.child_by_field_name("function") == Some(field)
                        && !n.has_error()
                })
            {
                continue;
            }
            let Some(member) = field.child_by_field_name("field") else {
                continue;
            };
            let key = &src[factory.byte_range()];
            let call = &src[member.byte_range()];
            let table = methods.get_or_insert_with(|| inherent_chains(root, src));
            let (Some(Some((true, f))), Some(Some((false, m)))) =
                (table.get(&(name, key)), table.get(&(name, call)))
            else {
                continue;
            };
            if visible_local(node, name, src, false) {
                for (method, decl) in [(key, f), (call, m)] {
                    insert.execute(params![
                        path,
                        owner,
                        format!("{name}::{method}"),
                        "method",
                        decl,
                        "calls",
                        line
                    ])?;
                }
            }
            continue;
        }
        // A static initializer may be emitted at file scope. Its
        // variable declaration, not the whole file, owns the value.
        if kind == "function_ref"
            && target == "function"
            && parent.kind() == "static_item"
            && parent.child_by_field_name("value") == Some(node)
            && parent.parent() == Some(root)
        {
            if let Some(decl) = parent.child_by_field_name("name") {
                db.prepare_cached("INSERT INTO edges SELECT ?1,min(s.id),min(t.id),'references',?2,0
                 FROM symbols s CROSS JOIN symbols t WHERE s.path=?1 AND s.q=?3 AND s.start=?4 AND s.kind='variable'
                 AND t.path=?1 AND t.q=?5 AND t.start=?6 AND t.kind='function' HAVING count(*)=1")?
                  .execute(params![path,line,&src[decl.byte_range()],parent.start_position().row+1,name,start])?;
            }
            continue;
        }
        let relation = match (kind, target, node.kind()) {
            ("instantiates", "struct", "type_identifier")
                if parent.kind() == "struct_expression"
                    && parent.child_by_field_name("name") == Some(node)
                    && !parent.has_error() =>
            {
                "instantiates"
            }
            ("references", "struct" | "enum", "type_identifier")
                if parent.kind() != "scoped_type_identifier" =>
            {
                "references"
            }
            ("references", "enum", "identifier")
                if parent.kind() == "scoped_identifier"
                    && parent.child_by_field_name("path") == Some(node) =>
            {
                "references"
            }
            ("function_ref", "function", "identifier")
                if matches!(
                    parent.kind(),
                    "arguments"
                        | "assignment_expression"
                        | "field_initializer"
                        | "array_expression"
                        | "let_declaration"
                ) =>
            {
                "references"
            }
            _ => continue,
        };
        if visible_local(node, name, src, target == "function")
            && seen.insert((owner, name, relation, line))
        {
            insert.execute(params![path, owner, name, target, start, relation, line])?;
        }
    }
    Ok(())
}

// Names local to an inline module, an intervening import or another
// binder cannot be resolved from file-level spelling. Reject unfamiliar
// binding contexts instead of following a path through their last segment.
fn visible_local(node: Node, name: &str, src: &str, value: bool) -> bool {
    let mentions = |n: Node| {
        src[n.byte_range()]
            .split(|c: char| !c.is_alphanumeric() && c != '_')
            .any(|v| v == name)
    };
    let mut next = node.parent();
    while let Some(p) = next {
        match p.kind() {
            "mod_item" | "token_tree" | "macro_invocation" | "closure_expression" | "match_arm"
            | "for_expression" | "let_condition" | "if_expression" | "while_expression" => {
                return false
            }
            "function_item" | "impl_item" | "trait_item" | "function_signature_item" => {
                if p.child_by_field_name("type_parameters")
                    .is_some_and(mentions)
                    || (value && p.child_by_field_name("parameters").is_some_and(mentions))
                {
                    return false;
                }
            }
            "block" => {
                for item in p.named_children(&mut p.walk()) {
                    if item.kind() == "use_declaration"
                        && (src[item.byte_range()].contains('*') || mentions(item))
                    {
                        return false;
                    }
                    if matches!(
                        item.kind(),
                        "struct_item"
                            | "enum_item"
                            | "type_item"
                            | "function_item"
                            | "const_item"
                            | "static_item"
                            | "mod_item"
                            | "trait_item"
                            | "union_item"
                    ) && item
                        .child_by_field_name("name")
                        .is_some_and(|k| &src[k.byte_range()] == name)
                    {
                        return false;
                    }
                    if value
                        && item.kind() == "let_declaration"
                        && item.end_byte() <= node.start_byte()
                        && item.child_by_field_name("pattern").is_none_or(mentions)
                    {
                        return false;
                    }
                }
            }
            "source_file" => return true,
            _ => {}
        }
        next = p.parent();
    }
    false
}
