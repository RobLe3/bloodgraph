// Build-only Objective-C extension. Preserve the ordinary call and
// reference rows; these facts constrain the cross-file join only.
#[derive(Default)]
struct ObjcMessages {
    sites: HashSet<usize>,
    implementations: HashSet<usize>,
}

impl<'t> Walker<'t> {
    fn bg_objc_signature(&mut self, node: Node<'t>) -> Option<String> {
        if !self.is_static(node) {
            return None;
        }
        let selector = self.objc_method_name(node)?;
        let mut types = Vec::new();
        for child in node.named_children(&mut node.walk()) {
            let ty = match child.kind() {
                "method_type" => child,
                "method_parameter" => self.first_named_of_kind(child, "method_type")?,
                "identifier" | "compound_statement" | "comment" => continue,
                _ => return None,
            };
            types.push(
                self.text(ty)
                    .split_whitespace()
                    .collect::<Vec<_>>()
                    .join(" "),
            );
        }
        if types.len() != 1 + selector.matches(':').count() {
            return None;
        }
        Some(format!("{selector} {}", types.join(";")))
    }

    fn bg_objc_scope(&mut self, root: Node<'t>) -> ObjcMessages {
        let mut facts = ObjcMessages::default();
        if self.is_mm {
            return facts;
        }
        let header = self.file_path.ends_with(".h");
        let mut blocked = root.has_error();
        // Visit in source order. A value shadows a class only through the
        // end of its lexical scope. A nested shadow cannot shorten an
        // outer binding, so only the latest end offset needs storing.
        let mut masks = HashMap::<&str, usize>::new();
        let mut pending = vec![(root, root.end_byte(), false)];
        while let Some((node, mut end, mut body)) = pending.pop() {
            let mut mask = |name: &'t str, until: usize| {
                let bound = masks.entry(name).or_default();
                *bound = (*bound).max(until);
            };
            match node.kind() {
                "function_definition" | "method_definition" | "block_literal" => {
                    body = true;
                    end = node.end_byte();
                }
                "compound_statement" => end = node.end_byte(),
                "preproc_include" => {}
                "preproc_call" if self.text(node).trim() == "#pragma once" => continue,
                "class_implementation" => {
                    if let Some(id) = self.first_named_of_kind(node, "identifier") {
                        // Categories, even in a different sibling file, can
                        // replace a method. Never select one by file order.
                        let direct = node.parent() == Some(root)
                            && node.child_by_field_name("category").is_none();
                        self.push_ref_at(0, self.text(id), if direct { 182 } else { 183 }, node);
                        if direct && !header {
                            facts.implementations.insert(node.id());
                        }
                    }
                }
                "declaration" | "parameter_declaration" => {
                    for d in self.field_children(node, "declarator") {
                        if let Some(id) = c_declarator_identifier(d) {
                            mask(self.text(id), end);
                        }
                    }
                }
                "method_parameter" if body => {
                    if let Some(id) = self.first_named_of_kind(node, "identifier") {
                        mask(self.text(id), end);
                    }
                }
                "for_statement" | "catch_clause" => {
                    end = node.end_byte();
                    // Fast enumeration puts the declarator after its type.
                    // A catch parameter is the last child of type_name.
                    let binding = if node.kind() == "for_statement" {
                        node.child_by_field_name("type").and_then(|ty| {
                            node.named_children(&mut node.walk())
                                .find(|c| c.start_byte() >= ty.end_byte() && c.kind() != "comment")
                        })
                    } else {
                        node.named_child(0)
                            .and_then(|ty| ty.named_child(ty.named_child_count().checked_sub(1)?))
                    };
                    if let Some(id) = binding.and_then(|n| {
                        if n.kind() == "type_identifier" {
                            Some(n)
                        } else {
                            c_declarator_identifier(n)
                        }
                    }) {
                        mask(self.text(id), end);
                    }
                }
                "message_expression" if body => {
                    if let Some(r) = node.child_by_field_name("receiver") {
                        if r.kind() == "identifier"
                            && !matches!(self.text(r), "self" | "super")
                            && !masks
                                .get(self.text(r))
                                .is_some_and(|until| *until > r.start_byte())
                        {
                            facts.sites.insert(node.id());
                        }
                    }
                }
                kind if kind.starts_with("preproc_") => blocked = true,
                _ => {}
            }
            for i in (0..node.named_child_count()).rev() {
                if let Some(child) = node.named_child(i) {
                    pending.push((child, end, body));
                }
            }
        }
        if blocked {
            return ObjcMessages::default();
        }
        for node in root.named_children(&mut root.walk()) {
            if node.kind() == "preproc_include" && !header {
                let Some(lit) = node.child_by_field_name("path") else {
                    continue;
                };
                if lit.kind() == "string_literal"
                    && lit.named_child_count() == 1
                    && self.text(node).trim_start().starts_with("#import")
                {
                    let Some(content) = self.first_named_of_kind(lit, "string_content") else {
                        continue;
                    };
                    let path = self.text(content);
                    if path.ends_with(".h") && !path.contains(['/', '\\']) {
                        self.push_ref_at(0, path, 184, node);
                    }
                }
            } else if header
                && node.kind() == "class_interface"
                && node.child_by_field_name("category").is_none()
            {
                let Some(id) = self.first_named_of_kind(node, "identifier") else {
                    continue;
                };
                for method in node
                    .named_children(&mut node.walk())
                    .filter(|n| n.kind() == "method_declaration")
                {
                    if let Some(sig) = self.bg_objc_signature(method) {
                        self.push_ref_at(0, &format!("{}.{sig}", self.text(id)), 185, method);
                    }
                }
            }
        }
        facts
    }

    fn bg_objc_method(&mut self, node: Node<'t>, row: u32) {
        let Some(class) = node.parent().and_then(|p| p.parent()) else {
            return;
        };
        if !self.bg_objc.implementations.contains(&class.id()) {
            return;
        }
        if let Some(sig) = self.bg_objc_signature(node) {
            let owner = &self.stack.last().unwrap().name;
            self.push_ref_at(row, &format!("{owner}.{sig}"), 186, node);
        }
    }
}
