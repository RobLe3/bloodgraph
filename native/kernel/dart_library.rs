// Keep only unambiguous syntactic facts. The worker resolves them against
// the transaction's file manifest, never the host package search path.
impl<'t> Walker<'t> {
    fn bg_directive(&self, n: Node<'t>) -> Option<String> {
        let clause = n.named_child(0)?;
        let (kind, spec) = match clause.kind() {
            "library_import" => ("import", clause.named_child(0)?),
            "library_export" => ("export", clause),
            _ => return None,
        };
        let uri = spec.named_child(0)?;
        if uri.kind() != "configurable_uri" || uri.named_child_count() != 1 {
            return None;
        }
        let text = self.text(uri);
        let path = text
            .strip_prefix('\'')
            .and_then(|s| s.strip_suffix('\''))
            .or_else(|| text.strip_prefix('"')?.strip_suffix('"'))?;
        if path.is_empty()
            || !path
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"./_:-".contains(&b))
        {
            return None;
        }
        let mut prefix = "-";
        let mut filters = String::new();
        for c in spec.named_children(&mut spec.walk()).skip(1) {
            match c.kind() {
                "identifier" if kind == "import" && prefix == "-" => prefix = self.text(c),
                "combinator" => {
                    let op = if self.text(c).starts_with("show") {
                        '+'
                    } else if self.text(c).starts_with("hide") {
                        '-'
                    } else {
                        return None;
                    };
                    let mut names = Vec::new();
                    for id in c.named_children(&mut c.walk()) {
                        if id.kind() != "identifier" {
                            return None;
                        }
                        names.push(self.text(id));
                    }
                    if names.is_empty() {
                        return None;
                    }
                    filters.push(' ');
                    filters.push(op);
                    filters.push_str(&names.join(","));
                }
                _ => return None,
            }
        }
        Some(format!("{kind} {path} {prefix}{filters}"))
    }

    fn bg_apply(&self, n: Node<'t>) -> Option<(String, usize)> {
        let args = n.named_child(0)?;
        if n.kind() != "selector" || args.kind() != "argument_part" || args.named_child_count() != 1
        {
            return None;
        }
        let list = args.named_child(0)?;
        if list.kind() != "arguments"
            || list
                .named_children(&mut list.walk())
                .any(|a| a.kind() != "argument")
        {
            return None;
        }
        let last = prev_named(n)?;
        let name = if last.kind() == "identifier" {
            self.text(last).to_owned()
        } else {
            let prefix = prev_named(last)?;
            let dot = last.named_child(0)?;
            let id = dot.named_child(0)?;
            if last.kind() != "selector"
                || dot.kind() != "unconditional_assignable_selector"
                || prefix.kind() != "identifier"
                || id.kind() != "identifier"
                || self.text(last) != format!(".{}", self.text(id))
            {
                return None;
            }
            format!("{}.{}", self.text(prefix), self.text(id))
        };
        Some((name, list.named_child_count()))
    }

    // A parameter may identify a declared instance method, but cannot
    // be used as an import prefix. Keep only direct, non-nullable types.
    fn bg_param_types(&self, sig: Node<'t>, params: Node<'t>) -> HashMap<&'t str, &'t str> {
        let mut types = HashMap::new();
        if sig
            .named_children(&mut sig.walk())
            .any(|n| n.kind() == "type_parameters")
        {
            return types;
        }
        let mut names = HashSet::new();
        for p in params.named_children(&mut params.walk()) {
            let Some(name) = p.child_by_field_name("name") else {
                return HashMap::new();
            };
            let id = self.text(name);
            if !names.insert(id) || p.kind() != "formal_parameter" {
                return HashMap::new();
            }
            let Some(first) = p.named_child(0) else {
                continue;
            };
            if first.kind() != "type_identifier" {
                continue;
            }
            let ty = match p.named_child_count() {
                2 => self.text(first),
                3 if p
                    .named_child(1)
                    .is_some_and(|n| n.kind() == "type_identifier") =>
                {
                    let end = p.named_child(1).unwrap();
                    let text = &self.src[first.start_byte()..end.end_byte()];
                    if text != format!("{}.{}", self.text(first), self.text(end)) {
                        continue;
                    }
                    text
                }
                _ => continue,
            };
            if !matches!(ty, "dynamic" | "void" | "Never") {
                types.insert(id, ty);
            }
        }
        types.retain(|_, ty| !names.contains(ty.split('.').next().unwrap()));
        types
    }

    fn bg_instance_method(&self, sig: Node<'t>, name: &str) -> Option<String> {
        if sig.kind() != "method_signature"
            || name.starts_with('_')
            || self.is_static_of(sig)
            || sig.parent()?.parent()?.kind() != "class_definition"
        {
            return None;
        }
        let class = self.enclosing_type_name(sig)?;
        if class.starts_with('_') || !matches!(self.bg_classes.get(class), Some(Some(_))) {
            return None;
        }
        let inner = self.inner_signature(sig);
        if inner.kind() != "function_signature" {
            return None;
        }
        let params = inner
            .named_children(&mut inner.walk())
            .find(|n| n.kind() == "formal_parameter_list")?;
        if !params
            .named_children(&mut params.walk())
            .all(|n| n.kind() == "formal_parameter")
        {
            return None;
        }
        self.resolve_body(sig)?;
        Some(format!(
            "method {class}.{name} {}",
            params.named_child_count()
        ))
    }

    fn bg_library(&mut self, root: Node<'t>) {
        if root.has_error() {
            return;
        }
        let mut facts = vec![(0, root, "unit".to_owned())];
        let mut imports = false;
        for node in root.named_children(&mut root.walk()) {
            match node.kind() {
                "part_directive" | "part_of_directive" => return,
                "class_definition" | "enum_declaration" => {
                    // A named extension can also look like a class in the
                    // symbol table. Only export names backed by type syntax.
                    if let Some(id) = node.child_by_field_name("name") {
                        facts.push((0, node, format!("type {} -", self.text(id))));
                    }
                }
                "import_or_export" => {
                    let Some(fact) = self.bg_directive(node) else {
                        return;
                    };
                    imports |= fact.starts_with("import ");
                    facts.push((0, node, fact));
                }
                _ => {}
            }
        }
        self.bg_function_values(root);
        self.bg_members(root);
        for scope in &self.value_scopes {
            let sig = scope.node;
            if let Some(method) = self.bg_instance_method(sig, &scope.name) {
                facts.push((scope.row, sig, method));
                continue;
            }
            if sig.kind() != "function_signature" || sig.parent() != Some(root) {
                continue;
            }
            let Some(body) = self.resolve_body(sig) else {
                continue;
            };
            let Some(params) = sig
                .named_children(&mut sig.walk())
                .find(|p| p.kind() == "formal_parameter_list")
            else {
                continue;
            };
            if !scope.name.starts_with('_')
                && params
                    .named_children(&mut params.walk())
                    .all(|n| n.kind() == "formal_parameter")
            {
                facts.push((
                    scope.row,
                    sig,
                    format!("fn {} {}", scope.name, params.named_child_count()),
                ));
            }
            if !imports {
                continue;
            }
            // Restrict inference to top-level function bodies. Never collapse
            // object.method, a shadowed callback or a local into an import.
            let mut blocked = HashSet::new();
            let mut sites = Vec::new();
            let mut receivers = self.bg_param_types(sig, params);
            let mut pending = vec![sig, body];
            while let Some(n) = pending.pop() {
                if matches!(
                    n.kind(),
                    "local_function_declaration"
                        | "initialized_variable_definition"
                        | "declared_identifier"
                        | "catch_clause"
                        | "assignment_expression"
                        | "for_statement"
                        | "function_expression"
                        | "lambda_expression"
                ) || n.kind().ends_with("_pattern")
                {
                    receivers.clear();
                }
                if n.kind() == "identifier" {
                    let head = next_named(n).is_some_and(|s| s.kind() == "selector");
                    if !head
                        && !n
                            .parent()
                            .is_some_and(|p| p.kind() == "unconditional_assignable_selector")
                    {
                        blocked.insert(self.text(n));
                    }
                }
                if n.kind() == "function_expression" {
                    continue;
                }
                if n.kind() == "local_function_declaration" {
                    if let Some(id) = n
                        .named_child(0)
                        .and_then(|x| x.child_by_field_name("parameters"))
                        .and_then(|x| x.child_by_field_name("name"))
                    {
                        blocked.insert(self.text(id));
                    } else {
                        sites.clear();
                        break;
                    }
                    continue;
                }
                if let Some((name, arity)) = self.bg_apply(n) {
                    sites.push((n, name, arity));
                }
                pending.extend(n.named_children(&mut n.walk()));
            }
            for (node, name, arity) in sites {
                let (head, member) = name.split_once('.').unwrap_or((&name, &name));
                if member.starts_with('_') {
                    continue;
                }
                if let Some(ty) = receivers.get(head).filter(|_| name.contains('.')) {
                    facts.push((scope.row, node, format!("receiver {ty} {member} {arity}")));
                } else if !blocked.contains(head) {
                    facts.push((scope.row, node, format!("call {name} {arity}")));
                }
            }
        }
        for (row, n, text) in facts {
            let name = self.arena.put(&text);
            self.tables.push_ref(&RefRow {
                from_idx: row,
                kind: 252,
                line: self.line_of(n),
                column: self.col_of(n),
                reference_name: name,
                candidates: NONE_STR,
                from_id_str: NONE_STR,
            });
        }
    }
}

// A function tear-off is the value of the whole expression. The generic
// candidate stream can include list call heads, repeated enclosing scopes,
// and one entry per name rather than per occurrence. Use syntax instead.
fn bg_whole_value(id: Node<'_>) -> bool {
    let Some(parent) = id.parent() else {
        return false;
    };
    let before = id.prev_sibling().map(|n| n.kind());
    let after = id.next_sibling().map(|n| n.kind());
    match parent.kind() {
        "argument" => before.is_none() && after.is_none(),
        "named_argument" => before == Some("label") && after.is_none(),
        "pair" => before == Some(":") && after.is_none(),
        "list_literal" => matches!(before, Some("[" | ",")) && matches!(after, Some("," | "]")),
        "static_final_declaration"
        | "initialized_variable_definition"
        | "initialized_identifier"
        | "assignment_expression" => before == Some("=") && after.is_none(),
        _ => false,
    }
}

impl<'t> Walker<'t> {
    fn bg_function_values(&mut self, root: Node<'t>) {
        let mut targets = HashMap::new();
        for scope in &self.value_scopes {
            if scope.node.kind() == "function_signature" && scope.node.parent() == Some(root) {
                targets
                    .entry(scope.name.as_str())
                    .and_modify(|v| *v = None)
                    .or_insert(Some(scope.row));
            }
        }
        if targets.is_empty() {
            return;
        }

        let kind = edge_kind_index("references").unwrap();
        for scope in &self.value_scopes {
            let node = scope.node;
            let mut pending = vec![node];
            match node.kind() {
                "function_signature" if node.parent() == Some(root) => {
                    let Some(body) = self.resolve_body(node) else {
                        continue;
                    };
                    pending.push(body);
                }
                "static_final_declaration"
                    if node.parent().and_then(|n| n.parent()) == Some(root) => {}
                _ => continue,
            }
            // Do not guess visibility inside a nested function or a pattern.
            // Any unclassified occurrence of a target name (including a
            // parameter or local binding) vetoes that name in this owner.
            let mut blocked = HashSet::new();
            let mut sites = Vec::new();
            let mut remaining = MAX_VALUE_REF_NODES;
            while let Some(n) = pending.pop() {
                if remaining == 0 {
                    sites.clear();
                    break;
                }
                remaining -= 1;
                if matches!(
                    n.kind(),
                    "local_function_declaration"
                        | "function_expression"
                        | "function_expression_body"
                ) {
                    sites.clear();
                    break;
                }
                if matches!(n.kind(), "identifier" | "type_identifier") {
                    let name = self.text(n);
                    if let Some(&Some(target)) = targets.get(name) {
                        if n.kind() == "identifier" && bg_whole_value(n) {
                            sites.push((name, n, target));
                        } else {
                            // A label and the head of an invocation are
                            // neither value sites nor declarations.
                            let label = n.parent().is_some_and(|p| {
                                p.kind() == "label"
                                    && p.parent().is_some_and(|a| a.kind() == "named_argument")
                            });
                            let invoked = n.kind() == "identifier"
                                && n.next_named_sibling().is_some_and(|s| {
                                    s.kind() == "selector"
                                        && s.named_child(0)
                                            .is_some_and(|a| a.kind() == "argument_part")
                                });
                            if !label && !invoked {
                                blocked.insert(name);
                            }
                        }
                    }
                }
                pending.extend(n.named_children(&mut n.walk()));
            }
            for (name, site, target_idx) in sites.into_iter().rev() {
                if blocked.contains(name) || scope.row == target_idx {
                    continue;
                }
                self.tables.push_edge(&EdgeRow {
                    source_idx: scope.row,
                    target_idx,
                    kind,
                    provenance: 0,
                    line: self.line_of(site),
                    column: self.col_of(site),
                    metadata_json: NONE_STR,
                    source_id_str: NONE_STR,
                    target_id_str: NONE_STR,
                });
            }
        }
    }
}
