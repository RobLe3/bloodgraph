// Build-time extension shared by the pinned C# and VB.NET walkers.
// Reuse each parsed tree; an invocation spelling alone cannot distinguish
// a class from a parameter, nor a VB call from an indexed property.
impl<'t> Walker<'t> {
    fn bg_net_ref(&mut self, row: u32, kind: u8, node: Node<'t>, name: &str) {
        self.tables.push_ref(&RefRow {
            from_idx: row,
            kind,
            line: self.line_of(node),
            column: self.col_of(node),
            reference_name: self.arena.put(name),
            candidates: NONE_STR,
            from_id_str: NONE_STR,
        });
    }

    fn bg_net_file(&self, root: Node<'t>, path: &str) -> bool {
        // Razor embeds C# in a synthetic class. Its reader accepts only
        // ordinary kernel references, never the standalone private tags.
        if !path.rsplit_once('.').is_some_and(|(_, ext)| {
            ext.eq_ignore_ascii_case("cs") || ext.eq_ignore_ascii_case("vb")
        }) {
            return false;
        }
        if root.has_error() || self.src.contains('#') {
            return false;
        }
        let mut pending = vec![root];
        while let Some(node) = pending.pop() {
            match node.kind() {
                "namespace_declaration"
                | "source_file"
                | "compilation_unit"
                | "declaration_list" => {
                    pending.extend(node.named_children(&mut node.walk()));
                }
                "using_directive" | "imports_statement" => {
                    let text = self.text(node);
                    if text.contains('=') || text.split_whitespace().any(|w| w == "static") {
                        return false;
                    }
                }
                "extern_alias_directive" => return false,
                _ => {}
            }
        }
        true
    }

    fn bg_net_method(&mut self, method: Node<'t>, row: u32, vb: bool) {
        if !self.bg_net || method.kind() != "method_declaration" {
            return;
        }
        let Some(parent) = method.parent() else {
            return;
        };
        let Some(owner) = (if vb { Some(parent) } else { parent.parent() }) else {
            return;
        };
        if !matches!(owner.kind(), "class_declaration" | "module_declaration")
            || self
                .stack
                .iter()
                .any(|s| !matches!(s.kind, "file" | "namespace" | "class"))
            || self.stack.iter().filter(|s| s.kind == "class").count() != 1
        {
            return;
        }
        let complex = |n: Node<'t>| {
            n.named_children(&mut n.walk()).any(|x| {
                matches!(
                    x.kind(),
                    "type_parameter_list" | "base_list" | "inherits_statement"
                ) || (matches!(x.kind(), "modifier" | "member_modifier")
                    && self.text(x).eq_ignore_ascii_case("partial"))
            })
        };
        if complex(method) || complex(owner) {
            return;
        }
        if self.visibility_of(owner) == 1
            && self.visibility_of(method) == 1
            && (owner.kind() == "module_declaration" || self.is_static(method))
        {
            if let Some(args) = method.child_by_field_name("parameters") {
                let arity = args
                    .named_children(&mut args.walk())
                    .filter(|n| n.kind() == "parameter")
                    .count();
                self.bg_net_ref(row, 173, method, &arity.to_string());
            }
        }
        let norm = |text: &str| {
            if vb {
                text.to_ascii_lowercase()
            } else {
                text.to_owned()
            }
        };
        let mut blocked = std::collections::HashSet::new();
        let mut pending = vec![method];
        let mut calls = Vec::new();
        while let Some(n) = pending.pop() {
            match n.kind() {
                "parameter" | "variable_declarator" => {
                    let Some(id) = n.child_by_field_name("name") else {
                        return;
                    };
                    let raw = self.text(id);
                    let name = if vb {
                        raw.strip_prefix('[')
                            .and_then(|s| s.strip_suffix(']'))
                            .unwrap_or(raw)
                    } else {
                        raw.strip_prefix('@').unwrap_or(raw)
                    };
                    if !name.is_ascii() || name.contains('\\') {
                        return;
                    }
                    blocked.insert(norm(name));
                }
                "lambda_expression"
                | "local_function_statement"
                | "query_expression"
                | "anonymous_method_expression"
                | "for_each_statement"
                | "foreach_statement"
                | "declaration_pattern"
                | "catch_declaration"
                | "declaration_expression"
                | "with_statement" => return,
                "invocation_expression" | "array_access_expression" => {
                    if let Some((receiver, name, arity)) = self.bg_net_site(n, vb) {
                        calls.push((n, norm(receiver), name, arity));
                    }
                }
                _ => {}
            }
            pending.extend(n.named_children(&mut n.walk()));
        }
        for (site, receiver, name, arity) in calls {
            if !blocked.contains(&receiver) {
                self.bg_net_ref(row, 174, site, &format!("{receiver}.{name}/{arity}"));
            }
        }
    }

    fn bg_net_site(&self, node: Node<'t>, vb: bool) -> Option<(&'t str, &'t str, usize)> {
        let member = node
            .child_by_field_name("function")
            .or_else(|| node.child_by_field_name("array"))?;
        if member.kind() != "member_access_expression" {
            return None;
        }
        let ident = |field: &str| {
            let id = member.child_by_field_name(field)?;
            let s = self.text(id);
            (id.kind() == "identifier" && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_'))
                .then_some(s)
        };
        let receiver = ident(if vb { "object" } else { "expression" })?;
        let name = ident(if vb { "member" } else { "name" })?;
        let arity = if node.kind() == "array_access_expression" {
            node.children_by_field_name("indices", &mut node.walk())
                .count()
        } else {
            let args = node.child_by_field_name("arguments")?;
            let count = args
                .named_children(&mut args.walk())
                .filter(|n| n.kind() != "comment")
                .count();
            count
        };
        Some((receiver, name, arity))
    }
}
