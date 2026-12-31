// Included inside the pinned Ruby walker. A false heredoc can swallow
// every closing end and leave no method node in the original ERROR tree.
// Try one width-preserving reparse. Require proof for ALL substitutions.
fn bg_recover_appends(parser: &mut Parser, source: &str) -> Result<Option<Tree>, String> {
    let mut sites = Vec::new();
    for (i, caps) in quoted_append_pattern().captures_iter(source).enumerate() {
        if i >= RUBY_QUOTED_APPEND_RETRIES || crate::parse_budget::deadline_reached() {
            return Ok(None);
        }
        let receiver = caps.get(1).unwrap();
        let start = receiver.start();
        // A first mention cannot be a previously assigned local. Leave a
        // real command heredoc intact. A mention alone never proves a shift.
        if !source[..start].contains(receiver.as_str()) {
            continue;
        }
        let operator = caps.get(0).unwrap().end() - 3;
        let rest = &source[operator..];
        let line = rest
            .split('\n')
            .next()
            .unwrap()
            .trim_end_matches([' ', '\t', '\r']);
        if line.len() <= 4 || line.as_bytes().last() != Some(&line.as_bytes()[2]) {
            return Ok(None);
        }
        sites.push(QuotedAppend {
            start,
            operator,
            end: operator + line.len(),
        });
    }
    if sites.is_empty() {
        return Ok(None);
    }
    let mut shifted = source.to_owned();
    for site in &sites {
        let before = site.operator - 1;
        let text = if source.as_bytes()[before] == b'\t' {
            "<<\t"
        } else {
            "<< "
        };
        shifted.replace_range(before..site.operator + 2, text);
    }
    let tree = match crate::tree::parse(parser, &shifted, "ruby") {
        Ok(tree) => tree,
        Err(err) if err.starts_with("defer:") => return Ok(None),
        Err(err) => return Err(err),
    };
    let root = tree.root_node();
    if root.has_error() {
        return Ok(None);
    }
    for site in &sites {
        if !quoted_append_is_shift(root, site) {
            return Ok(None);
        }
        let binary = root
            .named_descendant_for_byte_range(site.start, site.end)
            .unwrap();
        let Some(body) = binary.parent().filter(|n| n.kind() == "body_statement") else {
            return Ok(None);
        };
        if !body
            .parent()
            .is_some_and(|n| matches!(n.kind(), "method" | "singleton_method"))
        {
            return Ok(None);
        }
        // No guessed bindings from a different scope, conditional, block,
        // method call or attribute. Assignment must precede the statement.
        let left = binary.child_by_field_name("left").unwrap();
        let name = &source[left.byte_range()];
        let mut bound = false;
        for node in body.named_children(&mut body.walk()) {
            if node.start_byte() >= site.start || crate::parse_budget::deadline_reached() {
                break;
            }
            if node.kind() == "assignment"
                && node
                    .child_by_field_name("left")
                    .is_some_and(|n| n.kind() == "identifier" && &source[n.byte_range()] == name)
            {
                bound = true;
                break;
            }
        }
        if !bound || crate::parse_budget::deadline_reached() {
            return Ok(None);
        }
    }
    Ok(Some(tree))
}
