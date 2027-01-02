// A component's accessor has no arguments. A same-name method taking
// arguments is an overload, not the accessor. Preserve the walker's
// conservative suppression when the record body is malformed.
impl<'t> Walker<'t> {
    fn bg_record_accessors(&self, record: Node<'t>, taken: &mut HashSet<String>) {
        let Some(body) = record.child_by_field_name("body") else {
            return;
        };
        if body.has_error() {
            return;
        }
        let mut explicit = HashSet::new();
        for method in body.named_children(&mut body.walk()) {
            if method.kind() != "method_declaration" {
                continue;
            }
            if let (Some(name), Some(args)) = (
                method.child_by_field_name("name"),
                method.child_by_field_name("parameters"),
            ) {
                if !args
                    .named_children(&mut args.walk())
                    .any(|n| matches!(n.kind(), "formal_parameter" | "spread_parameter"))
                {
                    explicit.insert(self.text(name));
                }
            }
        }
        taken.retain(|name| explicit.contains(name.as_str()));
    }

    fn bg_component(&self, param: Node<'t>) -> Option<(Node<'t>, Node<'t>, bool)> {
        match param.kind() {
            "formal_parameter" => Some((
                param.child_by_field_name("name")?,
                param.child_by_field_name("type")?,
                false,
            )),
            "spread_parameter" if !param.has_error() => {
                let mut cursor = param.walk();
                let mut parts = param.named_children(&mut cursor).filter(|n| {
                    !n.is_extra()
                        && !matches!(n.kind(), "modifiers" | "annotation" | "marker_annotation")
                });
                let ty = parts.next()?;
                let decl = parts.next()?;
                if decl.kind() != "variable_declarator" || parts.next().is_some() {
                    return None;
                }
                Some((decl.child_by_field_name("name")?, ty, true))
            }
            _ => None,
        }
    }
}
