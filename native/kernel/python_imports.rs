// Build-only extension of the pinned Python walker. Python determines
// locals for a whole function, including assignments AFTER the call.
type PyScope<'t> = std::collections::BTreeMap<&'t str, (Node<'t>, PyValue<'t>)>;

#[derive(Default)]
struct PyNames<'t> {
    module: PyScope<'t>,
    local: HashMap<usize, PyScope<'t>>,
    wildcard: bool,
    malformed: bool,
}

#[derive(Clone, Copy)]
enum PyValue<'t> {
    Function,
    Decorated,
    Class,
    Import(&'t str, &'t str),
    Unknown,
}

impl<'t> PyNames<'t> {
    fn bind(&mut self, scope: usize, key: &'t str, n: Node<'t>, value: PyValue<'t>) {
        let names = if scope == 0 {
            &mut self.module
        } else {
            self.local.entry(scope).or_default()
        };
        names
            .entry(key)
            .and_modify(|v| v.1 = PyValue::Unknown)
            .or_insert((n, value));
    }

    fn import(&mut self, src: &'t str, stmt: Node<'t>, scope: usize, direct: bool) {
        let module = stmt.child_by_field_name("module_name");
        for item in stmt.named_children(&mut stmt.walk()) {
            if module.is_some_and(|m| m.id() == item.id()) {
                continue;
            }
            if item.kind() == "wildcard_import" {
                self.wildcard = true;
                continue;
            }
            if !matches!(item.kind(), "dotted_name" | "aliased_import") {
                continue;
            }
            let name = &src[item
                .child_by_field_name("name")
                .unwrap_or(item)
                .byte_range()];
            let alias = item
                .child_by_field_name("alias")
                .map(|a| &src[a.byte_range()]);
            let local = alias.unwrap_or_else(|| name.split('.').next().unwrap());
            let value = if !direct
                || name.chars().any(char::is_whitespace)
                || module
                    .is_some_and(|base| src[base.byte_range()].chars().any(char::is_whitespace))
            {
                PyValue::Unknown
            } else if let Some(base) = module {
                PyValue::Import(&src[base.byte_range()], name)
            } else {
                // import a.b binds a; import a.b as c binds the child.
                PyValue::Import(name, if alias.is_some() { "*" } else { "-" })
            };
            self.bind(scope, local, stmt, value);
        }
    }

    fn collect(src: &'t str, root: Node<'t>) -> Self {
        let mut names = Self::default();
        if root.has_error() {
            names.malformed = true;
            return names;
        }
        let mut todo = vec![(root, 0usize)];
        while let Some((n, mut scope)) = todo.pop() {
            let decorated = n.parent().filter(|p| p.kind() == "decorated_definition");
            let direct = decorated.unwrap_or(n).parent().is_some_and(|p| {
                p.kind() == "module"
                    || (p.kind() == "block"
                        && p.parent().is_some_and(|owner| {
                            owner.id() == scope && owner.kind() == "function_definition"
                        }))
            });
            let mask = match n.kind() {
                "import_statement" | "import_from_statement" => {
                    names.import(src, n, scope, direct);
                    continue;
                }
                "class_definition" | "function_definition" => {
                    if let Some(key) = n.child_by_field_name("name") {
                        let value =
                            if direct && decorated.is_some() && n.kind() == "function_definition" {
                                PyValue::Decorated
                            } else if direct && n.kind() == "function_definition" {
                                PyValue::Function
                            } else if direct {
                                PyValue::Class
                            } else {
                                PyValue::Unknown
                            };
                        names.bind(scope, &src[key.byte_range()], n, value);
                    }
                    scope = n.id();
                    n.child_by_field_name("parameters")
                }
                "lambda" => {
                    scope = n.id();
                    n.child_by_field_name("parameters")
                }
                "assignment" | "augmented_assignment" | "for_statement" | "for_in_clause" => {
                    n.child_by_field_name("left")
                }
                "named_expression" => n.child_by_field_name("name"),
                "as_pattern" => n.child_by_field_name("alias"),
                // A global can be rebound from another function. Refuse
                // module-wide evidence for that name, not just this scope.
                "global_statement" => {
                    for key in n
                        .named_children(&mut n.walk())
                        .filter(|n| n.kind() == "identifier")
                    {
                        names.bind(0, &src[key.byte_range()], n, PyValue::Unknown);
                    }
                    continue;
                }
                "nonlocal_statement"
                | "delete_statement"
                | "case_pattern"
                | "type_alias_statement" => Some(n),
                _ => None,
            };
            if let Some(pattern) = mask {
                if matches!(pattern.kind(), "parameters" | "lambda_parameters") {
                    // Defaults and annotations are expressions, not binding targets.
                    for parameter in pattern.named_children(&mut pattern.walk()) {
                        let mut name = parameter;
                        while matches!(
                            name.kind(),
                            "typed_parameter"
                                | "default_parameter"
                                | "typed_default_parameter"
                                | "list_splat_pattern"
                                | "dictionary_splat_pattern"
                        ) {
                            let Some(target) = name
                                .child_by_field_name("name")
                                .or_else(|| name.named_child(0))
                            else {
                                break;
                            };
                            name = target;
                        }
                        if name.kind() == "identifier" {
                            names.bind(scope, &src[name.byte_range()], n, PyValue::Unknown);
                        }
                    }
                } else {
                    // A veto, never positive evidence. Attributes
                    // and nested destructuring may conservatively hide a name.
                    for word in
                        src[pattern.byte_range()].split(|c: char| !c.is_alphanumeric() && c != '_')
                    {
                        if !word.is_empty() {
                            names.bind(scope, word, n, PyValue::Unknown);
                        }
                    }
                }
            }
            for child in n.named_children(&mut n.walk()) {
                todo.push((child, scope));
            }
        }
        names
    }

    // Search enclosing functions, not sibling definitions. Class dictionaries
    // are not enclosing lexical scopes for their methods.
    fn binding(&self, mut call: Node<'t>, key: &str) -> Option<(Node<'t>, PyValue<'t>)> {
        let start = call.start_byte();
        let mut deferred = false;
        while let Some(parent) = call.parent() {
            if !(deferred && parent.kind() == "class_definition") {
                if let Some(&(stmt, value)) = self.local.get(&parent.id()).and_then(|s| s.get(key))
                {
                    return (stmt.end_byte() <= start || deferred).then_some((stmt, value));
                }
            }
            deferred |= matches!(parent.kind(), "function_definition" | "lambda");
            call = parent;
        }
        let &(stmt, value) = self.module.get(key)?;
        (deferred || stmt.end_byte() <= start).then_some((stmt, value))
    }
}

impl<'t> Walker<'t> {
    fn emit_python_call(
        &mut self,
        from: u32,
        node: Node<'t>,
        func: Option<Node<'t>>,
        callee: &str,
    ) {
        let ordinary = edge_kind_index("calls").unwrap();
        // Keep explicit self/cls receivers and malformed-tree recovery on
        // their existing paths. A masked bare call must NOT fall through
        // to the generic file-wide lookup.
        let simple = func.is_some_and(|f| self.text(f) == callee);
        let bare = func.is_some_and(|f| f.kind() == "identifier");
        let key = callee.split('.').next().unwrap_or("");
        let mut kind = ordinary;
        if simple && bare && self.bg_names.wildcard {
            kind = 223;
        } else if simple && !self.bg_names.malformed && !self.bg_names.wildcard {
            match self.bg_names.binding(node, key) {
                Some((stmt, PyValue::Import(module, member))) => {
                    if stmt.parent().is_some_and(|p| p.kind() == "module") {
                        kind = 221;
                    } else {
                        self.push_ref_at(from, &format!("{callee} {module} {member}"), 221, node);
                        return;
                    }
                }
                Some((stmt, PyValue::Function | PyValue::Decorated)) if bare => {
                    let line = self.line_of(stmt);
                    self.push_ref_at(from, &format!("{callee} {line}"), 222, node);
                    return;
                }
                Some((_, PyValue::Class)) => {}
                _ if bare => kind = 223,
                _ => {}
            }
        }
        self.push_ref_at(from, callee, kind, node);
    }

    fn emit_python_names(&mut self, root: Node<'t>) {
        if self.bg_names.wildcard || self.bg_names.malformed {
            self.push_ref_at(0, "*", 220, root);
            return;
        }
        let names = std::mem::take(&mut self.bg_names);
        for (&local, (n, item)) in &names.module {
            match item {
                PyValue::Function => self.push_ref_at(0, local, 219, *n),
                PyValue::Import(module, member) => {
                    self.push_ref_at(0, &format!("{local} {module} {member}"), 218, *n);
                }
                PyValue::Unknown | PyValue::Class | PyValue::Decorated
                    if self.file_path.ends_with("__init__.py") =>
                {
                    self.push_ref_at(0, local, 220, *n);
                }
                _ => {}
            }
        }
        self.bg_names = names;
    }
}
