// Shared by the two walkers that feed an Objective-C++ document. Admit
// direct evaluated expressions only. A nested scope may rebind the name.
impl<'t> Walker<'t> {
    fn bg_call_owner(&self, call: Node<'t>, head: &str) -> Option<Node<'t>> {
        let mut part = call;
        loop {
            let parent = part.parent()?;
            if parent.has_error() {
                return None;
            }
            match parent.kind() {
                "return_statement"
                | "expression_statement"
                | "parenthesized_expression"
                | "binary_expression"
                | "init_declarator"
                | "declaration" => part = parent,
                "compound_statement" => {
                    let owner = parent.parent()?;
                    if !matches!(owner.kind(), "function_definition" | "method_definition") {
                        return None;
                    }
                    // Do not infer through a competing block-local declaration.
                    for stmt in parent.named_children(&mut parent.walk()) {
                        if stmt.start_byte() > part.start_byte() {
                            break;
                        }
                        let visible = if stmt.id() == part.id() && stmt.kind() == "declaration" {
                            let init = stmt.child_by_field_name("declarator")?;
                            if init.kind() != "init_declarator" || stmt.named_child_count() != 2 {
                                return None;
                            }
                            init.child_by_field_name("declarator")?
                        } else {
                            stmt
                        };
                        if matches!(
                            stmt.kind(),
                            "type_definition"
                                | "alias_declaration"
                                | "namespace_alias_definition"
                                | "using_declaration"
                                | "declaration"
                        ) && self
                            .text(visible)
                            .split(|c: char| !c.is_alphanumeric() && c != '_')
                            .any(|token| token == head)
                        {
                            return None;
                        }
                    }
                    return Some(owner);
                }
                _ => return None,
            }
        }
    }

    fn bg_arrow(&self, field: Node<'t>) -> Option<(&'t str, &'t str)> {
        if field.kind() != "field_expression" || field.child(1)?.kind() != "->" {
            return None;
        }
        let receiver = field.child_by_field_name("argument")?;
        let member = field.child_by_field_name("field")?;
        (receiver.kind() == "identifier" && member.kind() == "field_identifier")
            .then(|| (self.text(receiver), self.text(member)))
    }

    fn bg_argc(&self, node: Node<'t>) -> Option<usize> {
        let args = node.child_by_field_name("arguments")?;
        let count = args
            .named_children(&mut args.walk())
            .filter(|n| !n.is_extra())
            .count();
        Some(count)
    }
}
