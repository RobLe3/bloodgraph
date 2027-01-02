// Build-only extension shared by the Kotlin and Scala walkers.
// Keep file and scope identity. A matching class or a method spelling
// alone is not evidence that an object owns a call.
#[derive(Default)]
struct JvmObjects<'t> {
    package: &'t str,
    imports: std::collections::HashMap<&'t str, String>,
    shadows: std::collections::HashSet<(usize, &'t str)>,
    blocked: bool,
}

fn bg_jvm_ident(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
}

fn bg_jvm_child<'t>(n: Node<'t>, kinds: &[&str]) -> Option<Node<'t>> {
    let mut walk = n.walk();
    let result = n
        .named_children(&mut walk)
        .find(|c| kinds.contains(&c.kind()));
    result
}

impl<'t> Walker<'t> {
    fn bg_jvm_fact(&mut self, from: u32, kind: u8, node: Node<'t>, value: &str) {
        self.tables.push_ref(&RefRow {
            from_idx: from,
            kind,
            line: self.line_of(node),
            column: self.col_of(node),
            reference_name: self.arena.put(value),
            candidates: NONE_STR,
            from_id_str: NONE_STR,
        });
    }

    fn bg_jvm_import(&mut self, import: Node<'t>) -> Option<()> {
        let clause = self
            .text(import)
            .trim()
            .strip_prefix("import")?
            .trim()
            .trim_end_matches(';');
        let (target, local) = if let Some((parent, rest)) = clause.split_once(".{") {
            let (name, alias) = rest.strip_suffix('}')?.split_once("=>")?;
            (format!("{parent}.{}", name.trim()), alias.trim())
        } else if let Some((path, alias)) = clause.split_once(" as ") {
            (path.trim().to_owned(), alias.trim())
        } else {
            (clause.to_owned(), clause.rsplit_once('.')?.1)
        };
        if !bg_jvm_ident(local)
            || !target.split('.').all(bg_jvm_ident)
            || local == "_"
            || target.ends_with("._")
            || self.bg_jvm.imports.insert(local, target).is_some()
        {
            return None;
        }
        Some(())
    }

    fn bg_jvm_public(&self, n: Node<'t>) -> bool {
        bg_jvm_child(n, &["modifiers"]).is_none_or(|m| self.text(m).trim() == "public")
    }

    fn bg_jvm_owner(&mut self, node: Node<'t>) {
        let Some(name) = bg_jvm_child(node, &["type_identifier", "identifier"]) else {
            return;
        };
        let name = self.text(name);
        if !bg_jvm_ident(name) {
            return;
        }
        let owner = format!("{}.{name}", self.bg_jvm.package);
        self.bg_jvm_fact(0, 177, node, &owner);
        if node.has_error() || !self.bg_jvm_public(node) {
            return;
        }
        let Some(body) = bg_jvm_child(node, &["class_body", "template_body"]) else {
            return;
        };
        // A non-fixed signature may compete with any arity of that name.
        let mut uncertain = std::collections::HashSet::new();
        let mut candidates = Vec::new();
        for method in body.named_children(&mut body.walk()) {
            if !matches!(
                method.kind(),
                "function_declaration" | "function_definition"
            ) {
                continue;
            }
            let Some(id) = bg_jvm_child(method, &["simple_identifier", "identifier"]) else {
                continue;
            };
            let key = self.text(id);
            if !bg_jvm_ident(key) {
                continue;
            }
            let params: Vec<_> = method
                .named_children(&mut method.walk())
                .filter(|n| matches!(n.kind(), "function_value_parameters" | "parameters"))
                .collect();
            if params.len() != 1
                || !self.bg_jvm_public(method)
                || bg_jvm_child(method, &["receiver_type", "type_parameters"]).is_some()
                || self.text(params[0]).contains(['=', '*'])
                || self.text(params[0]).contains("vararg")
                || params[0]
                    .named_children(&mut params[0].walk())
                    .any(|n| !n.is_extra() && n.kind() != "parameter")
            {
                uncertain.insert(key);
                continue;
            }
            let arity = params[0]
                .named_children(&mut params[0].walk())
                .filter(|n| !n.is_extra())
                .count();
            candidates.push((method, key, arity));
        }
        for (method, key, arity) in candidates {
            if !uncertain.contains(key) {
                // Kotlin includes the entire package as one namespace.
                // Scala stores object members without a package prefix.
                let q = if node.kind() == "object_declaration" {
                    format!("{}::{name}::{key}", self.bg_jvm.package)
                } else {
                    format!("{name}::{key}")
                };
                self.bg_jvm_fact(0, 178, method, &format!("{q} {owner} {key} {arity}"));
            }
        }
    }

    fn bg_jvm_scan(&mut self, root: Node<'t>) {
        let mut packages = root
            .named_children(&mut root.walk())
            .filter(|n| matches!(n.kind(), "package_header" | "package_clause"))
            .collect::<Vec<_>>();
        if packages.len() != 1 {
            return;
        }
        let Some(pkg) = bg_jvm_child(
            packages.pop().unwrap(),
            &["identifier", "package_identifier"],
        ) else {
            return;
        };
        let package = self.text(pkg);
        if !package.split('.').all(bg_jvm_ident) {
            return;
        }
        self.bg_jvm.package = package;
        self.bg_jvm.blocked = root.has_error();
        let mut todo = vec![(root, root.id())];
        while let Some((node, scope)) = todo.pop() {
            let mut inside = scope;
            match node.kind() {
                "import_declaration" | "import_header" => {
                    if scope != root.id() || self.bg_jvm_import(node).is_none() {
                        self.bg_jvm.blocked = true;
                    }
                    continue;
                }
                "object_declaration" | "object_definition"
                    if node.parent().is_some_and(|p| p.id() == root.id()) =>
                {
                    self.bg_jvm_owner(node);
                    inside = node.id();
                }
                "function_definition"
                | "function_declaration"
                | "class_declaration"
                | "class_definition"
                | "trait_definition"
                | "object_declaration"
                | "object_definition"
                | "parameter"
                | "class_parameter"
                | "val_definition"
                | "var_definition"
                | "variable_declaration"
                | "type_alias"
                | "type_definition" => {
                    if let Some(id) = bg_jvm_child(
                        node,
                        &["simple_identifier", "identifier", "type_identifier"],
                    ) {
                        self.bg_jvm.shadows.insert((scope, self.text(id)));
                    }
                    if matches!(
                        node.kind(),
                        "function_definition"
                            | "function_declaration"
                            | "class_declaration"
                            | "class_definition"
                            | "object_definition"
                            | "object_declaration"
                    ) {
                        inside = node.id();
                    }
                }
                _ => (),
            }
            todo.extend(node.named_children(&mut node.walk()).map(|n| (n, inside)));
        }
    }

    fn bg_jvm_call(&mut self, node: Node<'t>) {
        if self.bg_jvm.package.is_empty() || self.bg_jvm.blocked || node.named_child_count() != 2 {
            return;
        }
        let Some(func) = node.named_child(0) else {
            return;
        };
        if !matches!(func.kind(), "navigation_expression" | "field_expression") {
            return;
        }
        let Some((recv, key)) = self.text(func).split_once('.') else {
            return;
        };
        if !bg_jvm_ident(recv) || !bg_jvm_ident(key) {
            return;
        }
        let Some(mut args) = node.named_child(1) else {
            return;
        };
        if args.kind() == "call_suffix" && args.named_child_count() == 1 {
            args = args.named_child(0).unwrap();
        }
        if !matches!(args.kind(), "value_arguments" | "arguments") {
            return;
        }
        // No implicit receiver or inherited environment is assumed.
        let mut cursor = node;
        let mut method = false;
        while let Some(parent) = cursor.parent() {
            if self.bg_jvm.shadows.contains(&(parent.id(), recv)) {
                return;
            }
            match parent.kind() {
                "function_definition" | "function_declaration" if !method => {
                    if bg_jvm_child(parent, &["receiver_type"]).is_some() {
                        return;
                    }
                    method = true;
                }
                "object_declaration" | "object_definition" => {
                    if bg_jvm_child(parent, &["delegation_specifier", "extends_clause"]).is_some() {
                        return;
                    }
                }
                "class_body"
                | "template_body"
                | "source_file"
                | "compilation_unit"
                | "function_body"
                | "statements"
                | "block"
                | "jump_expression"
                | "return_expression"
                | "additive_expression"
                | "multiplicative_expression"
                | "infix_expression"
                | "parenthesized_expression"
                | "value_arguments"
                | "value_argument"
                | "arguments"
                | "call_suffix"
                | "call_expression"
                | "property_declaration"
                | "val_definition"
                | "var_definition" => (),
                _ => return,
            }
            cursor = parent;
        }
        if !method {
            return;
        }
        let owner = self
            .bg_jvm
            .imports
            .get(recv)
            .cloned()
            .unwrap_or_else(|| format!("{}.{recv}", self.bg_jvm.package));
        // Named extra nodes include comments, not actual arguments.
        let arity = args
            .named_children(&mut args.walk())
            .filter(|n| !n.is_extra())
            .count();
        self.bg_jvm_fact(self.top_row(), 179, node, &format!("{owner} {key} {arity}"));
    }
}
