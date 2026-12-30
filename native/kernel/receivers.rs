// Compiled inside the pinned walker. Keep this table per file, never across
// edits. A function's row alone cannot distinguish two block-scoped locals.
#[derive(Clone, Copy)]
pub(super) enum Init<'t> {
    New(&'t str),
    CapturedNew(&'t str),
    Declared(&'t str),
    Factory(usize, &'t str),
    FactoryStep(usize, &'t str, &'t str),
    Coalesce(&'t str, &'t str),
}

pub(super) type Locals<'t> = std::collections::HashMap<&'t str, Option<(usize, Init<'t>)>>;

impl<'t> Walker<'t> {
    // Display signatures omit generic binders. Never interpret a type
    // parameter as a concrete class with the same spelling.
    fn flag_generic_result(&mut self, node: Node<'t>, row: u32) {
        let Some(ret) = node.child_by_field_name("return_type") else {
            return;
        };
        let ty = self.text(ret).trim_start_matches(':').trim();
        let ty = match ty.split_once('|') {
            Some((head, tail)) if matches!(tail.trim(), "null" | "undefined") => head.trim(),
            _ => ty,
        };
        if ty.is_empty() || !ty.chars().all(|c| c.is_alphanumeric() || c == '_') {
            return;
        }
        let mut scope = Some(node);
        while let Some(n) = scope {
            if n.child_by_field_name("type_parameters").is_some() {
                self.push_ref(row, ty, 210, ret);
                return;
            }
            scope = n.parent();
        }
    }

    fn initializer(&self, value: Node<'t>) -> Option<Init<'t>> {
        let ident = |field: &str| {
            value
                .child_by_field_name(field)
                .filter(|n| n.kind() == "identifier")
                .map(|n| self.text(n))
        };
        match value.kind() {
            "new_expression" => Some(Init::New(ident("constructor")?)),
            "call_expression" => {
                let f = value.child_by_field_name("function")?;
                let name = self.text(f);
                if f.kind() == "member_expression" {
                    let obj = f.child_by_field_name("object")?;
                    if obj.kind() == "call_expression" {
                        let head = obj.child_by_field_name("function")?;
                        let method = f.child_by_field_name("property")?;
                        if head.kind() != "identifier"
                            || method.kind() != "property_identifier"
                            || head.start_position().row != method.start_position().row
                        {
                            return None;
                        }
                        return Some(Init::FactoryStep(
                            head.start_position().row + 1,
                            self.text(head),
                            self.text(method),
                        ));
                    }
                }
                if matches!(f.kind(), "identifier" | "member_expression")
                    && name.split('.').all(|part| {
                        !part.is_empty() && part.chars().all(|c| c.is_alphanumeric() || c == '_')
                    })
                {
                    Some(Init::Factory(f.start_position().row + 1, name))
                } else {
                    None
                }
            }
            "binary_expression" if value.child_by_field_name("operator")?.kind() == "??" => {
                Some(Init::Coalesce(ident("left")?, ident("right")?))
            }
            _ => None,
        }
    }

    // Keep an explicit static contract distinct from a constructor. Only
    // the resolver decides whether this annotation has one nominal owner.
    fn declaration(&mut self, binding: Node<'t>) -> Option<Init<'t>> {
        let annotation = binding.child_by_field_name("type")?;
        self.typed_binding(binding, annotation)
    }

    fn flag_getter_result(&mut self, node: Node<'t>, row: u32) {
        let Some(ret) = node.child_by_field_name("return_type") else {
            return;
        };
        if !self.variant.is_ts()
            || !node
                .children(&mut node.walk())
                .any(|child| child.kind() == "get")
            || self.is_static(node).unwrap_or(false)
        {
            return;
        }
        if let Some(Init::Declared(ty)) = self.typed_binding(node, ret) {
            self.push_ref(row, ty, 211, ret);
        }
    }

    fn typed_binding(&mut self, binding: Node<'t>, annotation: Node<'t>) -> Option<Init<'t>> {
        let ty = self.text(annotation).strip_prefix(':')?.trim();
        if ty.len() > 256
            || !ty.chars().all(|c| {
                c.is_alphanumeric()
                    || c.is_whitespace()
                    || matches!(c, '_' | '$' | '.' | '|' | '<' | '>' | ',')
            })
        {
            return None;
        }
        let name = ty
            .split('|')
            .map(str::trim)
            .find(|v| !matches!(*v, "null" | "undefined"))?
            .split(['<', '.'])
            .next()?
            .trim();
        let mut scope = binding.parent();
        while let Some(node) = scope {
            if let Some(params) = node.child_by_field_name("type_parameters") {
                if params.named_children(&mut params.walk()).any(|p| {
                    p.child_by_field_name("name")
                        .is_some_and(|n| self.text(n) == name)
                }) {
                    return None;
                }
            }
            if node.kind() == "statement_block" {
                // A large function can contain thousands of bindings. Inspect
                // its type declarations once, not once for every annotation.
                let src = self.src;
                let masks = self.bg_type_masks.entry(node.id()).or_insert_with(|| {
                    node.named_children(&mut node.walk())
                        .filter(|stmt| {
                            matches!(
                                stmt.kind(),
                                "class_declaration"
                                    | "abstract_class_declaration"
                                    | "interface_declaration"
                                    | "type_alias_declaration"
                                    | "enum_declaration"
                                    | "internal_module"
                            )
                        })
                        .filter_map(|stmt| stmt.child_by_field_name("name"))
                        .map(|n| &src[n.byte_range()])
                        .collect()
                });
                if masks.contains(name) {
                    return None;
                }
            }
            scope = node.parent();
        }
        Some(Init::Declared(ty))
    }

    // Named functions have a stored signature. Anonymous callbacks can
    // share a row with an outer function, but never share its parameters.
    fn stored_signature(&self, owner: Node<'t>) -> bool {
        // Value scopes are appended in node creation (row) order.
        let Ok(i) = self
            .value_scopes
            .binary_search_by_key(&self.top_row(), |v| v.row)
        else {
            return false;
        };
        let anchor = self.value_scopes[i].node;
        anchor == owner
            || (anchor.kind() == "variable_declarator"
                && anchor.child_by_field_name("value") == Some(owner))
    }

    // Some(None) is a shadow, not permission to try a more distant scope.
    fn captured_argument(&self, owner: Node<'t>, name: &str) -> Option<Option<Node<'t>>> {
        if owner
            .child_by_field_name("name")
            .is_some_and(|n| self.text(n) == name)
            || owner
                .child_by_field_name("parameter")
                .is_some_and(|n| self.text(n) == name)
        {
            return Some(None);
        }
        let params = owner.child_by_field_name("parameters")?;
        for param in params.named_children(&mut params.walk()) {
            if param.kind() == "comment" {
                continue;
            }
            let Some(pattern) = param.child_by_field_name("pattern") else {
                return Some(None);
            };
            let key = self.text(pattern);
            if pattern.kind() == "identifier" {
                if key == name {
                    return Some(Some(param));
                }
            } else if key
                .split(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '$'))
                .any(|part| part == name)
            {
                return Some(None);
            }
        }
        None
    }

    fn block_locals(&mut self, block: Node<'t>) -> Locals<'t> {
        let mut locals = Locals::new();
        for stmt in block.named_children(&mut block.walk()) {
            match stmt.kind() {
                "class_declaration" | "function_declaration" => {
                    if let Some(name) = stmt.child_by_field_name("name") {
                        locals.insert(self.text(name), None);
                    }
                }
                "lexical_declaration" | "variable_declaration" => {
                    for binding in stmt.named_children(&mut stmt.walk()) {
                        let Some(name) = binding.child_by_field_name("name") else {
                            continue;
                        };
                        if name.kind() != "identifier" {
                            for key in self
                                .text(name)
                                .split(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '$'))
                            {
                                if !key.is_empty() {
                                    locals.insert(key, None);
                                }
                            }
                            continue;
                        }
                        let init = if binding.child_by_field_name("type").is_some() {
                            self.declaration(binding)
                        } else {
                            binding
                                .child_by_field_name("value")
                                .filter(|_| stmt.child(0).is_some_and(|tok| tok.kind() == "const"))
                                .and_then(|value| self.initializer(value))
                        }
                        .map(|init| (binding.end_byte(), init));
                        locals
                            .entry(self.text(name))
                            .and_modify(|v| *v = None)
                            .or_insert(init);
                    }
                }
                _ => {}
            }
        }
        locals
    }

    // Cross a loop only if every loop binding has a distinct simple name.
    // Unknown patterns, incomplete headers and assignments stay opaque.
    fn disjoint_loop(&self, node: Node<'t>, name: &str) -> bool {
        let distinct = |id: Node<'t>| id.kind() == "identifier" && self.text(id) != name;
        if node.kind() == "for_in_statement" {
            return node.child_by_field_name("left").is_some_and(distinct)
                && node
                    .child_by_field_name("kind")
                    .is_some_and(|k| matches!(k.kind(), "const" | "let"));
        }
        let Some(init) = node.child_by_field_name("initializer") else {
            return false;
        };
        if init.kind() != "lexical_declaration" || init.has_error() {
            return false;
        }
        let mut seen = false;
        for binding in init.named_children(&mut init.walk()) {
            if binding.kind() == "comment" {
                continue;
            }
            if binding.kind() != "variable_declarator"
                || !binding.child_by_field_name("name").is_some_and(distinct)
            {
                return false;
            }
            seen = true;
        }
        seen
    }

    // Callback calls may share the initializer's graph owner. Never
    // borrow a factory edge from a different stored signature.
    fn local_receiver(&mut self, recv: Node<'t>) -> Option<Option<Init<'t>>> {
        if !self.variant.is_ts() {
            return None;
        }
        let mut p = recv;
        let mut blocks = 0;
        let mut captured = false;
        let mut loop_scope = false;
        while let Some(parent) = p.parent() {
            p = parent;
            match p.kind() {
                "statement_block" => (),
                "for_statement" | "for_in_statement" => {
                    if !self.disjoint_loop(p, self.text(recv)) {
                        return None;
                    }
                    loop_scope = true;
                    continue;
                }
                "program" | "catch_clause" | "class_body" | "switch_body" => return None,
                kind if super::is_function_type(kind) || kind == "method_definition" => {
                    if let Some(param) = self.captured_argument(p, self.text(recv)) {
                        let same = self.stored_signature(p);
                        // For a captured binding the AST still has the exact
                        // annotation even if a sibling's default is complex.
                        if captured || !same {
                            if let Some(ty) = param.and_then(|n| self.declaration(n)) {
                                return Some(Some(ty));
                            }
                        }
                        // Preserve the signature parser for object patterns.
                        // A shadow from a different signature blocks fallback.
                        return if same { None } else { Some(None) };
                    }
                    captured = true;
                    continue;
                }
                _ => continue,
            }
            blocks += 1;
            if blocks > 32 {
                return Some(None);
            }
            let key = p.id();
            if !self.bg_locals.contains_key(&key) {
                let locals = self.block_locals(p);
                self.bg_locals.insert(key, locals);
            }
            let locals = self.bg_locals.get(&key)?;
            let Some(binding) = locals.get(self.text(recv)) else {
                continue;
            };
            // The initializer of a closed-over const belongs to the outer
            // function. A callback parameter can hide the constructor at the
            // use site without affecting the earlier construction.
            if let Some((end, Init::New(class))) = *binding {
                if captured || loop_scope {
                    let owner = p.parent()?;
                    if owner.kind() != "function_declaration" {
                        return None;
                    }
                    let mut outer = owner.parent()?;
                    if outer.kind() == "export_statement" {
                        outer = outer.parent()?;
                    }
                    if outer.kind() != "program" {
                        return None;
                    }
                    return Some(
                        (end <= recv.start_byte()
                            && !locals.contains_key(class)
                            && self.captured_argument(owner, class).is_none())
                        .then_some(Init::CapturedNew(class)),
                    );
                }
            }
            let same_factory = matches!(binding, Some((_, Init::Factory(..))))
                && p.parent().is_some_and(|owner| self.stored_signature(owner));
            if !same_factory
                && (loop_scope || (captured && !matches!(binding, Some((_, Init::Declared(_))))))
            {
                return None;
            }
            return Some(binding.and_then(|(end, init)| {
                let unshadowed = match init {
                    Init::Declared(_) => true,
                    Init::New(class) => !locals.contains_key(class),
                    Init::CapturedNew(_) => false, // Never stored in the block cache.
                    Init::Factory(_, name) | Init::FactoryStep(_, name, _) => {
                        let head = name.split('.').next()?;
                        !locals.contains_key(head)
                            && p.parent().is_some_and(|owner| {
                                super::is_function_type(owner.kind())
                                    || owner.kind() == "method_definition"
                            })
                    }
                    Init::Coalesce(left, right) => {
                        !locals.contains_key(left)
                            && !locals.contains_key(right)
                            && p.parent().is_some_and(|owner| {
                                super::is_function_type(owner.kind())
                                    || owner.kind() == "method_definition"
                            })
                    }
                };
                (end <= recv.start_byte() && unshadowed).then_some(init)
            }));
        }
        None
    }
}
