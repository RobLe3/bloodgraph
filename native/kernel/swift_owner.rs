// Swift's composition rewrite can leave an orphan "& Protocol" after
// an implicitly unwrapped property type. It cannot change the scopes of
// sibling declarations. Preserve the warning and reject all other errors.
fn bg_owner_syntax(root: Node, src: &str) -> bool {
    if !root.has_error() {
        return true;
    }
    let mut pending = vec![root];
    let mut found = false;
    while let Some(n) = pending.pop() {
        if n.is_missing() {
            return false;
        }
        if n.is_error() {
            let Some(field) = n.prev_named_sibling() else {
                return false;
            };
            let Some(tail) = src[n.byte_range()].strip_prefix('&') else {
                return false;
            };
            let suffix = tail.trim();
            if n.parent().is_none_or(|p| p.kind() != "class_body")
                || field.kind() != "property_declaration"
                || field.has_error()
                || !src[field.byte_range()].trim_end().ends_with('!')
                || !field
                    .named_children(&mut field.walk())
                    .any(|c| c.kind() == "type_annotation")
                || field.child_by_field_name("value").is_some()
                || !suffix.starts_with(|c: char| c.is_ascii_uppercase())
                || !suffix
                    .chars()
                    .all(|c| c.is_ascii_alphanumeric() || c == '_')
            {
                return false;
            }
            found = true;
        } else {
            pending.extend(n.children(&mut n.walk()).filter(|c| c.has_error()));
        }
    }
    found
}

// Directives surrounding unrelated declarations don't change this owner.
fn bg_conditional_owner(mut n: Node, src: &str) -> bool {
    if !src.contains('#') {
        return false;
    }
    while let Some(p) = n.parent() {
        if p.kind() == "source_file" {
            break;
        }
        n = p;
    }
    if src[n.byte_range()].contains('#') {
        return true;
    }
    let mut depth = 0usize;
    while let Some(prev) = n.prev_named_sibling() {
        if prev.kind() == "directive" {
            let d = &src[prev.byte_range()];
            if d.starts_with("#endif") {
                depth += 1;
            }
            if d.starts_with("#if") {
                if depth == 0 {
                    return true;
                }
                depth -= 1;
            }
        }
        n = prev;
    }
    depth != 0
}

// Keep bare instance calls out of file-level lexical lookup. The walker
// still owns the original call node (and can distinguish .name from name).
impl<'t> Walker<'t> {
    fn bg_instance(&self, call: Node<'t>, func: Node<'t>) -> Option<u8> {
        const INSTANCE: u8 = 241;
        const BLOCKED: u8 = 242;
        if !self.bg_owner_syntax
            || func.kind() != "simple_identifier"
            || !matches!(self.stack.last()?.kind, "method" | "function")
        {
            return None;
        }
        let name = self.text(func);
        let mut current = call;
        let mut closure = false;
        while current.kind() != "function_body" {
            closure |= current.kind() == "lambda_literal";
            current = current.parent()?;
        }
        let caller = current.parent()?;
        // A callback parameter shadows even a file-level function. The
        // external argument label is not a binding in the function body.
        if caller.kind() == "function_declaration"
            && caller.named_children(&mut caller.walk()).any(|n| {
                n.kind() == "parameter"
                    && n.child_by_field_name("name")
                        .is_some_and(|id| self.text(id).trim_matches('`') == name)
            })
        {
            return Some(BLOCKED);
        }
        if self.stack.last()?.kind != "method" {
            return None;
        }
        let body = caller.parent()?;
        let owner = body.parent()?;
        if caller.kind() != "function_declaration"
            || body.kind() != "class_body"
            || owner.kind() != "class_declaration"
            || !(owner.parent()?.kind() == "source_file"
                || (owner.parent()?.kind() == "class_body"
                    && owner.parent()?.parent()?.kind() == "class_declaration"
                    && owner.parent()?.parent()?.parent()?.kind() == "source_file"))
        {
            return None;
        }
        let mut cursor = body.walk();
        let mut members = body.named_children(&mut cursor).filter(|m| {
            m.kind() == "function_declaration"
                && m.child_by_field_name("name")
                    .is_some_and(|id| self.text(id) == name)
        });
        let target = members.next()?;
        let plain = |m: Node<'t>| {
            m.child_by_field_name("body").is_some()
                && !m.named_children(&mut m.walk()).any(|n| {
                    matches!(n.kind(), "type_parameters" | "type_constraints")
                        || (n.kind() == "modifiers"
                            && self.text(n).split_whitespace().any(|word| {
                                !matches!(
                                    word,
                                    "private"
                                        | "fileprivate"
                                        | "internal"
                                        | "public"
                                        | "final"
                                        | "mutating"
                                        | "nonmutating"
                                )
                            }))
                })
        };
        let header = self.src[owner.start_byte()..body.start_byte()].trim();
        if members.next().is_some()
            || closure
            || !plain(target)
            || !plain(caller)
            || !(header.starts_with("final class ") || header.starts_with("struct "))
            || header.contains([':', '<', '@'])
            || bg_conditional_owner(owner, self.src)
        {
            return Some(BLOCKED);
        }

        // A same-spelling parameter, capture, pattern or local binding can
        // change lookup. Even a binding in another branch vetoes inference.
        // Repeated direct calls are not declarations; retain multiplicity.
        let mut pending = vec![caller];
        while let Some(n) = pending.pop() {
            if n.kind() == "simple_identifier" && self.text(n).trim_matches('`') == name {
                let mut p = n;
                while is_call_wrapper(p.parent()?, self.src) {
                    p = p.parent()?;
                }
                let parent = p.parent()?;
                if parent.kind() != "call_expression" || parent.named_child(0) != Some(p) {
                    if parent == caller && caller.child_by_field_name("name") == Some(n) {
                        continue;
                    }
                    // A simple eager local isn't in scope in its own
                    // initializer. A later return of that value is a read.
                    if parent.kind() == "pattern" && parent.named_child_count() == 1 {
                        let decl = parent.parent()?;
                        if decl.kind() == "property_declaration"
                            && decl.child_by_field_name("name") == Some(parent)
                            && decl
                                .named_child(0)
                                .is_some_and(|k| k.kind() == "value_binding_pattern")
                            && decl.child_by_field_name("value").is_some_and(|rhs| {
                                rhs.start_byte() <= call.start_byte()
                                    && call.end_byte() <= rhs.end_byte()
                            })
                        {
                            continue;
                        }
                    }
                    if matches!(parent.kind(), "control_transfer_statement" | "assignment")
                        && n.start_byte() >= call.end_byte()
                    {
                        continue;
                    }
                    if parent.kind() == "parameter"
                        && parent.child_by_field_name("external_name") == Some(n)
                    {
                        continue;
                    }
                    if parent.kind() == "navigation_suffix" {
                        continue;
                    }
                    if parent.kind() == "function_declaration" {
                        // Leave a nested local function to lexical resolution.
                        return None;
                    }
                    return Some(BLOCKED);
                }
            }
            pending.extend(n.named_children(&mut n.walk()));
        }

        let suffix = call.named_child(1)?;
        let Some(args) = suffix.named_child(0) else {
            return Some(BLOCKED);
        };
        if suffix.kind() != "call_suffix"
            || suffix.named_child_count() != 1
            || args.kind() != "value_arguments"
        {
            return Some(BLOCKED);
        }
        let mut i = 0;
        for param in target
            .named_children(&mut target.walk())
            .filter(|n| n.kind() == "parameter")
        {
            let Some(arg) = args.named_child(i) else {
                return Some(BLOCKED);
            };
            let label = param
                .child_by_field_name("external_name")
                .or_else(|| param.child_by_field_name("name"))?;
            let actual = arg
                .child_by_field_name("name")
                .map(|n| self.text(n))
                .unwrap_or("_");
            if arg.kind() != "value_argument" || self.text(label) != actual {
                return Some(BLOCKED);
            }
            i += 1;
        }
        Some(if i == args.named_child_count() {
            INSTANCE
        } else {
            BLOCKED
        })
    }
}
