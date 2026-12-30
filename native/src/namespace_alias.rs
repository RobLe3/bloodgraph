// Look for TypeScript's optional runtime handle to a local namespace.
// A type annotation alone is not evidence that the object was assigned.
use crate::*;
use std::collections::HashMap;
use tree_sitter::Node;

fn text<'a>(src: &'a str, node: Node<'_>) -> &'a str {
    &src[node.byte_range()]
}

fn local_name(annotation: &str) -> Option<&str> {
    let query = annotation.trim_start_matches(':').trim();
    let ty = if let Some((ty, nullable)) = query.split_once('|') {
        if !matches!(nullable.trim(), "undefined" | "null") {
            return None;
        }
        ty
    } else {
        query
    };
    let mut parts = ty.split_whitespace();
    if parts.next()? != "typeof" {
        return None;
    }
    let name = parts.next()?;
    (resolve::identifier(name) && parts.next().is_none()).then_some(name)
}

// Accumulate all candidates in one pass rather than walking a file once
// per annotation. Reject shadowed bindings even in a different block.
#[derive(Default)]
struct Evidence<'a> {
    bindings: HashMap<&'a str, usize>,
    writes: HashMap<&'a str, &'a str>,
    blocked: HashSet<&'a str>,
}

impl<'a> Evidence<'a> {
    fn block(&mut self, pattern: &'a str) {
        self.blocked.extend(
            pattern
                .split(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '$'))
                .filter(|part| !part.is_empty()),
        );
    }

    fn write(&mut self, src: &'a str, name: &'a str, value: Node<'_>) {
        let raw = text(src, value);
        if matches!(raw, "undefined" | "null") {
            return;
        }
        if value.kind() != "identifier"
            || self
                .writes
                .insert(name, raw)
                .is_some_and(|prior| prior != raw)
        {
            self.blocked.insert(name);
        }
    }

    fn scan(src: &'a str, root: Node<'_>) -> Self {
        let mut result = Self::default();
        let mut stack = vec![root];
        while let Some(n) = stack.pop() {
            match n.kind() {
                "assignment_expression" | "augmented_assignment_expression" => {
                    if let Some(lhs) = n.child_by_field_name("left") {
                        let name = text(src, lhs);
                        if n.kind() == "assignment_expression" && lhs.kind() == "identifier" {
                            if let Some(v) = n.child_by_field_name("right") {
                                result.write(src, name, v)
                            }
                        } else if !matches!(
                            lhs.kind(),
                            "member_expression" | "subscript_expression"
                        ) {
                            result.block(name);
                        }
                    }
                }
                "update_expression" => result.block(text(src, n)),
                "variable_declarator"
                | "function_declaration"
                | "class_declaration"
                | "function_expression"
                | "generator_function_declaration"
                | "generator_function"
                | "required_parameter"
                | "optional_parameter"
                | "catch_clause"
                | "for_in_statement"
                | "arrow_function" => {
                    if let Some(binding) = ["name", "pattern", "parameter", "left"]
                        .iter()
                        .find_map(|field| n.child_by_field_name(field))
                    {
                        let name = text(src, binding);
                        if n.kind() == "variable_declarator" && binding.kind() == "identifier" {
                            *result.bindings.entry(name).or_default() += 1;
                            if let Some(v) = n.child_by_field_name("value") {
                                result.write(src, name, v)
                            }
                        } else {
                            result.block(name);
                        }
                    }
                }
                _ => {}
            }
            stack.extend(n.named_children(&mut n.walk()));
        }
        result
    }

    fn matches(&self, alias: &str, target: &str) -> bool {
        !self.blocked.contains(alias)
            && !self.blocked.contains(target)
            && self.bindings.get(alias) == Some(&1)
            && !self.bindings.contains_key(target)
            && self.writes.get(alias) == Some(&target)
            && !self.writes.contains_key(target)
    }
}

pub fn capture(db: &Connection, path: &str, lang: &str, src: &str) -> Res<()> {
    if !src.contains("namespace") || !src.contains("typeof") {
        return Ok(());
    }
    // Two common words do not justify another parse. The insert below
    // requires an actual top-level namespace and a typeof annotation
    // naming that namespace. Reject impossible files before building a tree.
    let names = db
        .prepare_cached("SELECT name FROM symbols WHERE path=? AND kind='namespace' AND q=name")?
        .query_map([path], |r| r.get::<_, String>(0))?
        .collect::<Result<HashSet<_>, _>>()?;
    if names.is_empty()
        || !src.match_indices("typeof").any(|(i, keyword)| {
            let rest = src[i + keyword.len()..].trim_start();
            let token = rest
                .split(|c: char| !c.is_alphanumeric() && c != '_')
                .next()
                .unwrap_or("");
            names.contains(token)
        })
    {
        return Ok(());
    }
    let mut parser = tree_sitter::Parser::new();
    parser
        .set_language(&codegraph_kernel::grammar_for(lang).ok_or("missing TypeScript grammar")?)?;
    let tree = parser.parse(src, None).ok_or("namespace parser stopped")?;
    let root = tree.root_node();
    if root.has_error() {
        return Ok(());
    }
    let mut evidence = None;
    let mut insert=db.prepare_cached(
        "INSERT INTO refs SELECT ?1,min(id),?3,'namespace_value',?4 FROM symbols
         WHERE path=?1 AND name=?2 AND q=name AND kind IN ('constant','variable')
         HAVING count(*)=1 AND (SELECT count(*) FROM symbols WHERE path=?1 AND q=?3 AND name=q AND kind='namespace')=1")?;
    for child in root.named_children(&mut root.walk()) {
        let stmt = child.child_by_field_name("declaration").unwrap_or(child);
        if stmt.kind() != "lexical_declaration" {
            continue;
        }
        for decl in stmt.named_children(&mut stmt.walk()) {
            let Some(name) = decl
                .child_by_field_name("name")
                .filter(|x| x.kind() == "identifier")
            else {
                continue;
            };
            let Some(target) = decl
                .child_by_field_name("type")
                .and_then(|ty| local_name(text(src, ty)))
            else {
                continue;
            };
            let alias = text(src, name);
            if evidence
                .get_or_insert_with(|| Evidence::scan(src, root))
                .matches(alias, target)
            {
                insert.execute(params![path, alias, target, decl.start_position().row + 1])?;
            }
        }
    }
    Ok(())
}
