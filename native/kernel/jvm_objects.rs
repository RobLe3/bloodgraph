// Build-only extension shared by the Kotlin and Scala walkers.
// Keep file and scope identity. A matching class or a method spelling
// alone is not evidence that an object owns a call.
#[derive(Default)]
struct JvmObjects<'t> {
    package: &'t str,
    imports: std::collections::HashMap<&'t str, String>,
    shadows: std::collections::HashMap<(usize, &'t str), Option<Node<'t>>>,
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

    // Keep classes in a separate namespace from companion objects.
    fn bg_jvm_type(&self, ty: &str) -> Option<String> {
        if self.bg_jvm.blocked || !bg_jvm_ident(ty) {
            return None;
        }
        let qualified = self
            .bg_jvm
            .imports
            .get(ty)
            .cloned()
            .unwrap_or_else(|| format!("{}.{ty}", self.bg_jvm.package));
        Some(format!("type:{qualified}"))
    }

    fn bg_parameter_type(&self, func: Node<'t>, param: Node<'t>) -> Option<String> {
        if param.kind() != "parameter"
            || param.parent()?.parent()?.id() != func.id()
            || self.text(param).contains("vararg")
        {
            return None;
        }
        let ty = bg_jvm_child(param, &["user_type", "type_identifier"])?;
        self.bg_jvm_type(self.text(ty))
    }

    fn bg_receiver_type(&self, func: Node<'t>, decl: Node<'t>, site: Node<'t>) -> Option<String> {
        if decl.kind() == "parameter" {
            return self.bg_parameter_type(func, decl);
        }
        // Only a preceding immutable copy directly in this function.
        let (statement, rhs) = match decl.kind() {
            "variable_declaration" => {
                let p = decl.parent()?;
                if p.kind() != "property_declaration"
                    || p.named_child_count() != 3
                    || decl.named_child_count() != 1
                    || self.text(p.named_child(0)?) != "val"
                    || p.parent()?.kind() != "statements"
                    || p.parent()?.parent()?.parent()?.id() != func.id()
                {
                    return None;
                }
                (p, p.named_child(2)?)
            }
            "val_definition"
                if decl.parent()?.kind() == "block"
                    && decl.parent()?.parent()?.id() == func.id()
                    && decl.named_child_count() == 2 =>
            {
                (decl, decl.child_by_field_name("value")?)
            }
            _ => return None,
        };
        if !matches!(rhs.kind(), "identifier" | "simple_identifier")
            || statement.end_byte() > site.start_byte()
        {
            return None;
        }
        let source = self
            .bg_jvm
            .shadows
            .get(&(func.id(), self.text(rhs)))?
            .as_ref()?;
        self.bg_parameter_type(func, *source)
    }

    fn bg_field(&mut self, owner: &str, node: Node<'t>) {
        if !self.bg_jvm_public(node) {
            return;
        }
        let (Some(key), Some(ty)) = (match node.kind() {
            "class_parameter" if node.named_child(0).is_some_and(|k| self.text(k) == "val") => (
                bg_jvm_child(node, &["simple_identifier"]),
                bg_jvm_child(node, &["user_type"]),
            ),
            "val_definition" if node.named_child_count() == 2 => {
                let Some(expr) = node.child_by_field_name("value") else {
                    return;
                };
                if expr.kind() != "instance_expression" {
                    return;
                }
                (
                    node.child_by_field_name("pattern"),
                    bg_jvm_child(expr, &["type_identifier"]),
                )
            }
            _ => return,
        }) else {
            return;
        };
        let key = self.text(key);
        if !bg_jvm_ident(key) {
            return;
        }
        if let Some(target) = self.bg_jvm_type(self.text(ty)) {
            self.bg_jvm_fact(0, 175, node, &format!("{owner}#{key} {target}"));
        }
    }

    fn bg_jvm_owner(&mut self, node: Node<'t>) {
        let Some(name) = bg_jvm_child(node, &["type_identifier", "identifier"]) else {
            return;
        };
        let name = self.text(name);
        if !bg_jvm_ident(name) {
            return;
        }
        let instance = matches!(
            node.kind(),
            "class_declaration" | "class_definition" | "trait_definition"
        );
        let prefix = if instance { "type:" } else { "" };
        let owner = format!("{prefix}{}.{name}", self.bg_jvm.package);
        self.bg_jvm_fact(0, 177, node, &owner);
        self.bg_bridge_provider(node, name);
        if node.has_error() || !self.bg_jvm_public(node) {
            return;
        }
        if instance && bg_jvm_child(node, &["type_parameters"]).is_some() {
            return;
        }
        if let Some(ctor) = bg_jvm_child(node, &["primary_constructor"]) {
            for param in ctor.named_children(&mut ctor.walk()) {
                self.bg_field(&owner, param)
            }
        }
        let Some(body) = bg_jvm_child(node, &["class_body", "template_body"]) else {
            return;
        };
        // A non-fixed signature may compete with any arity of that name.
        let mut uncertain = std::collections::HashSet::new();
        let mut candidates = Vec::new();
        for method in body.named_children(&mut body.walk()) {
            if instance && method.kind() == "val_definition" {
                self.bg_field(&owner, method);
            }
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
                let q = if matches!(node.kind(), "object_declaration" | "class_declaration") {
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
        let mut owners = Vec::new();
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
                "object_declaration" | "object_definition" | "class_declaration"
                | "class_definition" | "trait_definition"
                    if node.parent().is_some_and(|p| p.id() == root.id()) =>
                {
                    owners.push(node);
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
                        self.bg_jvm
                            .shadows
                            .entry((scope, self.text(id)))
                            .and_modify(|v| *v = None)
                            .or_insert(Some(node));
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
        // Imports may occur before the owners but are visited in reverse.
        for owner in owners {
            self.bg_jvm_owner(owner);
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
        self.bg_bridge_call(node, func);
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
        let mut cursor = node;
        let mut method = false;
        let mut explicit = None;
        let mut field = None;
        while let Some(parent) = cursor.parent() {
            let shadow = self.bg_jvm.shadows.get(&(parent.id(), recv));
            match parent.kind() {
                "function_definition" | "function_declaration" if !method => {
                    if bg_jvm_child(parent, &["type_parameters"]).is_some() {
                        return;
                    }
                    if let Some(binding) = shadow {
                        explicit =
                            binding.and_then(|decl| self.bg_receiver_type(parent, decl, node));
                        if explicit.is_none() {
                            return;
                        }
                    } else if let Some(ty) = bg_jvm_child(parent, &["receiver_type"]) {
                        field = self.bg_jvm_type(self.text(ty));
                        if field.is_none() {
                            return;
                        }
                    }
                    method = true;
                }
                _ if shadow.is_some() && explicit.is_none() => return,
                "object_declaration" | "object_definition" => {
                    if explicit.is_none() {
                        if bg_jvm_child(parent, &["delegation_specifier"]).is_some() {
                            return;
                        }
                        if let Some(base) = bg_jvm_child(parent, &["extends_clause"]) {
                            if field.is_some() || base.named_child_count() != 1 {
                                return;
                            }
                            field = base
                                .named_child(0)
                                .and_then(|n| self.bg_jvm_type(self.text(n)));
                            if field.is_none() {
                                return;
                            }
                        }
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
        let (kind, owner) = if let Some(ty) = explicit {
            (179, ty)
        } else if let Some(ty) = field {
            (176, format!("{ty}#{recv}"))
        } else {
            (
                179,
                self.bg_jvm
                    .imports
                    .get(recv)
                    .cloned()
                    .unwrap_or_else(|| format!("{}.{recv}", self.bg_jvm.package)),
            )
        };
        // Named extra nodes include comments, not actual arguments.
        let arity = args
            .named_children(&mut args.walk())
            .filter(|n| !n.is_extra())
            .count();
        self.bg_jvm_fact(
            self.top_row(),
            kind,
            node,
            &format!("{owner} {key} {arity}"),
        );
    }
}
