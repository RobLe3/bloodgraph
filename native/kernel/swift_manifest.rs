// Package.swift is executable Swift. Accept only the complete literal shape
// of simple SwiftPM manifests. Never evaluate project code or a plugin.
impl<'t> Walker<'t> {
    fn bg_manifest(&mut self, root: Node<'t>) {
        if self.tree_has_error || self.file_path.rsplit('/').next() != Some("Package.swift") {
            return;
        }
        if let Some(targets) = self.bg_literal_targets(root) {
            for (target, independent) in targets {
                self.push_ref_at(0, target, if independent { 195 } else { 197 }, root);
            }
        }
    }

    fn bg_literal_targets(&self, root: Node<'t>) -> Option<Vec<(&'t str, bool)>> {
        let version = self
            .src
            .lines()
            .next()?
            .strip_prefix("//")?
            .trim()
            .strip_prefix("swift-tools-version:")?
            .trim();
        if !version.starts_with("5.") && !version.starts_with("6.") {
            return None;
        }
        if version.split('.').any(|p| p.parse::<u32>().is_err()) {
            return None;
        }
        let children = |n: Node<'t>| {
            n.named_children(&mut n.walk())
                .filter(|c| !c.is_extra())
                .collect::<Vec<_>>()
        };
        let literal = |n: Node<'t>| {
            if n.kind() != "line_string_literal" {
                return None;
            }
            let value = self.text(n).strip_prefix('"')?.strip_suffix('"')?;
            (!value.is_empty()
                && value
                    .chars()
                    .all(|c| c == '_' || c == '-' || c.is_ascii_alphanumeric()))
            .then_some(value)
        };
        let call = |n: Node<'t>| {
            let parts = children(n);
            let [head, suffix] = parts.as_slice() else {
                return None;
            };
            if n.kind() != "call_expression"
                || suffix.kind() != "call_suffix"
                || suffix.named_child_count() != 1
            {
                return None;
            }
            let args = suffix.named_child(0)?;
            if args.kind() != "value_arguments" {
                return None;
            }
            let mut fields = HashMap::new();
            for a in children(args) {
                let key = a
                    .child_by_field_name("name")
                    .map(|v| self.text(v))
                    .unwrap_or("");
                if a.kind() != "value_argument"
                    || fields
                        .insert(key, a.child_by_field_name("value")?)
                        .is_some()
                {
                    return None;
                }
            }
            Some((self.text(*head), fields))
        };
        let array = |n: Node<'t>| (n.kind() == "array_literal").then(|| children(n));
        let strings = |n: Node<'t>| {
            array(n)?
                .into_iter()
                .map(literal)
                .collect::<Option<Vec<_>>>()
        };
        let items = children(root);
        let [import, decl] = items.as_slice() else {
            return None;
        };
        if self.text(*import) != "import PackageDescription"
            || decl.kind() != "property_declaration"
            || self.text(decl.child_by_field_name("name")?) != "package"
            || !self.text(*decl).starts_with("let ")
        {
            return None;
        }
        let ("Package", mut package) = call(decl.child_by_field_name("value")?)? else {
            return None;
        };
        literal(package.remove("name")?)?;
        if let Some(products) = package.remove("products") {
            for product in array(products)? {
                let (".library" | ".executable", mut args) = call(product)? else {
                    return None;
                };
                literal(args.remove("name")?)?;
                strings(args.remove("targets")?)?;
                if !args.is_empty() {
                    return None;
                }
            }
        }
        let targets = array(package.remove("targets")?)?;
        if !package.is_empty() {
            return None;
        }
        let mut names = HashSet::new();
        let mut result = Vec::new();
        for entry in targets {
            let (kind, mut args) = call(entry)?;
            let name = literal(args.remove("name")?)?;
            if !names.insert(name) {
                return None;
            }
            let independent = match args.remove("dependencies") {
                Some(deps) => strings(deps)?.is_empty(),
                None => true,
            };
            if let Some(settings) = args.remove("swiftSettings") {
                for setting in array(settings)? {
                    let (".enableUpcomingFeature", mut option) = call(setting)? else {
                        return None;
                    };
                    literal(option.remove("")?)?;
                    if !option.is_empty() {
                        return None;
                    }
                }
            }
            // path, sources, exclude, plugins and indirect expressions
            // all invalidate the proof, not just this individual entry.
            if !args.is_empty() {
                return None;
            }
            match kind {
                ".target" | ".executableTarget" => result.push((name, independent)),
                ".testTarget" => (),
                _ => return None,
            }
        }
        Some(result)
    }
}
