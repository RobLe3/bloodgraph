// Function values are not calls. The upstream function_ref table has already
// collapsed repeated sites by owner and name. Inspect the original nodes while
// their expression, binding scope and individual positions are still available.
impl<'t> Walker<'t> {
    fn bg_values(&mut self, root: Node<'t>) {
        if self.tree_has_error || util::is_generated_file(self.file_path) {
            return;
        }
        let mut functions = HashSet::new();
        let mut types = HashSet::new();
        let mut conditional = 0usize;
        let mut excluded = HashSet::new();
        for n in root.named_children(&mut root.walk()) {
            if n.kind() == "directive" {
                let text = self.text(n);
                if text.starts_with("#if") {
                    conditional += 1;
                } else if text.starts_with("#endif") {
                    conditional = conditional.saturating_sub(1);
                }
                continue;
            }
            if conditional != 0 {
                excluded.insert(n.id());
                continue;
            }
            let Some(id) = n.child_by_field_name("name") else {
                continue;
            };
            match n.kind() {
                "function_declaration" if n.child_by_field_name("body").is_some() => {
                    functions.insert(self.text(id));
                }
                "class_declaration" if id.kind() == "type_identifier" => {
                    types.insert(self.text(id));
                }
                _ => {}
            }
        }
        // A stored member and a nested type can each hide a file-level
        // type. Cache each owner's direct declarations once for its methods.
        let mut members = HashMap::new();
        let mut sites = Vec::new();
        for scope in &self.value_scopes {
            let f = scope.node;
            if f.kind() != "function_declaration" || excluded.contains(&f.id()) {
                continue;
            }
            let Some(parent) = f.parent() else { continue };
            let free = parent.kind() == "source_file";
            if !free && !matches!(parent.kind(), "class_body" | "enum_class_body") {
                continue;
            }
            let Some(body) = f.child_by_field_name("body") else {
                continue;
            };
            let local = members.entry(parent.id()).or_insert_with(|| {
                let mut names = HashMap::new();
                if !free {
                    for item in parent.named_children(&mut parent.walk()) {
                        let Some(id) = item.child_by_field_name("name") else {
                            continue;
                        };
                        let role = match item.kind() {
                            "typealias_declaration" | "class_declaration" => "type",
                            "property_declaration"
                                if !self.is_static(item)
                                    && !self.swift_property_info(item).is_computed =>
                            {
                                "field"
                            }
                            _ => "conflict",
                        };
                        names
                            .entry(self.text(id).trim_matches('`'))
                            .and_modify(|r| *r = "conflict")
                            .or_insert(role);
                    }
                }
                names
            });
            let mut candidates = Vec::new();
            let mut blocked = HashSet::new();
            let mut locals = HashSet::new();
            let mut pending = vec![f];
            // Avoid binding references in default arguments or generic scopes.
            if f.named_children(&mut f.walk())
                .any(|n| n.kind() == "type_parameters")
            {
                continue;
            }
            while let Some(n) = pending.pop() {
                if n.kind() == "directive" {
                    candidates.clear();
                    break;
                }
                if n.kind() == "parameter" {
                    if let Some(id) = n.child_by_field_name("name") {
                        blocked.insert(self.text(id).trim_matches('`'));
                    }
                    continue;
                }
                if n.kind() == "function_declaration" && n != f {
                    if let Some(id) = n.child_by_field_name("name") {
                        let name = self.text(id).trim_matches('`');
                        if n.parent().and_then(|p| p.parent()) != Some(body) || !locals.insert(name)
                        {
                            blocked.insert(name);
                        }
                    }
                    continue;
                }
                if n.kind() == "lambda_literal" {
                    continue;
                }
                if n.kind() == "class_declaration" || n.kind() == "typealias_declaration" {
                    if let Some(id) = n.child_by_field_name("name") {
                        blocked.insert(self.text(id).trim_matches('`'));
                    }
                    continue;
                }
                // Unwrap one optional result, never a generic argument,
                // collection element, parameter or qualified suffix.
                let result = if n.kind() == "optional_type" && n.parent() == Some(f) {
                    n.child_by_field_name("wrapped")
                        .filter(|t| t.kind() == "user_type" && t.named_child_count() == 1)
                } else if n.kind() == "user_type" && n.parent() == Some(f) {
                    Some(n)
                } else {
                    None
                };
                if let Some(n) = result {
                    let name = self.text(n);
                    match local.get(name) {
                        Some(&"type") => candidates.push((n, 250)),
                        None if types.contains(name) => candidates.push((n, 244)),
                        _ => {}
                    }
                    continue;
                }
                if n.kind() == "simple_identifier" && n.start_byte() >= body.start_byte() {
                    let Some(context) = n.parent() else { continue };
                    let name = self.text(n);
                    match context.kind() {
                        "navigation_suffix" | "value_argument_label" => {}
                        "navigation_expression"
                            if context.child_by_field_name("target") == Some(n) =>
                        {
                            match local.get(name) {
                                Some(&"type") => candidates.push((n, 250)),
                                Some(&"field") if !self.is_static(f) => candidates.push((n, 251)),
                                None if types.contains(name) => candidates.push((n, 244)),
                                _ => {}
                            }
                        }
                        "value_argument" | "property_declaration"
                            if context.child_by_field_name("value") == Some(n) =>
                        {
                            if free {
                                candidates.push((n, 243));
                            }
                        }
                        "array_literal" => {
                            if free {
                                candidates.push((n, 243));
                            }
                        }
                        "assignment" | "control_transfer_statement"
                            if context.child_by_field_name("result") == Some(n) =>
                        {
                            if free {
                                candidates.push((n, 243));
                            }
                        }
                        "call_expression" if context.named_child(0) == Some(n) => {}
                        "directly_assignable_expression" => {}
                        _ => {
                            blocked.insert(name.trim_matches('`'));
                        }
                    }
                }
                pending.extend(n.named_children(&mut n.walk()));
            }
            for (node, kind) in candidates {
                let name = self.text(node);
                if blocked.contains(name) {
                    continue;
                }
                let kind = if locals.contains(name) {
                    if kind != 243 {
                        continue;
                    }
                    245
                } else if kind == 243 && !functions.contains(name) {
                    continue;
                } else {
                    kind
                };
                sites.push((scope.row, node, kind));
            }
        }
        for (row, node, kind) in sites {
            self.push_ref_at(row, self.text(node), kind, node);
        }
    }

    fn bg_field_alias(&mut self, row: u32, node: Node<'t>) {
        // Only a bare type in a stored property's annotation, never the tail
        // of a qualified path. Resolution requires an alias on this owner.
        if !self.bg_owner_syntax
            || bg_conditional_owner(node, self.src)
            || node
                .parent()
                .is_none_or(|p| p.kind() != "user_type" || p.named_child_count() != 1)
        {
            return;
        }
        let mut p = node;
        while let Some(parent) = p.parent() {
            if parent.kind() == "type_annotation" {
                if parent
                    .parent()
                    .is_some_and(|field| field.kind() == "property_declaration")
                {
                    self.push_ref_at(row, self.text(node), 246, node);
                }
                break;
            }
            if !matches!(
                parent.kind(),
                "user_type"
                    | "optional_type"
                    | "tuple_type"
                    | "tuple_type_item"
                    | "existential_type"
                    | "protocol_composition_type"
            ) {
                break;
            }
            p = parent;
        }
    }

    fn bg_struct_init(&self, call: Node<'t>, func: Node<'t>) -> bool {
        !self.tree_has_error
            && !bg_conditional_owner(call, self.src)
            && func.kind() == "simple_identifier"
            && self
                .stack
                .last()
                .is_some_and(|s| s.kind == "struct" && self.text(func) == s.name)
            && call.parent().is_some_and(|p| {
                p.kind() == "property_declaration"
                    && p.child_by_field_name("value") == Some(call)
                    && self.is_static(p)
            })
    }
}
