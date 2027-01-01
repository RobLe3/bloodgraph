// Build-only supplement in the pinned C/C++ walker. Preserve the actual
// function row, not a reconstruction from a file/line/name triple.
type LinkFacts<'t> = HashMap<usize, Vec<(u8, String, Node<'t>)>>;

impl<'t> Walker<'t> {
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
                "identifier" if prototypes.contains_key(self.text(part)) => {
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
