// An ordinary expression can have the spelling of a provider. Preserve
// the syntactic role separately: a declaration, a selection, or neither.
impl<'t> Walker<'t> {
    fn bg_provider(
        &mut self,
        node: Node<'t>,
        row: u32,
        block: &str,
        labels: &[&str],
        body: Option<Node<'t>>,
    ) {
        if self.is_tfvars
            || self
                .file_path
                .rsplit_once('.')
                .is_some_and(|(_, ext)| ext.eq_ignore_ascii_case("tfvars"))
            || node.has_error()
            || !node
                .parent()
                .and_then(|p| p.parent())
                .is_some_and(|p| p.kind() == "config_file")
        {
            return;
        }
        let key = match (block, labels.len()) {
            ("provider", 1) => "alias",
            ("resource" | "data", 2) => "provider",
            ("module", 1) => "providers",
            _ => return,
        };
        let mut selected = None;
        if let Some(body) = body {
            for attr in self.named_children(body) {
                if attr.kind() == "attribute"
                    && self
                        .first_named(attr, "identifier")
                        .is_some_and(|n| self.text(n) == key)
                {
                    if selected.replace(attr).is_some() {
                        return;
                    }
                }
            }
        }
        if block == "provider" {
            let name = labels[0];
            if !bg_provider_name(name) {
                return;
            }
            let mut addr = format!(":tf_config:provider.{name}");
            if let Some(attr) = selected {
                let Some(expr) = self.first_named(attr, "expression") else {
                    return;
                };
                let Some(alias) = self
                    .text(expr)
                    .strip_prefix('"')
                    .and_then(|s| s.strip_suffix('"'))
                else {
                    return;
                };
                if !bg_provider_id(alias) {
                    return;
                }
                addr.push('.');
                addr.push_str(alias);
            }
            self.push_ref(row, &self.pending_at(addr, "references", node));
            return;
        }
        let Some(attr) = selected else {
            return;
        };
        let Some(expr) = self.first_named(attr, "expression") else {
            return;
        };
        if block != "module" {
            if let Some(name) = self.bg_selection(expr) {
                self.push_ref(
                    row,
                    &self.pending_at(format!(":tf_selection:provider.{name}"), "references", attr),
                );
            }
            return;
        }

        // Child keys designate slots, not providers in this directory.
        // Never descend into computed maps. Reject the entire argument on
        // a duplicate slot or an invalid pair, rather than picking a subset.
        let Some(object) = self
            .first_named(expr, "collection_value")
            .and_then(|c| self.first_named(c, "object"))
        else {
            return;
        };
        if self.text(object) != self.text(expr) {
            return;
        }
        let mut slots = std::collections::HashSet::new();
        let mut sites = Vec::new();
        for entry in self.named_children(object) {
            if entry.kind() != "object_elem" {
                continue;
            }
            let Some(slot) = entry
                .child_by_field_name("key")
                .and_then(|n| self.bg_selection(n))
            else {
                return;
            };
            if !slots.insert(slot) {
                return;
            }
            let Some(name) = entry
                .child_by_field_name("val")
                .and_then(|n| self.bg_selection(n))
            else {
                return;
            };
            sites.push(self.pending_at(
                format!(":tf_selection:provider.{name}"),
                "references",
                entry,
            ));
        }
        for site in sites {
            self.push_ref(row, &site);
        }
    }

    fn bg_selection(&self, expr: Node<'t>) -> Option<String> {
        let mut expr = expr;
        let mut nodes = self.named_children(expr);
        loop {
            nodes.retain(|n| n.kind() != "comment");
            let [inner] = nodes.as_slice() else {
                break;
            };
            if inner.kind() != "expression"
                || !self.text(expr).starts_with('(')
                || !self.text(expr).ends_with(')')
            {
                break;
            }
            expr = *inner;
            nodes = self.named_children(expr);
        }
        // Terraform also accepts deprecated, plain quoted traversals.
        // No interpolation, escapes, or evaluation.
        if let Some(value) = self
            .text(expr)
            .strip_prefix('"')
            .and_then(|s| s.strip_suffix('"'))
        {
            let (name, alias) = value
                .split_once('.')
                .map_or((value, None), |(n, a)| (n, Some(a)));
            return (bg_provider_name(name) && alias.map_or(true, bg_provider_id))
                .then(|| value.to_owned());
        }
        let root = *nodes.first()?;
        if root.kind() != "variable_expr" || !bg_provider_name(self.text(root)) {
            return None;
        }
        match nodes.as_slice() {
            [_] => Some(self.text(root).to_owned()),
            [_, attr] if attr.kind() == "get_attr" => {
                let alias = self.text(self.first_named(*attr, "identifier")?);
                bg_provider_id(alias).then(|| format!("{}.{alias}", self.text(root)))
            }
            _ => None,
        }
    }
}

fn bg_provider_id(text: &str) -> bool {
    let mut bytes = text.bytes();
    bytes
        .next()
        .is_some_and(|c| c.is_ascii_alphabetic() || c == b'_')
        && bytes.all(|c| c.is_ascii_alphanumeric() || matches!(c, b'_' | b'-'))
}

// Conservative ASCII subset of normalized provider local names, not aliases.
fn bg_provider_name(name: &str) -> bool {
    name.as_bytes().first().is_some_and(u8::is_ascii_lowercase)
        && name
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
        && !name.ends_with('-')
        && !name.contains("--")
}
