// Build-only supplement in the pinned C/C++ walker. Preserve the actual
// function row, not a reconstruction from a file/line/name triple.
type LinkFacts<'t> = HashMap<usize, Vec<(u8, String, Node<'t>)>>;

impl<'t> Walker<'t> {
    // One literal local include or a single C++ namespace block. Never
    // expand a directive or read another file during extraction.
    fn bg_visible(&mut self, root: Node<'t>) -> LinkFacts<'t> {
        let empty = HashMap::new();
        if root.has_error() {
            return empty;
        }
        let header = self.file_path.ends_with(".h") || self.file_path.ends_with(".hpp");
        let mut nodes = root
            .named_children(&mut root.walk())
            .filter(|n| !n.is_extra())
            .collect::<Vec<_>>()
            .into_iter()
            .peekable();
        let Some(first) = nodes.peek().copied() else {
            return empty;
        };
        let mut include = None;
        let mut scope = "";
        let mut declarations = Vec::new();
        if first.kind() == "preproc_include" && !header {
            let Some(path) = first.child_by_field_name("path") else {
                return empty;
            };
            let Some(file) = self
                .text(path)
                .strip_prefix('"')
                .and_then(|s| s.strip_suffix('"'))
            else {
                return empty;
            };
            if !file.ends_with(".h") && !file.ends_with(".hpp")
                || !file
                    .bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b"-_.".contains(&c))
                || self.src.matches('#').count() != 1
                || self.src.contains('\\')
            {
                return empty;
            }
            include = Some(file);
            nodes.next();
        } else if self.src.contains('#') {
            return empty;
        }
        let Some(first) = nodes.peek().copied() else {
            return empty;
        };
        if first.kind() == "namespace_definition" && self.variant == Variant::Cpp {
            let (Some(name), Some(body)) = (
                first.child_by_field_name("name"),
                first.child_by_field_name("body"),
            ) else {
                return empty;
            };
            if name.kind() != "namespace_identifier"
                || self.text(first).trim_start().starts_with("inline")
            {
                return empty;
            }
            scope = self.text(name);
            declarations.extend(
                body.named_children(&mut body.walk())
                    .filter(|n| !n.is_extra()),
            );
            nodes.next();
        } else if header {
            declarations.extend(nodes.by_ref());
        } else if include.is_none() {
            return self.bg_linkage(root);
        }
        let mut symbols = HashMap::new();
        let mut facts = HashMap::new();
        for n in declarations {
            let Some((name, sig, arity, internal)) = self.bg_signature(n) else {
                return empty;
            };
            if internal || arity != 0 || symbols.insert(name, (sig.clone(), n)).is_some() {
                return empty;
            }
            if n.kind() == "function_definition" {
                if header {
                    return empty;
                }
                let key = include.map_or_else(|| sig.clone(), |file| format!("{sig} {file}"));
                facts.insert(n.id(), vec![(233, key, n)]);
            }
        }
        if !facts.is_empty() {
            return if nodes.peek().is_none() && facts.len() == symbols.len() {
                facts
            } else {
                empty
            };
        }
        if header {
            if nodes.peek().is_some() {
                return empty;
            }
            for (name, (sig, n)) in symbols {
                let key = if scope.is_empty() {
                    format!("{name} {sig}")
                } else {
                    format!("{scope}::{name} {sig}")
                };
                self.push_ref_at(0, &key, 193, n);
            }
            return empty;
        }
        let mut definitions = Vec::new();
        let mut defined = HashSet::new();
        for n in nodes {
            let Some((name, sig, arity, internal)) = self.bg_signature(n) else {
                return empty;
            };
            if n.kind() != "function_definition" || !defined.insert(name) {
                return empty;
            }
            if let Some(file) = include {
                if !internal && arity == 0 {
                    facts.insert(n.id(), vec![(233, format!("{sig} {file}"), n)]);
                }
            }
            definitions.push(n);
        }
        for n in definitions {
            let mut candidates = HashMap::new();
            let mut todo = vec![n];
            while let Some(part) = todo.pop() {
                if part.kind() == "call_expression" {
                    if let Some(f) = part
                        .child_by_field_name("function")
                        .filter(|f| matches!(f.kind(), "identifier" | "qualified_identifier"))
                    {
                        let name = self.text(f);
                        if !defined.contains(name) {
                            if let Some(file) = include {
                                candidates.insert(name, (file.to_owned(), 0));
                            } else if let Some(leaf) =
                                name.strip_prefix(scope).and_then(|s| s.strip_prefix("::"))
                            {
                                if let Some((sig, _)) = symbols.get(leaf) {
                                    candidates.insert(name, (sig.clone(), 0));
                                }
                            }
                        }
                    }
                }
                todo.extend(part.named_children(&mut part.walk()));
            }
            if !candidates.is_empty() {
                let mut sites = self.bg_direct_sites(n, &candidates);
                if include.is_some() {
                    for row in &mut sites {
                        row.0 = 192;
                    }
                }
                facts.entry(n.id()).or_default().extend(sites);
            }
        }
        facts
    }

    fn bg_linkage(&self, root: Node<'t>) -> LinkFacts<'t> {
        let mut facts = HashMap::new();
        if root.has_error() || self.src.contains('#') {
            return facts;
        }
        let mut seen = HashSet::new();
        let mut prototypes = HashMap::new();
        for node in root.named_children(&mut root.walk()) {
            if node.kind() == "comment" {
                continue;
            }
            // Prior declarations can change linkage. Reject the entire unit
            // if we cannot account for them, including overload sets.
            let Some((name, signature, arity, internal)) = self.bg_signature(node) else {
                return HashMap::new();
            };
            if seen.contains(name)
                || prototypes
                    .get(name)
                    .is_some_and(|(sig, _)| internal || sig != &signature)
            {
                return HashMap::new();
            }
            if node.kind() == "declaration" && !internal {
                prototypes.insert(name, (signature, arity));
                continue;
            }
            seen.insert(name);
            if node.kind() == "declaration" {
                continue;
            }
            prototypes.remove(name);
            let mut rows = vec![(if internal { 235 } else { 233 }, signature, node)];
            if !prototypes.is_empty() {
                rows.extend(self.bg_direct_sites(node, &prototypes));
            }
            facts.insert(node.id(), rows);
        }
        facts
    }

    fn bg_signature(&self, node: Node<'t>) -> Option<(&'t str, String, usize, bool)> {
        if !matches!(node.kind(), "declaration" | "function_definition") {
            return None;
        }
        let mut internal = false;
        let mut storage = false;
        let ty = node.child_by_field_name("type")?;
        let decl = node.child_by_field_name("declarator")?;
        let body = node.child_by_field_name("body");
        if ty.kind() != "primitive_type"
            || decl.kind() != "function_declarator"
            || body.is_some_and(|b| b.kind() != "compound_statement")
        {
            return None;
        }
        for part in node.named_children(&mut node.walk()) {
            if part.id() == ty.id()
                || part.id() == decl.id()
                || Some(part.id()) == body.map(|b| b.id())
                || part.kind() == "comment"
            {
                continue;
            }
            if storage || part.kind() != "storage_class_specifier" {
                return None;
            }
            storage = true;
            match self.text(part) {
                "static" => internal = true,
                "extern" => (),
                _ => return None,
            }
        }
        let id = decl.child_by_field_name("declarator")?;
        let params = decl.child_by_field_name("parameters")?;
        if id.kind() != "identifier" || decl.named_child_count() != 2 {
            return None;
        }
        let mut parts = Vec::new();
        for param in params.named_children(&mut params.walk()) {
            if param.kind() != "parameter_declaration" {
                return None;
            }
            let t = param.child_by_field_name("type")?;
            let binding = param.child_by_field_name("declarator");
            if t.kind() != "primitive_type"
                || binding.is_some_and(|b| b.kind() != "identifier")
                || param.named_child_count() != 1 + usize::from(binding.is_some())
            {
                return None;
            }
            if self.text(t) == "void" {
                if binding.is_some() || params.named_child_count() != 1 {
                    return None;
                }
            } else {
                parts.push(self.text(t));
            }
        }
        // In older C standards () isn't a prototype. Ellipses may be
        // anonymous tokens and must never be treated as fixed arity.
        if (self.variant == Variant::C && params.named_child_count() == 0)
            || self.text(params).contains("...")
        {
            return None;
        }
        Some((
            self.text(id),
            format!("{}({})", self.text(ty), parts.join(",")),
            parts.len(),
            internal,
        ))
    }

    fn bg_direct_sites(
        &self,
        node: Node<'t>,
        prototypes: &HashMap<&'t str, (String, usize)>,
    ) -> Vec<(u8, String, Node<'t>)> {
        let mut masked = HashSet::new();
        let mut sites = Vec::new();
        let mut todo = vec![(node, true)];
        while let Some((part, mut evaluated)) = todo.pop() {
            match part.kind() {
                "lambda_expression" | "class_specifier" | "struct_specifier"
                | "union_specifier" | "enum_specifier" | "using_declaration"
                | "type_definition" | "alias_declaration" => return vec![],
                "function_definition" if part.id() != node.id() => return vec![],
                // Some grammar revisions parse noexcept and typeid as calls.
                // Neither evaluates a scalar-returning operand here.
                "call_expression"
                    if self.variant == Variant::Cpp
                        && part
                            .child_by_field_name("function")
                            .is_some_and(|f| matches!(self.text(f), "noexcept" | "typeid")) =>
                {
                    evaluated = false
                }
                "if_statement"
                    if (0..part.child_count())
                        .any(|i| part.child(i).is_some_and(|n| n.kind() == "constexpr")) =>
                {
                    evaluated = false
                }
                "static_assert_declaration"
                | "sizeof_expression"
                | "alignof_expression"
                | "decltype"
                | "noexcept_expression"
                | "requires_expression"
                | "typeid_expression"
                | "generic_expression" => evaluated = false,
                "identifier" | "qualified_identifier"
                    if prototypes.contains_key(self.text(part)) =>
                {
                    // sizeof(ns::fn()) may be parsed as a type, not a call.
                    // It cannot declare or shadow that namespace member.
                    if !evaluated && part.kind() == "qualified_identifier" {
                        continue;
                    }
                    let name = self.text(part);
                    let Some(call) = part.parent().filter(|n| {
                        n.kind() == "call_expression"
                            && n.child_by_field_name("function").map(|f| f.id()) == Some(part.id())
                    }) else {
                        // This includes parameters and local pointer variables.
                        masked.insert(name);
                        continue;
                    };
                    let (sig, arity) = &prototypes[name];
                    if evaluated
                        && call.child_by_field_name("arguments").is_some_and(|a| {
                            a.named_children(&mut a.walk())
                                .filter(|n| n.kind() != "comment")
                                .count()
                                == *arity
                        })
                    {
                        sites.push((name, sig, call));
                    }
                }
                _ => (),
            }
            todo.extend(
                part.named_children(&mut part.walk())
                    .map(|n| (n, evaluated)),
            );
        }
        sites
            .into_iter()
            .filter(|(name, _, _)| !masked.contains(name))
            .map(|(name, sig, call)| (234, format!("{name} {sig}"), call))
            .collect()
    }
}

// The C++ grammar parses an unbraced linkage body as a declaration,
// even for a typedef. Only retry actual linkage nodes. Keep line and
// byte positions so the walker can still slice the original source.
fn bg_cpp_aliases(
    parser: &mut Parser,
    tree: &crate::tree::Tree,
    source: &str,
) -> Option<crate::tree::Tree> {
    let root = tree.root_node();
    let mut aliases = Vec::new();
    let mut copy = None;
    for item in root.named_children(&mut root.walk()) {
        if item.kind() != "linkage_specification" {
            continue;
        }
        let value = item.child_by_field_name("value")?;
        let body = item.child_by_field_name("body")?;
        if body.kind() != "declaration"
            || !matches!(&source[value.byte_range()], "\"C\"" | "\"C++\"")
        {
            continue;
        }
        let word = source[body.byte_range()]
            .split(|c: char| c.is_ascii_whitespace() || c == '/')
            .next()?;
        let kind = match word {
            "using" => "alias_declaration",
            "typedef" => "type_definition",
            _ => continue,
        };
        let offset = item.start_byte();
        if !source[offset..].starts_with("extern") {
            return None;
        }
        let buf = copy.get_or_insert_with(|| source.as_bytes().to_vec());
        buf[offset..offset + 6].fill(b' ');
        buf[value.byte_range()].fill(b' ');
        aliases.push((body.byte_range(), kind));
    }
    let text = String::from_utf8(copy?).ok()?;
    let retry = crate::tree::parse(parser, &text, "cpp").ok()?;
    let top = retry.root_node();
    if top.has_error() {
        return None;
    }
    let mut pending = aliases.into_iter().peekable();
    for item in top.named_children(&mut top.walk()) {
        if let Some((span, kind)) = pending.peek() {
            if item.byte_range() == *span && item.kind() == *kind {
                pending.next();
            }
        }
    }
    pending.next().is_none().then_some(retry)
}

// Direct file declarations only. Use declarator fields, never descend
// through the initializer, argument list, template arguments or array size.
fn bg_cpp_variable(mut part: Node<'_>) -> Option<Node<'_>> {
    if part.kind() == "init_declarator" {
        part = part.child_by_field_name("declarator")?;
    }
    if part.kind() == "function_declarator" {
        // (*p)(int) is a pointer variable. f(int), *f(int) and
        // (*f())(int) are functions, not variables.
        let group = part.child_by_field_name("declarator")?;
        if group.kind() != "parenthesized_declarator" || group.named_child_count() != 1 {
            return None;
        }
        part = group.named_child(0)?;
        if part.kind() != "pointer_declarator" {
            return None;
        }
    }
    loop {
        part = match part.kind() {
            "identifier" => return Some(part),
            "pointer_declarator" | "array_declarator" => part.child_by_field_name("declarator")?,
            "reference_declarator" if part.named_child_count() == 1 => part.named_child(0)?,
            _ => return None,
        };
    }
}

impl<'t> Walker<'t> {
    fn bg_cpp_variables(&mut self, node: Node<'t>) {
        if self.variant != Variant::Cpp
            || node.has_error()
            || !node.parent().is_some_and(|p| p.kind() == "translation_unit")
        {
            return;
        }
        for child in node.named_children(&mut node.walk()) {
            if child.kind() == "identifier" {
                continue; // already handled by the regular walker
            }
            let Some(id) = bg_cpp_variable(child) else { continue };
            let name = self.text(id);
            let extra = Extra {
                docstring: preceding_docstring(node, self.src),
                is_exported: Some(false),
                ..Extra::default()
            };
            if let Some(row) = self.create_node("variable", name, id, extra) {
                // A stored value does not identify a runtime callee.
                self.push_ref_at(row, name, 205, id);
            }
        }
    }
}
