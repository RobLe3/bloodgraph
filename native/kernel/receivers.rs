// Compiled inside the pinned walker. Keep this table per file, never across
// edits. A function's row alone cannot distinguish two block-scoped locals.
#[derive(Clone, Copy)]
pub(super) enum Init<'t> {
    New(&'t str),
    CapturedNew(&'t str),
    Declared(&'t str),
    Inline(&'t str),
    Scoped(&'t str, &'t str),
    ThisField(&'t str),
    Guarded(usize, &'t str, &'t str),
    FactoryField(usize, &'t str, &'t str),
    CapturedField(usize, &'t str, &'t str, u32),
    CapturedFactory(usize, &'t str, u32),
    Awaited(usize, &'t str),
    Factory(usize, &'t str),
    FactoryStep(usize, &'t str, &'t str),
    Coalesce(&'t str, &'t str),
}

pub(super) type Locals<'t> = std::collections::HashMap<&'t str, Option<(usize, Init<'t>)>>;

impl<'t> Walker<'t> {
    // Keep field annotations with the class that owns their type namespace.
    // Ordinary constructor parameters do not create instance properties.
    fn flag_instance_fields(&mut self, node: Node<'t>, row: u32) {
        if !self.variant.is_ts() || node.kind() == "class" {
            return;
        }
        let Some(body) = node.child_by_field_name("body") else {
            return;
        };
        for field in body.named_children(&mut body.walk()) {
            if field.has_error() || self.is_static(field).unwrap_or(false) {
                continue;
            }
            let Some(name) = field.child_by_field_name("name") else {
                continue;
            };
            if matches!(
                field.kind(),
                "public_field_definition" | "property_signature"
            ) && name.kind() == "property_identifier"
            {
                self.instance_field(row, name, field);
            } else if field.kind() == "method_definition" && self.text(name) == "constructor" {
                let Some(params) = field.child_by_field_name("parameters") else {
                    continue;
                };
                for param in params.named_children(&mut params.walk()) {
                    if !param
                        .children(&mut param.walk())
                        .any(|n| matches!(n.kind(), "accessibility_modifier" | "readonly"))
                    {
                        continue;
                    }
                    if let Some(key) = param
                        .child_by_field_name("pattern")
                        .filter(|p| p.kind() == "identifier")
                    {
                        self.instance_field(row, key, param);
                    }
                }
            }
        }
    }

    fn instance_field(&mut self, row: u32, key: Node<'t>, field: Node<'t>) {
        if let Some(Init::Declared(ty)) = self.declaration(field) {
            self.push_ref(row, &format!("{} {ty}", self.text(key)), 213, key);
        }
    }

    // Keep deeper this/super paths distinct from bare names. A method
    // spelling alone is not evidence for a lexical or imported function.
    fn nested_self_path(&self, receiver: Node<'t>) -> Option<String> {
        let mut cur = receiver;
        let mut parts = Vec::new();
        while cur.kind() == "member_expression" {
            let field = cur.child_by_field_name("property")?;
            parts.push(self.text(field));
            cur = peel_receiver(cur.child_by_field_name("object")?);
        }
        if !matches!(cur.kind(), "this" | "super") || parts.len() < 2 {
            return None;
        }
        parts.push(self.text(cur));
        parts.reverse();
        Some(parts.join("."))
    }

    fn annotated_chain(&mut self, member: Node<'t>, method: &str) -> Option<String> {
        let root = member.child_by_field_name("object")?;
        let field = member.child_by_field_name("property")?;
        if root.kind() != "identifier" || field.kind() != "property_identifier" {
            return None;
        }
        let Some(binding) = self.receiver_binding(root, true) else {
            return None;
        };
        let Some(Init::Declared(ty)) = binding else {
            return Some(format!(
                "<local {}>.{}.{method}",
                self.text(root),
                self.text(field)
            ));
        };
        Some(format!("<host {ty}>.{}.{method}", self.text(field)))
    }

    // Follow binding positions only. Property keys, computed expressions
    // and initializer values are not new names in this parameter scope.
    fn parameter_pattern(
        &self,
        pattern: Node<'t>,
        name: &str,
        defaulted: bool,
        depth: u8,
    ) -> Option<u8> {
        if depth > 12 {
            return None;
        }
        let nested = |n| self.parameter_pattern(n, name, defaulted, depth + 1);
        match pattern.kind() {
            "identifier" | "shorthand_property_identifier_pattern" => {
                (self.text(pattern) == name).then_some(if defaulted { 214 } else { 215 })
            }
            "object_pattern" | "array_pattern" => {
                pattern.named_children(&mut pattern.walk()).find_map(nested)
            }
            "pair_pattern" => nested(pattern.child_by_field_name("value")?),
            "assignment_pattern" | "object_assignment_pattern" => {
                self.parameter_pattern(pattern.child_by_field_name("left")?, name, true, depth + 1)
            }
            "rest_pattern" if pattern.named_child_count() == 1 => nested(pattern.named_child(0)?),
            _ => None,
        }
    }

    // Cache only direct lexical pattern declarations per block. A
    // sibling block's names do not escape, and var needs its own
    // function-scope analysis. Never inspect a computed key for names.
    fn local_pattern_call(&mut self, scope: Node<'t>, name: &str) -> Option<Node<'t>> {
        let pattern = match scope.kind() {
            "catch_clause" => scope.child_by_field_name("parameter"),
            "for_in_statement" if scope.child_by_field_name("kind")
                .is_some_and(|k| matches!(k.kind(), "const" | "let")) =>
            {
                scope.child_by_field_name("left")
            }
            "statement_block" => {
                let patterns = self.bg_patterns.entry(scope.id()).or_insert_with(|| {
                    let mut patterns = Vec::new();
                    for stmt in scope.named_children(&mut scope.walk()) {
                        if stmt.kind() != "lexical_declaration" {
                            continue;
                        }
                        for decl in stmt.named_children(&mut stmt.walk()) {
                            if let Some(p) = decl.child_by_field_name("name").filter(|p| {
                                matches!(p.kind(), "array_pattern" | "object_pattern") && !p.has_error()
                            }) {
                                patterns.push(p);
                            }
                        }
                    }
                    patterns
                });
                if patterns.is_empty() {
                    return None;
                }
                return self.bg_patterns[&scope.id()].iter().copied().find(|&p| {
                    self.text(p).contains(name) && self.parameter_pattern(p, name, false, 0).is_some()
                });
            }
            _ => None,
        };
        pattern.filter(|&p| {
            !p.has_error() && self.parameter_pattern(p, name, false, 0).is_some()
        })
    }

    // Prove the source at the initializer, not at a later use inside a
    // closure. Neither a type annotation nor a matching filename suffices.
    fn imported_object_member(
        &self,
        pattern: Node<'t>,
        callee: Node<'t>,
    ) -> Option<String> {
        let binding = pattern.parent()?;
        let statement = binding.parent()?;
        let value = binding.child_by_field_name("value")?;
        if pattern.kind() != "object_pattern" || statement.has_error()
            || statement.child(0)?.kind() != "const" || value.kind() != "identifier"
            || binding.end_byte() > callee.start_byte()
        {
            return None;
        }
        let name = self.text(callee);
        let mut member = None;
        for part in pattern.named_children(&mut pattern.walk()) {
            let (key, local) = match part.kind() {
                "comment" => continue,
                "shorthand_property_identifier_pattern" => (part, part),
                "pair_pattern" => (
                    part.child_by_field_name("key").filter(|n| n.kind() == "property_identifier")?,
                    part.child_by_field_name("value").filter(|n| n.kind() == "identifier")?,
                ),
                _ => return None,
            };
            if self.text(local) == name && member.replace(self.text(key)).is_some() {
                return None;
            }
        }
        let member = member?;
        let alias = self.text(value);
        let block = statement.parent()?;
        let mut node = callee;
        let mut at_source = false;
        while node.kind() != "program" {
            at_source |= node == block;
            // Inside a closure, prove the local name. From its declaration
            // outwards, prove the namespace. A parameter in the closure
            // cannot change the value already captured by destructuring.
            let key = if at_source { alias } else { name };
            match node.kind() {
                "statement_block" if self.pattern_conflict(node, key) => return None,
                "for_statement" | "for_in_statement" | "catch_clause" | "switch_body"
                | "with_statement" | "internal_module" | "module" => return None,
                _ => {}
            }
            if node.child_by_field_name("name").is_some_and(|n| self.text(n) == key)
                || ["parameter", "parameters"].iter().any(|field| {
                    node.child_by_field_name(field).is_some_and(|p| Self::contains_token(self.text(p), key))
                })
                || ((super::is_function_type(node.kind()) || node.kind() == "method_definition")
                    && Self::contains_token(self.text(node), "var"))
            {
                return None;
            }
            node = node.parent()?;
        }
        if self.pattern_conflict(node, alias) {
            return None;
        }
        let mut found = false;
        for import in node.named_children(&mut node.walk()).filter(|n| n.kind() == "import_statement") {
            let Some(clause) = import.named_child(0).filter(|n| n.kind() == "import_clause") else {
                continue;
            };
            if !Self::contains_token(self.text(clause), alias) {
                continue;
            }
            if found || import.has_error()
                || import.children(&mut import.walk()).any(|n| n.kind() == "type")
                || !clause.named_children(&mut clause.walk()).any(|n| {
                    n.kind() == "namespace_import" && n.named_child(0).is_some_and(|i| self.text(i) == alias)
                })
            {
                return None;
            }
            found = true;
        }
        found.then(|| format!("{alias}.{member}"))
    }

    fn contains_token(text: &str, name: &str) -> bool {
        text.contains(name) && text.split(|c: char| !c.is_alphanumeric() && !matches!(c, '_' | '$'))
            .any(|token| token == name)
    }

    // Only a veto: an unfamiliar binding must not establish a positive
    // target. Include generators and TS declarations absent from Locals.
    fn pattern_conflict(&self, block: Node<'t>, name: &str) -> bool {
        for child in block.named_children(&mut block.walk()) {
            let decl = child.child_by_field_name("declaration").unwrap_or(child);
            if decl.child_by_field_name("name").is_some_and(|n| self.text(n) == name) {
                return true;
            }
            if matches!(decl.kind(), "lexical_declaration" | "variable_declaration")
                && decl.named_children(&mut decl.walk()).any(|n| {
                    n.child_by_field_name("name")
                        .is_some_and(|p| Self::contains_token(self.text(p), name))
                })
            {
                return true;
            }
        }
        false
    }

    // A bare call through a parameter belongs to that binding, not to
    // the same-named module declaration. A default is conditional, not
    // evidence of the actual argument. Preserve the distinction.
    fn scoped_call(&mut self, callee: Node<'t>) -> Option<(u8, String)> {
        if callee.kind() != "identifier" {
            return None;
        }
        let name = self.text(callee);
        let mut current = callee;
        while let Some(owner) = current.parent() {
            current = owner;
            let lexical = self.local_pattern_call(owner, name);
            if lexical.is_none() && !super::is_function_type(owner.kind()) && owner.kind() != "method_definition" {
                continue;
            }
            let mut slot = if lexical.is_some() { Some(216) } else { owner
                .child_by_field_name("parameter")
                .filter(|p| p.kind() == "identifier" && self.text(*p) == name)
                .map(|_| 215) };
            if let Some(params) = owner.child_by_field_name("parameters") {
                if params.has_error() {
                    return None;
                }
                if self.text(params).contains(name) {
                    for p in params.named_children(&mut params.walk()) {
                        let (key, value) = match p.kind() {
                            "required_parameter" | "optional_parameter" => (
                                p.child_by_field_name("pattern"),
                                p.child_by_field_name("value"),
                            ),
                            "assignment_pattern" => (
                                p.child_by_field_name("left"),
                                p.child_by_field_name("right"),
                            ),
                            "identifier" | "object_pattern" | "array_pattern" | "rest_pattern" => {
                                (Some(p), None)
                            }
                            _ => continue,
                        };
                        slot = key.and_then(|n| self.parameter_pattern(n, name, value.is_some(), 0));
                        if slot.is_some() {
                            break;
                        }
                    }
                }
            }
            if slot.is_some() {
                // A closer block can introduce its own callable.
                let mut scope = callee;
                while let Some(block) = scope.parent() {
                    if block == owner {
                        if let Some(target) = lexical
                            .filter(|_| owner.kind() == "statement_block")
                            .and_then(|p| self.imported_object_member(p, callee))
                        {
                            return Some((217, target));
                        }
                        return Some((slot?, name.to_owned()));
                    }
                    if block.kind() == "statement_block" {
                        if !self.bg_locals.contains_key(&block.id()) {
                            let locals = self.block_locals(block);
                            self.bg_locals.insert(block.id(), locals);
                        }
                        if self.bg_locals[&block.id()].contains_key(name) {
                            return None;
                        }
                    }
                    scope = block;
                }
                return None;
            }
            if owner.child_by_field_name("name").is_some_and(|n| self.text(n) == name) {
                return None;
            }
        }
        None
    }

    // A display signature does not establish that the declaration is
    // async. Only a nongeneric top-level function supplies this witness.
    fn flag_async_result(&mut self, node: Node<'t>, row: u32) {
        if node.kind() != "function_declaration"
            || node.has_error()
            || node.child_by_field_name("type_parameters").is_some()
            || !self.variant.is_ts()
        {
            return;
        }
        let Some(ret) = node.child_by_field_name("return_type") else {
            return;
        };
        let Some(ty) = self
            .text(ret)
            .trim_start_matches(':')
            .trim()
            .strip_prefix("Promise<")
            .and_then(|s| s.strip_suffix('>'))
            .map(str::trim)
        else {
            return;
        };
        if ty.is_empty() || ty == "Promise" || !ty.chars().all(|c| c.is_alphanumeric() || c == '_')
        {
            return;
        }
        let Some(mut outer) = node.parent() else {
            return;
        };
        if outer.kind() == "export_statement" {
            let Some(parent) = outer.parent() else { return };
            outer = parent;
        }
        // A preceding overload group has no separate runtime symbol.
        // Its selected return contract can differ from the implementation.
        let decl = node
            .parent()
            .filter(|n| n.kind() == "export_statement")
            .unwrap_or(node);
        let mut previous = decl.prev_named_sibling();
        while let Some(n) = previous {
            if n.kind() != "comment" {
                let prior = n.child_by_field_name("declaration").unwrap_or(n);
                if prior.kind() == "function_signature" {
                    return;
                }
                break;
            }
            previous = n.prev_named_sibling();
        }
        if outer.kind() == "program" && node.children(&mut node.walk()).any(|n| n.kind() == "async")
        {
            self.push_ref(row, ty, 212, ret);
        }
    }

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
            if let Some(params) = n.child_by_field_name("type_parameters") {
                // An unrelated class parameter cannot mask a named
                // return type. Unknown syntax must still block inference.
                if params.has_error()
                    || params.named_children(&mut params.walk()).any(|p| {
                        p.kind() != "comment"
                            && p.child_by_field_name("name")
                                .is_none_or(|key| self.text(key) == ty)
                    })
                {
                    self.push_ref(row, ty, 210, ret);
                    return;
                }
            }
            scope = n.parent();
        }
    }

    // A non-null assertion removes no competing runtime alternatives.
    // Preserve the inner factory's own call site; do not use peel_receiver
    // here, since it also crosses awaits, assertions and binary expressions.
    fn const_initializer(&self, value: Node<'t>) -> Option<Init<'t>> {
        if let Some(init) = self.projected_field(value) {
            return Some(init);
        }
        if value.kind() != "non_null_expression" || !self.variant.is_ts() {
            return self.initializer(value);
        }
        if value.has_error() || value.named_child_count() != 1 {
            return None;
        }
        let mut inner = value.named_child(0)?;
        while inner.kind() == "parenthesized_expression" && inner.named_child_count() == 1 {
            inner = inner.named_child(0)?;
        }
        if inner.kind() != "call_expression" {
            return None;
        }
        self.initializer(inner).filter(|init| matches!(init, Init::Factory(..)))
    }

    fn initializer(&self, value: Node<'t>) -> Option<Init<'t>> {
        let ident = |field: &str| {
            value
                .child_by_field_name(field)
                .filter(|n| n.kind() == "identifier")
                .map(|n| self.text(n))
        };
        match value.kind() {
            "await_expression" if value.named_child_count() == 1 && !value.has_error() => {
                let inner = value.named_child(0)?;
                if inner.kind() != "call_expression" {
                    return None;
                }
                let Init::Factory(line, name) = self.initializer(inner)? else {
                    return None;
                };
                Some(Init::Awaited(line, name))
            }
            "member_expression"
                if value.child_by_field_name("object")?.kind() == "this" && !value.has_error() =>
            {
                let key = value.child_by_field_name("property")?;
                (key.kind() == "property_identifier").then(|| Init::ThisField(self.text(key)))
            }
            "new_expression" => {
                let name = ident("constructor")?;
                // Check the constructor where the value was created.
                // A later catch binding can mask the class, but cannot
                // change the constructor of an existing instance.
                let mut scope = value;
                while let Some(parent) = scope.parent() {
                    if parent.kind() == "catch_clause"
                        && (parent.has_error()
                            || parent.child_by_field_name("parameter").is_some_and(|pattern| {
                                !self.disjoint_pattern(pattern, name, 0)
                            }))
                    {
                        return None;
                    }
                    scope = parent;
                }
                Some(Init::New(name))
            }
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
        self.visible_type(binding, ty)
    }

    // The pinned walker strips 'as' before inspecting the receiver. A
    // field or indexed selection can have a narrower static type at this
    // expression than the container exposes. Never infer a construction.
    fn asserted_selection(&mut self, func: Node<'t>) -> Option<&'t str> {
        if !self.variant.is_ts() {
            return None;
        }
        let mut expr = func.child_by_field_name("object")?;
        while expr.kind() == "parenthesized_expression" && expr.named_child_count() == 1 {
            expr = expr.named_child(0)?;
        }
        if expr.kind() != "as_expression" || expr.has_error() || expr.named_child_count() != 2 {
            return None;
        }
        let value = expr.named_child(0)?;
        let ty = expr.named_child(1)?;
        if !matches!(value.kind(), "member_expression" | "subscript_expression")
            || !matches!(ty.kind(), "type_identifier" | "nested_type_identifier")
        {
            return None;
        }
        let Init::Declared(ty) = self.visible_type(expr, self.text(ty))? else {
            return None;
        };
        Some(ty)
    }

    fn visible_type(&mut self, binding: Node<'t>, ty: &'t str) -> Option<Init<'t>> {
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
        self.owns_signature(self.top_row(), owner)
    }

    fn owns_signature(&self, row: u32, owner: Node<'t>) -> bool {
        // Value scopes are appended in node creation (row) order.
        let Ok(i) = self.value_scopes.binary_search_by_key(&row, |v| v.row) else {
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

    // A flat object parameter with an inline type has no named host in
    // the graph. Use only a unique explicit property in that exact type.
    fn inline_argument(&mut self, owner: Node<'t>, name: &str) -> Option<Init<'t>> {
        let params = owner.child_by_field_name("parameters")?;
        if params.has_error() || params.named_child_count() > 64 {
            return None;
        }
        for param in params.named_children(&mut params.walk()) {
            let Some(pattern) = param.child_by_field_name("pattern") else {
                continue;
            };
            if pattern.kind() != "object_pattern" || param.child_by_field_name("value").is_some() {
                continue;
            }
            let Some(ty) = param
                .child_by_field_name("type")
                .and_then(|n| n.named_child(0))
                .filter(|n| n.kind() == "object_type" && n.named_child_count() <= 128)
            else {
                continue;
            };
            for binding in pattern.named_children(&mut pattern.walk()) {
                let key = match binding.kind() {
                    "shorthand_property_identifier_pattern" if self.text(binding) == name => name,
                    "pair_pattern"
                        if binding
                            .child_by_field_name("value")
                            .is_some_and(|n| n.kind() == "identifier" && self.text(n) == name) =>
                    {
                        self.text(
                            binding
                                .child_by_field_name("key")
                                .filter(|n| n.kind() == "property_identifier")?,
                        )
                    }
                    _ => continue,
                };
                let mut selected = None;
                for field in ty.named_children(&mut ty.walk()) {
                    if field
                        .child_by_field_name("name")
                        .is_some_and(|n| self.text(n) == key)
                        && (field.kind() != "property_signature"
                            || selected.replace(field).is_some())
                    {
                        return None;
                    }
                }
                return self.declaration(selected?);
            }
        }
        None
    }

    // Accept one very narrow mutable binding. Inspect every use, not just
    // writes preceding the query. A later closure could write much earlier.
    fn guarded_factory(
        &self,
        block: Node<'t>,
        name: Node<'t>,
        value: Node<'t>,
    ) -> Option<Init<'t>> {
        let Init::Factory(line, call) = self.initializer(value)? else {
            return None;
        };
        let method = call.strip_prefix("this.")?;
        let owner = block.parent()?;
        if method.contains('.')
            || owner.kind() != "method_definition"
            || self.is_static(owner).unwrap_or(false)
            || block.has_error()
            || block.end_byte() - block.start_byte() > 65536
        {
            return None;
        }
        let class = owner.parent()?;
        if class.kind() != "class_body"
            || class.named_child_count() > 2048
            || class.named_children(&mut class.walk()).any(|n| {
                n.kind() == "method_signature"
                    && n.child_by_field_name("name")
                        .is_some_and(|k| self.text(k) == method)
            })
        {
            return None;
        }
        let mut stack = vec![block];
        let mut budget = 8192usize;
        let mut field = None;
        while let Some(node) = stack.pop() {
            budget = budget.checked_sub(node.named_child_count())?;
            if node.kind() == "with_statement" {
                return None;
            }
            if matches!(
                node.kind(),
                "identifier" | "shorthand_property_identifier_pattern"
            ) {
                let key = self.text(node);
                if key == "eval" || key.contains('\\') {
                    return None;
                }
                if node != name && key == self.text(name) {
                    let p = node.parent()?;
                    match p.kind() {
                        "member_expression" if p.child_by_field_name("object") == Some(node) => (),
                        "binary_expression"
                            if p.child_by_field_name("operator")
                                .is_some_and(|op| matches!(op.kind(), "===" | "!==")) =>
                        {
                            ()
                        }
                        "assignment_expression" if p.child_by_field_name("left") == Some(node) => {
                            let rhs = p.child_by_field_name("right")?;
                            let Init::ThisField(key) = self.initializer(rhs)? else {
                                return None;
                            };
                            if field.replace(key).is_some() || !self.guarded_write(p, block, rhs) {
                                return None;
                            }
                        }
                        _ => return None,
                    }
                }
            }
            stack.extend(node.named_children(&mut node.walk()));
        }
        Some(Init::Guarded(line, call, field?))
    }

    fn guarded_write(&self, assignment: Node<'t>, block: Node<'t>, rhs: Node<'t>) -> bool {
        let mut child = assignment;
        let mut proven = false;
        while let Some(p) = child.parent() {
            if p == block {
                return proven;
            }
            if p.kind() == "if_statement" && p.child_by_field_name("consequence") == Some(child) {
                if let Some(mut cond) = p
                    .child_by_field_name("condition")
                    .and_then(|n| n.named_child(0))
                {
                    if cond.kind() == "binary_expression"
                        && cond
                            .child_by_field_name("operator")
                            .is_some_and(|op| op.kind() == "&&")
                    {
                        let Some(lhs) = cond.child_by_field_name("left") else {
                            return false;
                        };
                        cond = lhs;
                    }
                    proven |=
                        cond.kind() == "member_expression" && self.text(cond) == self.text(rhs);
                }
            } else if !matches!(
                p.kind(),
                "statement_block" | "expression_statement" | "try_statement"
            ) {
                return false;
            }
            child = p;
        }
        false
    }

    // A this-method projection needs the same owner and overload
    // checks whether it is read inline, assigned or destructured.
    fn instance_context(&self, binding: Node<'t>, method: Option<&str>) -> Option<()> {
        let mut parent = binding;
        while parent.kind() != "method_definition" {
            if parent != binding && super::is_function_type(parent.kind()) {
                return None;
            }
            parent = parent.parent()?;
        }
        let class = parent.parent()?;
        if class.kind() != "class_body"
            || class.named_child_count() > 2048
            || self.is_static(parent).unwrap_or(false)
            || method.is_some_and(|method| {
                class.named_children(&mut class.walk()).any(|n| {
                    n.kind() == "method_signature"
                        && n.child_by_field_name("name")
                            .is_some_and(|k| self.text(k) == method)
                })
            })
        {
            return None;
        }
        Some(())
    }

    // Only an immediate property of this.method() qualifies. Use the
    // original AST, not the receiver after stripping casts or awaits.
    fn projected_field(&self, value: Node<'t>) -> Option<Init<'t>> {
        if !self.variant.is_ts() || value.kind() != "member_expression" {
            return None;
        }
        let call = value.child_by_field_name("object")?;
        let key = value.child_by_field_name("property")?;
        if call.kind() != "call_expression"
            || key.kind() != "property_identifier"
            || value.has_error()
            || [value, call].iter().any(|n| n.child_by_field_name("optional_chain").is_some())
        {
            return None;
        }
        let Init::Factory(line, name) = self.initializer(call)? else {
            return None;
        };
        let method = name.strip_prefix("this.")?;
        if method.contains('.') {
            return None;
        }
        self.instance_context(value, Some(method))?;
        Some(Init::FactoryField(line, name, self.text(key)))
    }

    // Keep the property name and the new local name distinct. Require
    // the whole object pattern to be flat, without defaults or rest.
    fn instance_pattern(
        &self,
        binding: Node<'t>,
        pattern: Node<'t>,
    ) -> Option<Vec<(&'t str, Init<'t>)>> {
        if pattern.kind() != "object_pattern"
            || binding.has_error()
            || binding.child_by_field_name("type").is_some()
            || pattern.named_child_count() > 64
        {
            return None;
        }
        let value = binding.child_by_field_name("value")?;
        let source = if value.kind() == "this" {
            None
        } else {
            let Init::Factory(line, call) = self.initializer(value)? else {
                return None;
            };
            let method = call.strip_prefix("this.")?;
            if method.contains('.') {
                return None;
            }
            Some((line, call, method))
        };
        self.instance_context(binding, source.map(|(_, _, method)| method))?;
        let mut fields = Vec::new();
        for field in pattern.named_children(&mut pattern.walk()) {
            let (key, name) = match field.kind() {
                "shorthand_property_identifier_pattern" => (field, field),
                "pair_pattern" => {
                    let key = field.child_by_field_name("key")?;
                    let name = field.child_by_field_name("value")?;
                    if key.kind() != "property_identifier" || name.kind() != "identifier" {
                        return None;
                    }
                    (key, name)
                }
                _ => return None,
            };
            fields.push((
                self.text(name),
                match source {
                    Some((line, call, _)) => Init::FactoryField(line, call, self.text(key)),
                    None => Init::ThisField(self.text(key)),
                },
            ));
        }
        Some(fields)
    }

    fn block_locals(&mut self, block: Node<'t>) -> Locals<'t> {
        let mut locals = Locals::new();
        let mut mutable_budget = 4;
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
                            if stmt.child(0).is_some_and(|tok| tok.kind() == "const") {
                                if let Some(fields) = self.instance_pattern(binding, name) {
                                    for (key, init) in fields {
                                        locals
                                            .entry(key)
                                            .and_modify(|v| *v = None)
                                            .or_insert(Some((binding.end_byte(), init)));
                                    }
                                    continue;
                                }
                            }
                            // In { output: sink }, only sink is bound. An
                            // unrelated pattern must not mask a prior output.
                            let mut mask = |part| {
                                for key in self.text(part).split(|c: char| {
                                    !c.is_alphanumeric() && !matches!(c, '_' | '$')
                                }) {
                                    if !key.is_empty() {
                                        locals.insert(key, None);
                                    }
                                }
                            };
                            if name.kind() == "object_pattern" && !name.has_error() {
                                for item in name.named_children(&mut name.walk()) {
                                    if let Some(value) =
                                        item.child_by_field_name("value").filter(|v| {
                                            item.kind() == "pair_pattern"
                                                && matches!(
                                                    v.kind(),
                                                    "identifier" | "assignment_pattern"
                                                )
                                        })
                                    {
                                        mask(value);
                                    } else {
                                        mask(item);
                                    }
                                }
                            } else {
                                mask(name);
                            }
                            continue;
                        }
                        let init = if binding.child_by_field_name("type").is_some() {
                            self.declaration(binding)
                        } else if mutable_budget > 0
                            && stmt.child(0).is_some_and(|tok| tok.kind() == "let")
                        {
                            mutable_budget -= 1;
                            binding
                                .child_by_field_name("value")
                                .and_then(|v| self.guarded_factory(block, name, v))
                        } else {
                            binding
                                .child_by_field_name("value")
                                .filter(|_| stmt.child(0).is_some_and(|tok| tok.kind() == "const"))
                                .and_then(|value| self.const_initializer(value))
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

    // Cross only lexical loops with known, disjoint bindings. In a
    // pair the value binds, not the key. A rest binding masks too.
    fn disjoint_pattern(&self, id: Node<'t>, name: &str, depth: u8) -> bool {
        if depth > 12 || id.has_error() {
            return false;
        }
        let distinct = |part| self.disjoint_pattern(part, name, depth + 1);
        match id.kind() {
            "identifier" | "shorthand_property_identifier_pattern" => {
                !self.text(id).contains('\\') && self.text(id) != name
            }
            "array_pattern" | "object_pattern" if id.named_child_count() > 0 => {
                id.named_children(&mut id.walk()).all(distinct)
            }
            "pair_pattern"
                if id
                    .child_by_field_name("key")
                    .is_some_and(|key| key.kind() == "property_identifier") =>
            {
                id.child_by_field_name("value").is_some_and(distinct)
            }
            "rest_pattern" if id.named_child_count() == 1 => {
                id.named_child(0).is_some_and(distinct)
            }
            _ => false,
        }
    }

    fn disjoint_loop(&self, node: Node<'t>, name: &str) -> bool {
        let distinct = |id| self.disjoint_pattern(id, name, 0);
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

    // The file-level signature parser cannot see a type declared inside
    // this namespace block. Resolve the annotation at its declaration,
    // including when a closure captures the parameter. Never borrow a
    // private type from another declaration of a merged namespace.
    fn namespace_parameter(
        &mut self,
        owner: Node<'t>,
        param: Node<'t>,
    ) -> Option<Option<Init<'t>>> {
        if owner.kind() != "function_declaration" {
            return None;
        }
        let mut block = owner.parent()?;
        if block.kind() == "export_statement" {
            block = block.parent()?
        }
        if block.kind() != "statement_block" {
            return None;
        }
        let ns = block.parent()?;
        if ns.kind() != "internal_module" {
            return None;
        }
        let space = ns.child_by_field_name("name")?;
        let annotation = param.child_by_field_name("type")?;
        let ty = annotation.named_child(0)?;
        if annotation.named_child_count() != 1 || ty.kind() != "type_identifier" {
            return None;
        }
        let name = self.text(ty);
        if owner
            .child_by_field_name("type_parameters")
            .is_some_and(|args| {
                args.has_error()
                    || args.named_children(&mut args.walk()).any(|p| {
                        p.child_by_field_name("name")
                            .is_none_or(|key| self.text(key) == name)
                    })
            })
        {
            return Some(None);
        }
        let src = self.src;
        let decls = self
            .bg_namespace_types
            .entry(block.id())
            .or_insert_with(|| {
                let mut types = std::collections::HashMap::new();
                for mut stmt in block.named_children(&mut block.walk()) {
                    if stmt.kind() == "export_statement" {
                        let Some(decl) = stmt.child_by_field_name("declaration") else {
                            continue;
                        };
                        stmt = decl;
                    }
                    let nominal = match stmt.kind() {
                        "class_declaration"
                        | "abstract_class_declaration"
                        | "interface_declaration" => true,
                        "enum_declaration" | "type_alias_declaration" | "import_alias" => false,
                        _ => continue,
                    };
                    if let Some(key) = stmt.child_by_field_name("name") {
                        types
                            .entry(&src[key.byte_range()])
                            .and_modify(|v| *v = false)
                            .or_insert(nominal && !stmt.has_error());
                    }
                }
                types
            });
        let eligible = *decls.get(name)?;
        let mut parent = ns.parent()?;
        if matches!(parent.kind(), "export_statement" | "expression_statement") {
            parent = parent.parent()?
        }
        Some(
            (eligible
                && parent.kind() == "program"
                && space.kind() == "identifier"
                && !annotation.has_error())
            .then(|| Init::Scoped(self.text(space), name)),
        )
    }

    // Unlike let, a var inside an if or loop can mask the module binding
    // throughout the function. A nested function owns its own declarations.
    fn has_hoisted_var(&self, func: Node<'t>, name: &str) -> bool {
        let Some(body) = func.child_by_field_name("body") else {
            return true;
        };
        if !self.text(body).contains("var") {
            return false;
        }
        let mut todo = vec![body];
        while let Some(node) = todo.pop() {
            match node.kind() {
                "variable_declaration" => {
                    if node.named_children(&mut node.walk()).any(|binding| {
                        binding.kind() != "comment"
                            && binding
                                .child_by_field_name("name")
                                .is_none_or(|id| !self.disjoint_pattern(id, name, 0))
                    }) {
                        return true;
                    }
                    continue;
                }
                "for_in_statement"
                    if node
                        .child_by_field_name("kind")
                        .is_some_and(|k| k.kind() == "var") =>
                {
                    if node
                        .child_by_field_name("left")
                        .is_none_or(|id| !self.disjoint_pattern(id, name, 0))
                    {
                        return true;
                    }
                }
                "class_body" => continue,
                k if super::is_function_type(k) || k == "method_definition" => continue,
                _ => (),
            }
            todo.extend(node.named_children(&mut node.walk()));
        }
        false
    }

    // Build at most one annotation index per file. A let may hold several
    // values over its lifetime; this is a declared contract, never evidence
    // of a particular initializer or of a receiver being non-null.
    fn module_let(&mut self, root: Node<'t>, recv: Node<'t>) -> Option<Init<'t>> {
        let src = self.src;
        let name = self.text(recv);
        let bindings = self.bg_module_lets.get_or_insert_with(|| {
            let mut candidates = std::collections::HashMap::new();
            if root.has_error() || !src.contains("let") {
                return candidates;
            }
            for stmt in root.named_children(&mut root.walk()) {
                let decl = stmt.child_by_field_name("declaration").unwrap_or(stmt);
                if decl.kind() != "lexical_declaration"
                    || !decl.child(0).is_some_and(|token| token.kind() == "let")
                {
                    continue;
                }
                for binding in decl.named_children(&mut decl.walk()) {
                    let Some(id) = binding.child_by_field_name("name") else {
                        continue;
                    };
                    if id.kind() == "identifier" && binding.child_by_field_name("type").is_some() {
                        candidates.insert(&src[id.byte_range()], binding);
                    }
                }
            }
            // Treat imports, patterns and duplicate declarations as vetoes,
            // not alternate sources of receiver-type evidence.
            if !candidates.is_empty() {
                for stmt in root.named_children(&mut root.walk()) {
                    let decl = stmt.child_by_field_name("declaration").unwrap_or(stmt);
                    if matches!(decl.kind(), "import_statement" | "ambient_declaration") {
                        candidates
                            .retain(|key, _| !Self::contains_token(&src[decl.byte_range()], key));
                    } else if matches!(decl.kind(), "lexical_declaration" | "variable_declaration")
                    {
                        for binding in decl.named_children(&mut decl.walk()) {
                            let Some(id) = binding.child_by_field_name("name") else {
                                continue;
                            };
                            let key = &src[id.byte_range()];
                            if id.kind() != "identifier" {
                                candidates.retain(|k, _| !Self::contains_token(key, k));
                            } else if candidates
                                .get(key)
                                .is_some_and(|other| other.id() != binding.id())
                            {
                                candidates.remove(key);
                            }
                        }
                    } else if let Some(id) = decl.child_by_field_name("name") {
                        candidates.remove(&src[id.byte_range()]);
                    }
                }
            }
            candidates
        });
        let binding = *bindings.get(name)?;
        if binding.end_byte() > recv.start_byte() {
            return None;
        }
        // The enclosing walk has checked parameters and lexical locals.
        // A var hoisted out of a nested block may be invisible there.
        let mut cursor = recv;
        while let Some(parent) = cursor.parent() {
            if matches!(
                parent.kind(),
                "with_statement" | "internal_module" | "module"
            ) {
                return None;
            }
            if super::is_function_type(parent.kind())
                && self.has_hoisted_var(parent, name)
            {
                return None;
            }
            if parent.kind() == "statement_block" && self.pattern_conflict(parent, name) {
                return None;
            }
            cursor = parent;
        }
        // A type query (typeof Ns) describes a value, not an instance.
        // Keep its ordinary call reference for namespace-value resolution.
        let annotation = binding.child_by_field_name("type")?;
        let mut pending = vec![annotation];
        let mut nominal = false;
        while let Some(node) = pending.pop() {
            match node.kind() {
                "type_annotation" | "union_type" => {
                    pending.extend(node.named_children(&mut node.walk()));
                }
                "type_identifier" | "nested_type_identifier" | "generic_type" if !nominal => {
                    nominal = true;
                }
                "literal_type" if matches!(self.text(node), "undefined" | "null") => (),
                _ => return None,
            }
        }
        if !nominal {
            return None;
        }
        self.declaration(binding)
    }

    // Callback calls may share the initializer's graph owner. Never
    // borrow a factory edge from a different stored signature.
    fn local_receiver(&mut self, recv: Node<'t>) -> Option<Option<Init<'t>>> {
        self.receiver_binding(recv, false)
    }

    fn receiver_binding(&mut self, recv: Node<'t>, chain: bool) -> Option<Option<Init<'t>>> {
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
                        // A destructured loop binding can hide an outer
                        // parameter. Do not retry its enclosing signature.
                        if p.child_by_field_name("left")
                            .is_some_and(|n| matches!(n.kind(), "object_pattern" | "array_pattern"))
                        {
                            return Some(None);
                        }
                        return None;
                    }
                    loop_scope = true;
                    continue;
                }
                "catch_clause" => {
                    // A missing exception parameter introduces no binding.
                    // A shadow (or unknown pattern) must veto the fallback
                    // to the enclosing function signature, not just stop
                    // the local search.
                    if p.has_error()
                        || !p.child_by_field_name("body").is_some_and(|body| {
                            body.start_byte() <= recv.start_byte() && recv.end_byte() <= body.end_byte()
                        })
                        || p.child_by_field_name("parameter").is_some_and(|pattern| {
                            !self.disjoint_pattern(pattern, self.text(recv), 0)
                        })
                    {
                        return Some(None);
                    }
                    continue;
                }
                "program"
                    if captured
                        && !chain
                        && recv.parent().is_some_and(|n| n.kind() == "member_expression") =>
                {
                    return self.module_let(p, recv).map(Some);
                }
                "program" | "class_body" | "switch_body" => return None,
                kind if super::is_function_type(kind) || kind == "method_definition" => {
                    if let Some(param) = self.captured_argument(p, self.text(recv)) {
                        if !chain {
                            if let Some(result) = param.and_then(|arg| self.namespace_parameter(p, arg)) {
                                return Some(result);
                            }
                        }
                        let same = self.stored_signature(p);
                        if param.is_none() {
                            if let Some(Init::Declared(ty)) =
                                self.inline_argument(p, self.text(recv))
                            {
                                return Some(Some(if chain {
                                    Init::Declared(ty)
                                } else {
                                    Init::Inline(ty)
                                }));
                            }
                        }
                        // For a captured binding the AST still has the exact
                        // annotation even if a sibling's default is complex.
                        if chain
                            || captured
                            || !same
                            || param.is_some_and(|n| {
                                !n.has_error()
                                    && n.child_by_field_name("value").is_none()
                                    && p.child_by_field_name("parameters").is_some_and(|args| {
                                        args.named_children(&mut args.walk()).any(|a| {
                                            a.child_by_field_name("pattern")
                                                .is_some_and(|v| v.kind() == "object_pattern")
                                        })
                                    })
                            })
                        {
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
                    let mut outer = match owner.kind() {
                        "function_declaration" => owner.parent()?,
                        "arrow_function" => {
                            let binding = owner.parent()?;
                            let declaration = binding.parent()?;
                            if binding.kind() != "variable_declarator"
                                || binding.child_by_field_name("value") != Some(owner)
                                || declaration.kind() != "lexical_declaration"
                                || declaration.child(0)?.kind() != "const"
                            {
                                return None;
                            }
                            declaration.parent()?
                        }
                        _ => return None,
                    };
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
            // A nested named function has a separate row. Keep its call
            // site, but use the outer row to verify the initializer. Neither
            // the method name nor an equal line in a sibling proves ownership.
            if let Some((end, Init::FactoryField(line, name, key))) = *binding {
                if captured {
                    let owner = p.parent()?;
                    if owner.kind() != "method_definition" || end > recv.start_byte() {
                        return Some(None);
                    }
                    let origin = self
                        .stack
                        .iter()
                        .rev()
                        .find(|scope| self.owns_signature(scope.row, owner))?;
                    return Some(Some(Init::CapturedField(line, name, key, origin.row)));
                }
            }
            if let Some((end, Init::Factory(line, name))) = *binding {
                if captured {
                    let owner = p.parent()?;
                    if matches!(owner.kind(), "function_declaration" | "method_definition") {
                        let head = name.split('.').next()?;
                        let origin = self
                            .stack
                            .iter()
                            .rev()
                            .find(|scope| self.owns_signature(scope.row, owner))?;
                        if origin.row != self.top_row() {
                            if end > recv.start_byte()
                                || locals.contains_key(head)
                                || self.captured_argument(owner, head).is_some()
                            {
                                return Some(None);
                            }
                            return Some(Some(Init::CapturedFactory(line, name, origin.row)));
                        }
                    }
                }
            }
            let same_factory = matches!(binding, Some((_, Init::Factory(..) | Init::Awaited(..))))
                && p.parent().is_some_and(|owner| self.stored_signature(owner));
            if !same_factory
                && (loop_scope || (captured && !matches!(binding, Some((_, Init::Declared(_))))))
            {
                return None;
            }
            return Some(binding.and_then(|(end, init)| {
                let unshadowed = match init {
                    Init::Declared(_) | Init::Inline(_) => true,
                    Init::FactoryField(..) => !captured,
                    Init::Guarded(..) | Init::ThisField(_) => p.parent().is_some_and(|owner| {
                        owner.kind() == "method_definition" && self.stored_signature(owner)
                    }),
                    Init::New(class) => !locals.contains_key(class),
                    // Never stored in the block cache.
                    Init::Scoped(..)
                    | Init::CapturedNew(_)
                    | Init::CapturedFactory(..)
                    | Init::CapturedField(..) => false,
                    Init::Awaited(_, name)
                    | Init::Factory(_, name)
                    | Init::FactoryStep(_, name, _) => {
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
