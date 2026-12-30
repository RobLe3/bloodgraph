// Same-file facts: both declarations and the call are in the same parser
// input, so normal file replacement invalidates the entire proof.
use crate::*;
use std::collections::HashMap;
use tree_sitter::Node;

pub fn capture(db: &Connection, path: &str, lang: &str, src: &str) -> Res<()> {
    // Reparse only a file with relevant calls, not every indexed file.
    let probe = if lang == "java" {
        "SELECT EXISTS(SELECT 1 FROM symbols WHERE path=? AND kind='method' GROUP BY q HAVING count(*)>1)"
    } else {
        "SELECT EXISTS(SELECT 1 FROM refs WHERE path=? AND kind='calls' AND instr(name,'.')>0)"
    };
    if !db.query_row(probe, [path], |r| r.get::<_, bool>(0))? {
        return Ok(());
    }
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&codegraph_kernel::grammar_for(lang).ok_or("missing dispatch grammar")?)?;
    let tree = parser.parse(src, None).ok_or("dispatch parser stopped")?;
    let root = tree.root_node();
    if root.has_error() {
        return Ok(());
    }
    for item in root.named_children(&mut root.walk()) {
        match item.kind() {
            "class_declaration" if lang == "java" => java(db, path, src, item)?,
            "function_declaration" if lang == "go" => go(db, path, src, item)?,
            _ => (),
        }
    }
    Ok(())
}

fn go(db: &Connection, path: &str, src: &str, func: Node) -> Res<()> {
    if func.child_by_field_name("type_parameters").is_some() {
        return Ok(());
    }
    let text = |n: Node| &src[n.byte_range()];
    let (Some(name), Some(args), Some(body)) = (
        func.child_by_field_name("name"),
        func.child_by_field_name("parameters"),
        func.child_by_field_name("body"),
    ) else {
        return Ok(());
    };
    let mut types = HashMap::new();
    for arg in args.named_children(&mut args.walk()) {
        let Some(mut ty) = arg.child_by_field_name("type") else {
            continue;
        };
        if ty.kind() == "pointer_type" {
            let Some(inner) = ty.named_child(0) else {
                continue;
            };
            ty = inner;
        }
        if ty.kind() != "type_identifier" {
            continue;
        }
        for key in arg.children_by_field_name("name", &mut arg.walk()) {
            if key.kind() == "identifier" {
                types.insert(text(key), text(ty));
            }
        }
    }
    if types.is_empty() {
        return Ok(());
    }
    let mut link=db.prepare_cached(
        "INSERT INTO edges
         SELECT ?1,min(a.id),min(t.id),'calls',?5,0
         FROM symbols a CROSS JOIN symbols t INDEXED BY sym_q
           ON t.path=a.path AND t.q=?3||'::'||?4 AND t.kind='method'
         WHERE a.path=?1 AND a.q=?2 AND a.kind='function'
           AND (SELECT count(*) FROM symbols s WHERE s.path=?1 AND s.q=?3 AND s.kind='struct')=1
           AND EXISTS(SELECT 1 FROM refs r WHERE r.path=?1 AND r.src=a.id AND r.line=?5 AND r.name=?6 AND r.kind='calls')
         HAVING count(*)=1"
    )?;
    let mut stack = vec![body];
    while let Some(node) = stack.pop() {
        // Nested lexical scopes can shadow the parameter. Top-level
        // short redeclarations in the same scope retain its static type.
        match node.kind() {
            "block" if node.id() != body.id() => continue,
            "func_literal"
            | "if_statement"
            | "for_statement"
            | "expression_switch_statement"
            | "type_switch_statement"
            | "select_statement" => continue,
            "call_expression" => {
                if let Some(f) = node
                    .child_by_field_name("function")
                    .filter(|n| n.kind() == "selector_expression")
                {
                    if let (Some(x), Some(method)) = (
                        f.child_by_field_name("operand"),
                        f.child_by_field_name("field"),
                    ) {
                        if let Some(ty) = types.get(text(x)) {
                            link.execute(params![
                                path,
                                text(name),
                                ty,
                                text(method),
                                f.start_position().row + 1,
                                text(f)
                            ])?;
                        }
                    }
                }
            }
            _ => (),
        }
        stack.extend(node.named_children(&mut node.walk()));
    }
    Ok(())
}

// Only exact fixed-arity literal conversions. No boxing, widening,
// type inference, varargs, null or declaration-order tie breaking.
fn java_args(args: Node, src: &str, formal: bool) -> Option<Vec<&'static str>> {
    let mut types = Vec::new();
    for n in args.named_children(&mut args.walk()) {
        let kind = if formal {
            if n.kind() != "formal_parameter" || n.child_by_field_name("dimensions").is_some() {
                return None;
            }
            let ty = n.child_by_field_name("type")?;
            match &src[ty.byte_range()] {
                "int" => "int",
                "long" => "long",
                "float" => "float",
                "double" => "double",
                "char" => "char",
                "boolean" => "boolean",
                "String" | "java.lang.String" => "String",
                _ => return None,
            }
        } else {
            let raw = &src[n.byte_range()];
            match n.kind() {
                "decimal_integer_literal"
                | "hex_integer_literal"
                | "binary_integer_literal"
                | "octal_integer_literal" => {
                    if raw.ends_with(['l', 'L']) {
                        "long"
                    } else {
                        "int"
                    }
                }
                "decimal_floating_point_literal" | "hex_floating_point_literal" => {
                    if raw.ends_with(['f', 'F']) {
                        "float"
                    } else {
                        "double"
                    }
                }
                "character_literal" => "char",
                "true" | "false" => "boolean",
                "string_literal" => "String",
                _ => return None,
            }
        };
        types.push(kind)
    }
    (!types.is_empty()).then_some(types)
}

fn java(db: &Connection, path: &str, src: &str, class: Node) -> Res<()> {
    let Some(body) = class.child_by_field_name("body") else {
        return Ok(());
    };
    let text = |n: Node| &src[n.byte_range()];
    let mut groups = HashMap::<_, Vec<_>>::new();
    let mut methods = Vec::new();
    for method in body
        .named_children(&mut body.walk())
        .filter(|m| m.kind() == "method_declaration")
    {
        let (Some(name), Some(params)) = (
            method.child_by_field_name("name"),
            method.child_by_field_name("parameters"),
        ) else {
            continue;
        };
        groups.entry(text(name)).or_default().push((
            java_args(params, src, true),
            method.start_position().row + 1,
        ));
        methods.push((text(name), method));
    }
    groups.retain(|_, g| g.len() > 1);
    if groups.is_empty() {
        return Ok(());
    }
    let mut link=db.prepare_cached(
        "INSERT INTO edges SELECT ?1,min(a.id),min(t.id),'calls',?6,0
         FROM symbols a CROSS JOIN symbols t INDEXED BY sym_q
           ON t.path=a.path AND t.q=substr(a.q,1,length(a.q)-length(a.name))||?4
         WHERE a.path=?1 AND a.name=?2 AND a.start=?3 AND a.kind='method'
           AND t.kind='method' AND t.start=?5
           AND EXISTS(SELECT 1 FROM refs r WHERE r.path=?1 AND r.src=a.id AND r.line=?6 AND r.name=?4 AND r.kind='owner_call')
         HAVING count(*)=1"
    )?;
    let custom_string = src.contains("class String")
        || src.contains("interface String")
        || src.contains(".String;");
    for (caller, method) in methods {
        let Some(block) = method.child_by_field_name("body") else {
            continue;
        };
        let mut stack = vec![block];
        while let Some(node) = stack.pop() {
            if matches!(
                node.kind(),
                "class_body" | "class_declaration" | "record_declaration" | "lambda_expression"
            ) {
                continue;
            }
            stack.extend(node.named_children(&mut node.walk()));
            if node.kind() != "method_invocation"
                || node
                    .child_by_field_name("object")
                    .is_some_and(|o| o.kind() != "this")
            {
                continue;
            }
            let (Some(key), Some(args)) = (
                node.child_by_field_name("name"),
                node.child_by_field_name("arguments"),
            ) else {
                continue;
            };
            let Some(options) = groups.get(text(key)) else {
                continue;
            };
            let Some(actual) = java_args(args, src, false) else {
                continue;
            };
            if custom_string && actual.contains(&"String") {
                continue;
            }
            let mut matching = options
                .iter()
                .filter(|(formal, _)| formal.as_ref() == Some(&actual));
            let Some((_, target)) = matching.next() else {
                continue;
            };
            if matching.next().is_none() {
                link.execute(params![
                    path,
                    caller,
                    method.start_position().row + 1,
                    text(key),
                    target,
                    node.start_position().row + 1
                ])?;
            }
        }
    }
    Ok(())
}
