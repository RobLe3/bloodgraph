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

    fn bg_library(&mut self, root: Node<'t>) {
        if root.has_error() {
            return;
        }
        let mut facts = vec![(0, root, "unit".to_owned())];
        let mut imports = false;
        for node in root.named_children(&mut root.walk()) {
            match node.kind() {
                "part_directive" | "part_of_directive" => return,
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
        for scope in &self.value_scopes {
            let sig = scope.node;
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
            let mut pending = vec![sig, body];
            while let Some(n) = pending.pop() {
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
                if !blocked.contains(head) && !member.starts_with('_') {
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
