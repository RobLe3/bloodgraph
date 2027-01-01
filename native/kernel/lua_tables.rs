// Build-only Lua/Luau extension. Use the existing tree and call sites.
// Ordinary kernel import rows also include dynamic string fragments,
// so they are not by themselves a module binding.
impl<'t> Walker<'t> {
    fn bg_table_fact(&mut self, kind: u8, node: Node<'t>, name: &str) {
        self.tables.push_ref(&RefRow {
            from_idx: 0,
            kind,
            line: self.line_of(node),
            column: self.col_of(node),
            reference_name: self.arena.put(name),
            candidates: NONE_STR,
            from_id_str: NONE_STR,
        });
    }

    fn bg_loader(&self, decl: Node<'t>) -> Option<(Node<'t>, Node<'t>, &'t str)> {
        let single = |n: Node<'t>| {
            (n.named_child_count() == 1)
                .then(|| n.named_child(0))
                .flatten()
        };
        let assignment = single(decl)?;
        let name = single(assignment.named_child(0)?)?;
        let call = single(assignment.named_child(1)?)?;
        if name.kind() != "identifier" || call.kind() != "function_call" {
            return None;
        }
        let loader = call.child_by_field_name("name")?;
        let arg = single(call.child_by_field_name("arguments")?)?;
        if self.text(loader) != "require" || arg.kind() != "string" {
            return None;
        }
        let literal = self.text(arg);
        let module = literal
            .strip_prefix('"')
            .and_then(|s| s.strip_suffix('"'))
            .or_else(|| {
                literal
                    .strip_prefix('\'')
                    .and_then(|s| s.strip_suffix('\''))
            })?;
        let stem = if self.is_luau {
            module.strip_prefix("./")?
        } else {
            module
        };
        if stem.is_empty() || !stem.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_') {
            return None;
        }
        Some((name, loader, stem))
    }

    fn bg_tables(&mut self, root: Node<'t>) {
        if root.has_error() {
            return;
        }
        let mut functions = std::collections::HashMap::new();
        let mut import = None;
        let mut returned = None;
        let mut provider = true;
        for stmt in root.named_children(&mut root.walk()) {
            match stmt.kind() {
                "comment" | "empty_statement" => (),
                "function_declaration" => {
                    let Some(name) = stmt.child_by_field_name("name") else {
                        return;
                    };
                    if name.kind() != "identifier" {
                        return;
                    }
                    provider &= stmt.child(0).is_some_and(|n| n.kind() == "local");
                    if functions.insert(self.text(name), stmt).is_some() {
                        return;
                    }
                }
                "variable_declaration" => {
                    provider = false;
                    if let Some(binding) = self.bg_loader(stmt) {
                        if import.replace(binding).is_some() {
                            return;
                        }
                    }
                }
                "return_statement" => returned = Some(stmt),
                _ => return,
            }
        }
        if import.is_none() && (!provider || returned.is_none()) {
            return;
        }
        // Reject escaping, shadowed or mutated receivers. The identifier
        // may only occur as the local declaration or a later dot read.
        let mut todo = vec![root];
        while let Some(node) = todo.pop() {
            if node.kind() == "identifier" {
                let key = self.text(node);
                if matches!(
                    key,
                    "package" | "_ENV" | "_G" | "setfenv" | "getfenv" | "debug"
                ) {
                    return;
                }
                if let Some((alias, loader, _)) = import {
                    if key == "require" && node.id() != loader.id() {
                        return;
                    }
                    if key == self.text(alias) && node.id() != alias.id() {
                        let Some(dot) = node.parent() else { return };
                        if node.start_byte() < alias.start_byte()
                            || dot.kind() != "dot_index_expression"
                            || dot.start_byte() != node.start_byte()
                            || !dot.parent().is_some_and(|p| {
                                matches!(p.kind(), "function_call" | "expression_list")
                            })
                        {
                            return;
                        }
                    }
                } else if functions.contains_key(key)
                    && node.parent().is_some_and(|p| p.kind() == "variable_list")
                {
                    return;
                }
            }
            todo.extend(node.named_children(&mut node.walk()));
        }
        if let Some((alias, _, module)) = import {
            self.bg_table_fact(180, alias, &format!("{} {module}", self.text(alias)));
            return;
        }

        // Export only explicit keys whose values are local functions.
        // A computed key or duplicate may overwrite an earlier member.
        let Some(list) = returned.and_then(|n| n.named_child(0)) else {
            return;
        };
        let Some(table) = list.named_child(0) else {
            return;
        };
        if list.named_child_count() != 1 || table.kind() != "table_constructor" {
            return;
        }
        let mut fields = std::collections::HashSet::new();
        let mut outputs = Vec::new();
        for field in table.named_children(&mut table.walk()) {
            if field.kind() == "comment" {
                continue;
            }
            let Some(name) = field.child_by_field_name("name") else {
                return;
            };
            let Some(value) = field.child_by_field_name("value") else {
                return;
            };
            let key = self.text(name);
            if name.kind() != "identifier"
                || name.start_byte() != field.start_byte()
                || value.kind() != "identifier"
                || !fields.insert(key)
            {
                return;
            }
            let target = self.text(value);
            let Some(&decl) = functions.get(target) else {
                return;
            };
            outputs.push((decl, format!("{key} {target}")));
        }
        for (decl, fact) in outputs {
            self.bg_table_fact(181, decl, &fact);
        }
    }
}
