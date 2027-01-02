// Explicit JVM interop facts. Do not relax ordinary language-local calls.
// Only simple package-local declarations, no imported, inherited or generic scope.
impl<'t> Walker<'t> {
    fn bg_bridge_scope(&self) -> bool {
        !self.bg_jvm.package.is_empty() && !self.bg_jvm.blocked && self.bg_jvm.imports.is_empty()
    }

    fn bg_bridge_provider(&mut self, node: Node<'t>, name: &str) -> Option<()> {
        if !self.bg_bridge_scope() || node.has_error() {
            return None;
        }
        let pkg = self.bg_jvm.package;
        let owner = format!("{pkg}.{name}");
        match node.kind() {
            "class_declaration" => {
                if !node.children(&mut node.walk()).any(|n| n.kind() == "class") {
                    return None;
                }
                let mut arity = 0;
                for child in node
                    .named_children(&mut node.walk())
                    .filter(|n| !n.is_extra())
                {
                    match child.kind() {
                        "modifiers" => {
                            if !child.named_children(&mut child.walk()).all(|n| {
                                self.text(n) == "public"
                                    || (n.kind() == "annotation"
                                        && self.text(n).strip_prefix('@').is_some_and(bg_jvm_ident))
                            }) {
                                return None;
                            }
                        }
                        "type_identifier" => (),
                        "primary_constructor" => {
                            for p in child
                                .named_children(&mut child.walk())
                                .filter(|n| !n.is_extra())
                            {
                                if p.kind() != "class_parameter"
                                    || p.named_child_count() != 3
                                    || self.text(p.named_child(0)?) != "val"
                                    || self.text(p.named_child(2)?) != "Int"
                                {
                                    return None;
                                }
                                arity += 1;
                            }
                        }
                        "class_body"
                            if !child
                                .named_children(&mut child.walk())
                                .any(|n| n.kind() == "secondary_constructor") =>
                        {
                            ()
                        }
                        _ => return None,
                    }
                }
                self.bg_jvm_fact(0, 195, node, &format!("ctor {owner} {arity}"));
            }
            "object_declaration" if self.bg_jvm_public(node) => {
                if bg_jvm_child(node, &["delegation_specifier"]).is_some() {
                    return None;
                }
                let body = bg_jvm_child(node, &["class_body"])?;
                let mut methods = std::collections::BTreeMap::new();
                for m in body.named_children(&mut body.walk()) {
                    if m.kind() != "function_declaration" {
                        continue;
                    }
                    let key = self.text(bg_jvm_child(m, &["simple_identifier"])?);
                    methods
                        .entry(key)
                        .and_modify(|v| *v = None)
                        .or_insert(Some(m));
                }
                for (key, method) in methods {
                    let Some(m) = method else { continue };
                    if !self.bg_jvm_public(m)
                        || !bg_jvm_ident(key)
                        || bg_jvm_child(m, &["receiver_type", "type_parameters"]).is_some()
                    {
                        continue;
                    }
                    let ps = bg_jvm_child(m, &["function_value_parameters"])?;
                    if ps.named_child_count() != 1 || self.text(ps).contains('=') {
                        continue;
                    }
                    let p = ps.named_child(0)?;
                    if p.kind() != "parameter" || p.named_child_count() != 2 {
                        continue;
                    }
                    let arg = self.text(p.named_child(1)?);
                    if bg_jvm_ident(arg) {
                        self.bg_jvm_fact(0, 195, m, &format!("method {owner} {key} {pkg}.{arg}"));
                    }
                }
            }
            _ => (),
        }
        Some(())
    }

    // Scala calls a Kotlin object's instance method via its JVM singleton field,
    // not as a static method. Bind only when the constructed argument is proven.
    fn bg_bridge_call(&mut self, node: Node<'t>, func: Node<'t>) -> Option<()> {
        if !self.bg_bridge_scope() || func.kind() != "field_expression" {
            return None;
        }
        let recv = func.child_by_field_name("value")?;
        if recv.kind() != "field_expression"
            || self.text(recv.child_by_field_name("field")?) != "INSTANCE"
        {
            return None;
        }
        let id = recv.child_by_field_name("value")?;
        let key = self.text(func.child_by_field_name("field")?);
        let object = self.text(id);
        if id.kind() != "identifier" || !bg_jvm_ident(object) || !bg_jvm_ident(key) {
            return None;
        }
        let args = node.child_by_field_name("arguments")?;
        let expr = args.named_child(0)?;
        if args.named_child_count() != 1
            || expr.kind() != "instance_expression"
            || expr.named_child_count() != 2
            || expr.named_child(0)?.kind() != "type_identifier"
        {
            return None;
        }
        let ty = self.text(expr.named_child(0)?);
        if !bg_jvm_ident(ty) || ty == object {
            return None;
        }
        let params = expr.child_by_field_name("arguments")?;
        for p in params.named_children(&mut params.walk()) {
            if p.kind() != "integer_literal" || self.text(p).parse::<i32>().is_err() {
                return None;
            }
        }
        let mut cursor = node;
        let mut method = false;
        while let Some(parent) = cursor.parent() {
            if [object, ty]
                .iter()
                .any(|name| self.bg_jvm.shadows.contains_key(&(parent.id(), *name)))
            {
                return None;
            }
            match parent.kind() {
                "function_definition"
                    if !method && bg_jvm_child(parent, &["type_parameters"]).is_none() =>
                {
                    method = true
                }
                "class_definition" | "object_definition"
                    if bg_jvm_child(parent, &["extends_clause", "type_parameters"]).is_none() =>
                {
                    ()
                }
                "block" | "template_body" | "compilation_unit" | "return_expression" => (),
                _ => return None,
            }
            cursor = parent;
        }
        if method {
            let pkg = self.bg_jvm.package;
            let n = params.named_child_count();
            self.bg_jvm_fact(
                self.top_row(),
                195,
                node,
                &format!("apply {pkg}.{object} {key} {pkg}.{ty} {n}"),
            );
        }
        Some(())
    }
}
