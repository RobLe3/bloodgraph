// A simple stored initializer can provide a concrete type even inside a
// trailing closure. Do not infer the result of a factory or follow chains.
impl<'t> Walker<'t> {
    fn bg_stored(&self, call: Node<'t>, func: Node<'t>) -> Option<String> {
        if self.stack.last()?.kind != "property"
            || func.kind() != "navigation_expression"
            || self.text(call.named_child(1)?) != "()"
            || call.has_error()
        {
            return None;
        }
        let receiver = func.child_by_field_name("target")?;
        let member = func
            .child_by_field_name("suffix")?
            .child_by_field_name("suffix")?;
        if receiver.kind() != "simple_identifier" || member.kind() != "simple_identifier" {
            return None;
        }
        let field = self.text(receiver);
        let method = self.text(member);
        if self.text(func) != format!("{field}.{method}") {
            return None;
        }
        let mut getter = call;
        while getter.kind() != "computed_property" {
            if matches!(getter.kind(), "function_declaration" | "class_declaration") {
                return None;
            }
            getter = getter.parent()?;
        }
        let decl = getter.parent()?;
        let body = decl.parent()?;
        let owner = body.parent()?;
        let root = owner.parent()?;
        if owner.has_error()
            || body.kind() != "class_body"
            || root.kind() != "source_file"
            || !self.text(owner).starts_with("struct ")
            || self.is_static(decl)
            || bg_conditional_owner(owner, self.src)
        {
            return None;
        }

        // Capture lists, closure parameters, patterns and local bindings can
        // all hide the stored receiver. Only allow direct receiver reads.
        let mut pending = vec![getter];
        while let Some(n) = pending.pop() {
            if n.kind() == "simple_identifier" && self.text(n).trim_matches('`') == field {
                let p = n.parent()?;
                if p.kind() != "navigation_expression" || p.child_by_field_name("target") != Some(n)
                {
                    return None;
                }
            }
            pending.extend(n.named_children(&mut n.walk()));
        }
        let mut fields = body.walk();
        let mut found = body.named_children(&mut fields).filter(|n| {
            n.kind() == "property_declaration"
                && n.child_by_field_name("name")
                    .is_some_and(|id| self.text(id) == field)
        });
        let stored = found.next()?;
        if found.next().is_some()
            || self.is_static(stored)
            || stored
                .named_children(&mut stored.walk())
                .any(|c| matches!(c.kind(), "type_annotation" | "computed_property"))
        {
            return None;
        }
        let init = stored.child_by_field_name("value")?;
        let ty = init.named_child(0)?;
        let name = self.text(ty);
        if init.kind() != "call_expression"
            || ty.kind() != "simple_identifier"
            || self.text(init) != format!("{name}()")
            || !name.starts_with(|c: char| c.is_ascii_uppercase())
        {
            return None;
        }
        let imported = |module: &str| {
            root.named_children(&mut root.walk())
                .any(|n| n.kind() == "import_declaration" && self.text(n) == module)
        };
        let state = self.text(stored).starts_with("@State ");
        if state && !imported("import SwiftUI") {
            return None;
        }
        if stored.named_children(&mut stored.walk()).any(|m| {
            m.kind() == "modifiers"
                && self.text(m).split_whitespace().any(|token| {
                    !matches!(token, "private" | "fileprivate" | "internal" | "public")
                        && !(state && token == "@State")
                })
        }) {
            return None;
        }

        let mut cursor = root.walk();
        let mut classes = root.named_children(&mut cursor).filter(|n| {
            n.kind() == "class_declaration"
                && n.child_by_field_name("name")
                    .is_some_and(|id| self.text(id) == name)
        });
        let class = classes.next()?;
        let members = class.child_by_field_name("body")?;
        let head = self.src[class.start_byte()..members.start_byte()].trim();
        if classes.next().is_some()
            || bg_conditional_owner(class, self.src)
            || !(head == format!("final class {name}")
                || (imported("import Observation")
                    && head
                        .strip_prefix("@Observable")
                        .is_some_and(|s| s.trim() == format!("final class {name}"))))
        {
            return None;
        }
        // Unrelated unsupported method signatures need not poison a complete
        // declaration. A damaged class boundary or target still vetoes it.
        if members
            .children(&mut members.walk())
            .any(|n| n.has_error() && n.kind() != "function_declaration")
        {
            return None;
        }
        let mut cursor = members.walk();
        let mut matches = members.named_children(&mut cursor).filter(|n| {
            n.kind() == "function_declaration"
                && n.child_by_field_name("name")
                    .is_some_and(|id| self.text(id) == method)
        });
        let target = matches.next()?;
        if matches.next().is_some()
            || target.has_error()
            || target.child_by_field_name("body").is_none()
            || target.named_children(&mut target.walk()).any(|c| {
                matches!(c.kind(), "parameter" | "type_parameters")
                    || c.kind() == "modifiers"
                        && self
                            .text(c)
                            .split_whitespace()
                            .any(|s| !matches!(s, "internal" | "public" | "fileprivate" | "final"))
            })
        {
            return None;
        }
        Some(format!("{name}::{method}"))
    }
}

// A callable tuple element is a value, not a declaration named ".0".
// Inspect only the terminal selector: slots.0.method() still calls method.
// The body walker visits the receiver and arguments independently.
fn bg_tuple_slot(mut callee: Node<'_>) -> Option<Node<'_>> {
    while callee.kind() == "tuple_expression" && callee.named_child_count() == 1 {
        callee = callee.child_by_field_name("value")?;
    }
    if callee.kind() != "navigation_expression" {
        return None;
    }
    let slot = callee
        .child_by_field_name("suffix")?
        .child_by_field_name("suffix")?;
    (slot.kind() == "integer_literal" && !slot.is_missing()).then_some(slot)
}
