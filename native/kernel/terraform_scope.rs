// The ordinary breadth-first walk knows the address but not whether
// its root denotes a loop variable. Mark just those variable expressions
// in source order. The collection itself still uses the enclosing scope.
impl<'t> Walker<'t> {
    fn bg_scopes(&mut self, root: Node<'t>) {
        if !self.src.contains("for") && !self.src.contains("dynamic") {
            return;
        }
        let mut todo = vec![root];
        let mut bindings: Vec<(&str, usize, usize)> = Vec::new();
        while let Some(node) = todo.pop() {
            while bindings.last().is_some_and(|b| b.2 <= node.start_byte()) {
                bindings.pop();
            }
            match node.kind() {
                "for_tuple_expr" | "for_object_expr" | "template_for" => {
                    let intro = if node.kind() == "template_for" {
                        "template_for_start"
                    } else {
                        "for_intro"
                    };
                    if let Some(header) = self.first_named(node, intro) {
                        for id in self.named_children(header) {
                            if id.kind() == "identifier" {
                                bindings.push((self.text(id), header.end_byte(), node.end_byte()));
                            }
                        }
                    }
                }
                "block" => {
                    if let Some(("dynamic", labels)) = self.read_block_header(node) {
                        if let Some(body) = self.first_named(node, "body") {
                            self.bg_dynamic(body, labels.first().copied(), &mut bindings);
                        }
                    }
                }
                "variable_expr" => {
                    if let Some(id) = self.first_named(node, "identifier") {
                        if bindings.iter().rev().any(|&(head, start, end)| {
                            start <= node.start_byte()
                                && node.start_byte() < end
                                && (head.is_empty() || head == self.text(id))
                        }) {
                            self.bg_bound.insert(node.start_byte());
                        }
                    }
                    continue;
                }
                _ => {}
            }
            if node.named_child_count() > 0 {
                todo.extend(self.named_children(node).into_iter().rev());
            }
        }
    }

    fn bg_dynamic(
        &self,
        body: Node<'t>,
        default: Option<&'t str>,
        bindings: &mut Vec<(&'t str, usize, usize)>,
    ) {
        let children = self.named_children(body);
        let mut name = default.unwrap_or("");
        for &child in &children {
            if child.kind() == "attribute"
                && self
                    .first_named(child, "identifier")
                    .is_some_and(|n| self.text(n) == "iterator")
            {
                name = self
                    .first_named(child, "expression")
                    .filter(|e| e.named_child_count() == 1)
                    .and_then(|e| self.first_named(e, "variable_expr"))
                    .map_or("", |n| self.text(n));
            }
        }
        // Push later scopes first so completed ones pop in source order.
        for child in children.into_iter().rev() {
            if self.first_named(child, "identifier").is_some_and(|n| {
                matches!(
                    (child.kind(), self.text(n)),
                    ("block", "content") | ("attribute", "labels")
                )
            }) {
                bindings.push((name, child.start_byte(), child.end_byte()));
            }
        }
    }
}

// A stray closing bracket can make recovery swallow a later top-level
// block. Retry once, preserving byte and UTF-16 offsets. Never edit a
// real list, a multiline construct or an interpolated string.
fn bg_recover_attribute(parser: &mut Parser, source: &str) -> Option<crate::tree::Tree> {
    if source.contains('[')
        || source.contains("<<")
        || source.contains("/*")
        || source.matches(']').count() != 1
    {
        return None;
    }
    let at = source.find(']')?;
    let (before, after) = source.split_at(at);
    if !after[1..].lines().next().unwrap_or("").trim().is_empty() {
        return None;
    }
    let line = before.rsplit('\n').next()?;
    let (key, value) = line.trim().split_once('=')?;
    let key = key.trim();
    if key.is_empty()
        || !key
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-'))
    {
        return None;
    }
    let value = value.trim().strip_prefix('"')?.strip_suffix('"')?;
    if value.contains(['"', '\\', '$', '%']) {
        return None;
    }
    let mut repaired = source.to_owned();
    repaired.replace_range(at..at + 1, " ");
    let tree = crate::tree::parse(parser, &repaired, "terraform").ok()?;
    let root = tree.root_node();
    if root.has_error() {
        return None;
    }
    let body = root
        .named_children(&mut root.walk())
        .find(|n| n.kind() == "body")?;
    let mut inside = false;
    let mut sibling = false;
    for block in body.named_children(&mut body.walk()) {
        if block.kind() != "block" {
            continue;
        }
        if block.start_byte() < at && at < block.end_byte() {
            inside = true;
        } else if inside && block.start_byte() > at {
            sibling = true;
            break;
        }
    }
    sibling.then_some(tree)
}
