// Build-time extension of the pinned Solidity walker. Keep both halves
// of a named import, even when the kernel's display signature is clipped.
impl<'t> Walker<'t> {
    fn bg_sol_ref(&mut self, from: u32, kind: u8, name: &str, at: Node<'t>) {
        self.tables.push_ref(&RefRow {
            from_idx: from,
            kind,
            line: self.line_of(at),
            column: self.col_of(at),
            reference_name: self.arena.put(name),
            candidates: NONE_STR,
            from_id_str: NONE_STR,
        });
    }

    fn bg_sol_import(&mut self, node: Node<'t>) {
        let Some(source) = node.child_by_field_name("source") else {
            return;
        };
        let raw = self.text(source);
        let Some(path) = raw.get(1..raw.len().saturating_sub(1)) else {
            return;
        };
        let mut pairs = Vec::new();
        for i in 0..node.child_count() {
            let Some(child) = node.child(i) else { continue };
            match node.field_name_for_child(i as u32) {
                Some("import_name") => pairs.push((self.text(child), self.text(child))),
                Some("alias") => {
                    let Some(last) = pairs.last_mut() else { return };
                    last.1 = self.text(child);
                }
                _ => {}
            }
        }
        for (original, local) in pairs {
            self.bg_sol_ref(0, 170, &format!("{local} {original} {path}"), node);
        }
    }

    fn bg_sol_method(&mut self, node: Node<'t>, row: u32) {
        if node.kind() != "function_definition" {
            return;
        }
        let Some(owner) = node.parent().and_then(|n| n.parent()) else {
            return;
        };
        let mut params = std::collections::HashMap::new();
        let mut count = 0;
        let mut access = "";
        // A named result binds in the body but does not add an input.
        let mut bind = |param: Node<'t>| {
            if let Some(id) = param.child_by_field_name("name") {
                let ty = param.child_by_field_name("type").map(|n| self.text(n));
                params.insert(self.text(id), ty);
            }
        };
        for child in node.named_children(&mut node.walk()) {
            match child.kind() {
                "parameter" => {
                    count += 1;
                    bind(child);
                }
                "return_type_definition" => {
                    for result in child.named_children(&mut child.walk()) {
                        if result.kind() == "parameter" {
                            bind(result);
                        }
                    }
                }
                "visibility" => access = self.text(child),
                _ => {}
            }
        }
        let role = match (owner.kind(), access) {
            ("library_declaration", "internal" | "public" | "external") => "library",
            ("interface_declaration", "external") => "interface",
            _ => "",
        };
        if !role.is_empty() {
            self.bg_sol_ref(row, 171, &format!("{role} {count}"), node);
        }
        let Some(body) = node.child_by_field_name("body") else {
            return;
        };
        if owner
            .named_children(&mut owner.walk())
            .any(|n| n.kind() == "inheritance_specifier")
        {
            return;
        }
        let mut todo = vec![body];
        let mut sites = Vec::new();
        while let Some(n) = todo.pop() {
            todo.extend(n.named_children(&mut n.walk()));
            if matches!(n.kind(), "variable_declaration" | "parameter") {
                if let Some(name) = n.child_by_field_name("name") {
                    params.insert(self.text(name), None);
                }
            }
            if n.kind() != "call_expression" {
                continue;
            }
            let Some(f) = n
                .child_by_field_name("function")
                .filter(|f| f.kind() == "member_expression")
            else {
                continue;
            };
            let Some(obj) = f
                .child_by_field_name("object")
                .filter(|o| o.kind() == "identifier")
            else {
                continue;
            };
            let Some(property) = f.child_by_field_name("property") else {
                continue;
            };
            let arity = n
                .named_children(&mut n.walk())
                .filter(|c| c.kind() == "call_argument")
                .count();
            sites.push((n, self.text(obj), self.text(property), arity));
        }
        for (site, receiver, name, arity) in sites {
            let (role, alias) = match params.get(receiver) {
                None => ("library", receiver),
                Some(Some(ty)) if ty.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') => {
                    ("interface", *ty)
                }
                _ => continue,
            };
            self.bg_sol_ref(row, 172, &format!("{role} {alias} {name} {arity}"), site);
        }
    }
}
