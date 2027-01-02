// Build-only extension of the pinned Python walker. Python determines
// locals for a whole function, including assignments AFTER the call.
type PyScope<'t> = std::collections::BTreeMap<&'t str, (Node<'t>, PyValue<'t>)>;

#[derive(Default)]
struct PyNames<'t> {
    module: PyScope<'t>,
    local: HashMap<usize, PyScope<'t>>,
    // Allocate a timeline only for names with multiple unconditional
    // function-body writes. Collection order is not execution order.
    timelines: Vec<Vec<Node<'t>>>,
    values: HashSet<(u32, usize)>,
    import_writes: HashMap<(usize, &'t str), HashSet<&'t str>>,
    // A module may have multiple local aliases. Member names alone
    // are a veto for a saved alias, never evidence for a new target.
    alias_writes: HashSet<(usize, &'t str)>,
    assigned_members: HashSet<(usize, &'t str)>,
    packages: Vec<HashMap<&'t str, Node<'t>>>,
    stars: Vec<(&'t str, Node<'t>)>,
    exports: Vec<Node<'t>>,
    dynamic: bool,
    directory_read: bool,
    wildcard: bool,
    malformed: bool,
}

#[derive(Clone, Copy)]
enum PyValue<'t> {
    Function,
    Decorated,
    Class,
    LocalDict,
    Alias,
    Timeline(usize),
    Receiver,
    Method,
    Import(&'t str, &'t str),
    Package(usize),
    Global,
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
            .and_modify(|(prior, item)| {
                // import p.red and import p.blue both bind p, unlike
                // two competing aliases. Keep the actual statement for
                // each prefix: imports later in a function are not live yet.
                let (group, module) = match (*item, value) {
                    (PyValue::Alias, PyValue::Alias) if scope != 0 => {
                        *item = PyValue::Timeline(self.timelines.len());
                        self.timelines.push(vec![*prior, n]);
                        return;
                    }
                    (PyValue::Timeline(index), PyValue::Alias) => {
                        self.timelines[index].push(n);
                        return;
                    }
                    (PyValue::Import(first, "-"), PyValue::Import(next, "-")) => {
                        let group = self.packages.len();
                        self.packages.push(HashMap::from([(first, *prior)]));
                        (group, next)
                    }
                    (PyValue::Package(group), PyValue::Import(next, "-")) => (group, next),
                    _ => {
                        *item = PyValue::Unknown;
                        return;
                    }
                };
                let first = self.packages[group].entry(module).or_insert(n);
                if n.start_byte() < first.start_byte() {
                    *first = n;
                }
                *item = PyValue::Package(group);
            })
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
                self.stars
                    .push((module.map_or("", |n| &src[n.byte_range()]), stmt));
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

    fn value_pattern(node: Node) -> bool {
        let mut todo = vec![node];
        let mut found = false;
        while let Some(n) = todo.pop() {
            match n.kind() {
                "case_pattern" | "union_pattern" | "tuple_pattern" | "list_pattern" => {
                    todo.extend(n.named_children(&mut n.walk()))
                }
                "dotted_name" if n.named_child_count() > 1 => found = true,
                _ => return false,
            }
        }
        found
    }

    fn wrote_member(&self, mut node: Node, key: &str, callee: &str) -> bool {
        if self.import_writes.is_empty() {
            return false;
        }
        let Some((_, tail)) = callee.split_once('.') else {
            return false;
        };
        let member = tail.split('.').next().unwrap_or(tail);
        loop {
            let scope = if node.kind() == "module" {
                0
            } else {
                node.id()
            };
            if self
                .import_writes
                .get(&(scope, key))
                .is_some_and(|names| names.contains(member))
            {
                return true;
            }
            let Some(parent) = node.parent() else {
                return false;
            };
            node = parent;
        }
    }

    fn alias_mutated(&self, mut node: Node, selector: &str) -> bool {
        if self.alias_writes.is_empty() || !selector.contains('.') {
            return false;
        }
        loop {
            let scope = if node.kind() == "module" {
                0
            } else {
                node.id()
            };
            if self.alias_writes.contains(&(scope, ""))
                || selector
                    .split('.')
                    .skip(1)
                    .any(|member| self.alias_writes.contains(&(scope, member)))
            {
                return true;
            }
            let Some(parent) = node.parent() else {
                return false;
            };
            node = parent;
        }
    }

    fn collect(src: &'t str, root: Node<'t>) -> Self {
        let mut names = Self::default();
        names.malformed = root.has_error();
        let mut directives = HashMap::new();
        let mut attributes = Vec::new();
        let mut executions = Vec::new();
        let mut todo = vec![(root, 0usize)];
        while let Some((n, mut scope)) = todo.pop() {
            // Tree-sitter reconstructs the parent from the root. Only imports
            // and declarations need to classify their containing statement.
            let placement = || {
                let parent = n.parent();
                let decorated = parent.is_some_and(|p| p.kind() == "decorated_definition");
                let owner = if decorated {
                    parent.and_then(|p| p.parent())
                } else {
                    parent
                };
                let direct = owner.is_some_and(|p| {
                    p.kind() == "module"
                        || (p.kind() == "block"
                            && p.parent().is_some_and(|owner| {
                                owner.id() == scope && owner.kind() == "function_definition"
                            }))
                });
                (direct, decorated)
            };
            if n.kind() == "identifier" {
                match &src[n.byte_range()] {
                    "globals" => {
                        // Iterating the dictionary view does not write names.
                        let view = n
                            .parent()
                            .and_then(|p| p.parent())
                            .and_then(|p| p.parent())
                            .filter(|p| p.kind() == "call")
                            .map(|p| &src[p.byte_range()]);
                        let reads_items = view == Some("globals().items()");
                        // A __dir__ implementation can enumerate keys without
                        // escaping the dictionary. Keep the old star guard.
                        let read_only =
                            matches!(view, Some("globals().keys()" | "list(globals())"))
                                && matches!(names.module.get("__dir__"),
                                Some((func, PyValue::Function)) if func.id() == scope);
                        names.directory_read |= read_only;
                        names.dynamic |= !reads_items && !read_only;
                    }
                    "setattr" | "delattr" => {
                        if n.parent().is_some_and(|p| p.kind() == "call") {
                            names.alias_writes.insert((scope, ""));
                        }
                    }
                    "exec" => executions.push((scope, n)),
                    "locals" | "vars" | "eval" => names.dynamic = true,
                    _ => {}
                }
            }
            if matches!(n.kind(), "assignment" | "augmented_assignment")
                && n.child_by_field_name("left")
                    .is_some_and(|left| &src[left.byte_range()] == "__all__")
            {
                names.exports.push(n);
            }
            let mask = match n.kind() {
                "import_statement" | "import_from_statement" => {
                    names.import(src, n, scope, placement().0);
                    continue;
                }
                "class_definition" | "function_definition" => {
                    if let Some(key) = n.child_by_field_name("name") {
                        let (direct, decorated) = placement();
                        let value = if direct && decorated && n.kind() == "function_definition" {
                            PyValue::Decorated
                        } else if direct && n.kind() == "function_definition" {
                            PyValue::Function
                        } else if direct {
                            PyValue::Class
                        } else if n.kind() == "function_definition"
                            && n.parent().is_some_and(|p| {
                                p.kind() == "block"
                                    && p.parent().is_some_and(|c| c.kind() == "class_definition")
                            })
                        {
                            PyValue::Method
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
                // A declaration redirects lookup. Only actual assignments
                // invalidate positive evidence in the owning scope.
                "global_statement" | "nonlocal_statement" => {
                    if scope != 0 {
                        for key in n
                            .named_children(&mut n.walk())
                            .filter(|n| n.kind() == "identifier")
                        {
                            directives.insert((scope, &src[key.byte_range()]), n);
                        }
                    }
                    continue;
                }
                "delete_statement" if n.named_child_count() == 1 => n.named_child(0),
                // A dotted value pattern reads a constant. A bare case name
                // captures a value and still needs the ordinary shadow veto.
                "case_pattern" if Self::value_pattern(n) => None,
                "delete_statement" | "case_pattern" | "type_alias_statement" => Some(n),
                _ => None,
            };
            if let Some(pattern) = mask {
                if pattern.kind() == "attribute" {
                    if let Some(attr) = pattern.child_by_field_name("attribute") {
                        names.alias_writes.insert((scope, &src[attr.byte_range()]));
                    }
                }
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
                            let key = &src[name.byte_range()];
                            let value = if key == "self"
                                && n.kind() == "function_definition"
                                && pattern.named_child(0) == Some(parameter)
                                && matches!(parameter.kind(), "identifier" | "typed_parameter")
                            {
                                PyValue::Receiver
                            } else {
                                PyValue::Unknown
                            };
                            names.bind(scope, key, n, value);
                        }
                    }
                } else {
                    if pattern.kind() == "identifier"
                        && n.kind() == "assignment"
                        && n.parent()
                            .is_some_and(|p| p.kind() == "expression_statement")
                        && n.parent().and_then(|p| p.parent()).is_some_and(|owner| {
                            (scope == 0 && owner.kind() == "module")
                                || (owner.kind() == "block"
                                    && owner.parent().is_some_and(|p| {
                                        p.id() == scope && p.kind() == "function_definition"
                                    }))
                        })
                    {
                        // Only direct, simple reads carry import provenance.
                        // Module aliases must remain single-write. A module
                        // dictionary is not an isolated function-local dict.
                        let value = match n.child_by_field_name("right") {
                            Some(rhs) if scope != 0 && rhs.kind() == "dictionary" => {
                                PyValue::LocalDict
                            }
                            Some(rhs)
                                if matches!(rhs.kind(), "identifier" | "attribute")
                                    && src[rhs.byte_range()].split('.').all(|word| {
                                        !word.is_empty()
                                            && word.chars().all(|c| c.is_alphanumeric() || c == '_')
                                    }) =>
                            {
                                PyValue::Alias
                            }
                            _ => PyValue::Unknown,
                        };
                        names.bind(scope, &src[pattern.byte_range()], n, value);
                    } else if pattern.kind() == "attribute"
                        && pattern
                            .child_by_field_name("object")
                            .is_some_and(|n| &src[n.byte_range()] == "self")
                    {
                        if let Some(attr) = pattern.child_by_field_name("attribute") {
                            let mut owner = pattern.parent();
                            while let Some(node) = owner {
                                if node.kind() == "class_definition" {
                                    names
                                        .assigned_members
                                        .insert((node.id(), &src[attr.byte_range()]));
                                    break;
                                }
                                owner = node.parent();
                            }
                        }
                    } else if pattern.kind() == "attribute"
                        && pattern
                            .child_by_field_name("object")
                            .is_some_and(|obj| matches!(obj.kind(), "identifier" | "call"))
                    {
                        // Collect writes first: the import may occur earlier
                        // in source and later in the traversal.
                        let obj = pattern.child_by_field_name("object").unwrap();
                        if obj.kind() == "identifier" {
                            if let Some(attr) = pattern.child_by_field_name("attribute") {
                                attributes.push((
                                    scope,
                                    &src[obj.byte_range()],
                                    &src[attr.byte_range()],
                                    n,
                                ));
                            }
                        }
                    } else if pattern.kind() == "subscript"
                        && pattern.child_by_field_name("value").is_some_and(|obj| {
                            obj.kind() == "identifier"
                                || (obj.kind() == "attribute"
                                    && obj
                                        .child_by_field_name("object")
                                        .is_some_and(|base| base.kind() == "call"))
                        })
                    {
                        // An index expression and the factory producing a
                        // subscripted object are read, not bound.
                    } else {
                        // A destructured write or multi-target deletion may
                        // mutate a saved module through a different alias.
                        // Walk target containers only: an index is a read.
                        if src[pattern.byte_range()].contains('.') {
                            let mut targets = vec![pattern];
                            while let Some(target) = targets.pop() {
                                match target.kind() {
                                    "attribute" => {
                                        if let Some(attr) = target.child_by_field_name("attribute")
                                        {
                                            names
                                                .alias_writes
                                                .insert((scope, &src[attr.byte_range()]));
                                        }
                                    }
                                    "pattern_list"
                                    | "tuple_pattern"
                                    | "list_pattern"
                                    | "list_splat_pattern"
                                    | "expression_list"
                                    | "tuple"
                                    | "list"
                                    | "parenthesized_expression"
                                    | "as_pattern_target"
                                    | "delete_statement" => {
                                        targets.extend(target.named_children(&mut target.walk()));
                                    }
                                    _ => {}
                                }
                            }
                        }
                        // A veto, never positive evidence. Attributes
                        // and nested destructuring may conservatively hide a name.
                        for word in src[pattern.byte_range()]
                            .split(|c: char| !c.is_alphanumeric() && c != '_')
                        {
                            if !word.is_empty() {
                                // Iteration variables belong to the comprehension.
                                // A walrus still binds in the containing scope.
                                let owner = if n.kind() == "for_in_clause" {
                                    n.parent().map_or(scope, |p| p.id())
                                } else {
                                    scope
                                };
                                names.bind(owner, word, n, PyValue::Unknown);
                            }
                        }
                    }
                }
            }
            for child in n.named_children(&mut n.walk()) {
                todo.push((child, scope));
            }
        }
        for writes in &mut names.timelines {
            writes.sort_unstable_by_key(|n| n.end_byte());
        }
        for (scope, key, member, stmt) in attributes {
            let item = if scope == 0 {
                names.module.get(key)
            } else {
                names.local.get(&scope).and_then(|s| s.get(key))
            };
            if matches!(item, Some((_, PyValue::Function))) {
                continue;
            }
            // Keep the changed member unavailable within this scope and
            // nested functions. Do not treat name.attr as an assignment
            // to name. Unknown receivers and special attributes stay opaque.
            if !member.starts_with("__")
                && !directives.contains_key(&(scope, key))
                && matches!(names.binding(stmt, key), Some((_, PyValue::Import(_, _))))
            {
                names
                    .import_writes
                    .entry((scope, key))
                    .or_default()
                    .insert(member);
            } else {
                names.bind(scope, key, stmt, PyValue::Unknown);
            }
        }
        // Remove redirected writes before searching ancestors, so a
        // chain of nonlocal declarations cannot intercept a deeper write.
        let mut captured = Vec::new();
        for ((scope, key), stmt) in directives {
            let wrote = names
                .local
                .get_mut(&scope)
                .and_then(|s| s.remove(key))
                .is_some();
            if stmt.kind() == "global_statement" {
                names.bind(scope, key, stmt, PyValue::Global);
                if wrote {
                    names.bind(0, key, stmt, PyValue::Unknown);
                }
            } else {
                captured.push((scope, key, stmt, wrote));
            }
        }
        for (scope, key, stmt, wrote) in captured {
            let mut cursor = stmt;
            let mut found = false;
            while let Some(parent) = cursor.parent() {
                cursor = parent;
                if parent.id() == scope || parent.kind() != "function_definition" {
                    continue;
                }
                if let Some((_, value)) = names
                    .local
                    .get_mut(&parent.id())
                    .and_then(|s| s.get_mut(key))
                {
                    if !matches!(value, PyValue::Global) {
                        if wrote {
                            *value = PyValue::Unknown;
                        }
                        found = true;
                    }
                    break;
                }
            }
            // No enclosing binding: never reinterpret an invalid nonlocal
            // declaration as a module import.
            if !found {
                names.bind(scope, key, stmt, PyValue::Unknown);
            }
        }
        // A separate, unambiguously local dict passed as the globals
        // parameter is not the package namespace. Never run the call.
        for (scope, n) in executions {
            let isolated = n
                .parent()
                .filter(|p| p.kind() == "call")
                .and_then(|p| p.child_by_field_name("arguments"))
                .filter(|args| args.named_child_count() == 2)
                .and_then(|args| args.named_child(1))
                .filter(|arg| arg.kind() == "identifier")
                .and_then(|arg| names.local.get(&scope)?.get(&src[arg.byte_range()]))
                .is_some_and(|(stmt, value)| {
                    matches!(value, PyValue::LocalDict) && stmt.end_byte() <= n.start_byte()
                });
            names.dynamic |= !isolated;
        }
        names
    }

    // Search enclosing functions, not sibling definitions. Class dictionaries
    // are not enclosing lexical scopes for their methods.
    fn binding(&self, call: Node<'t>, key: &str) -> Option<(Node<'t>, PyValue<'t>)> {
        self.selected(call, key, key)
    }

    fn selected(
        &self,
        mut call: Node<'t>,
        key: &str,
        callee: &str,
    ) -> Option<(Node<'t>, PyValue<'t>)> {
        let start = call.start_byte();
        let package = |group: usize, deferred: bool| {
            callee.rmatch_indices('.').find_map(|(i, _)| {
                let (&module, &stmt) = self.packages[group].get_key_value(&callee[..i])?;
                (deferred || stmt.end_byte() <= start)
                    .then_some((stmt, PyValue::Import(module, "-")))
            })
        };
        let mut deferred = false;
        let mut skip_class = false;
        while let Some(parent) = call.parent() {
            let comprehension = matches!(
                parent.kind(),
                "list_comprehension"
                    | "set_comprehension"
                    | "dictionary_comprehension"
                    | "generator_expression"
            );
            // Only the leftmost iterable executes outside the implicit scope.
            if comprehension
                && call.kind() == "for_in_clause"
                && parent
                    .named_children(&mut parent.walk())
                    .find(|child| child.kind() == "for_in_clause")
                    == Some(call)
            {
                call = parent;
                continue;
            }
            skip_class |= comprehension;
            if !((deferred || skip_class) && parent.kind() == "class_definition") {
                if let Some(&(stmt, value)) = self.local.get(&parent.id()).and_then(|s| s.get(key))
                {
                    if let PyValue::Timeline(index) = value {
                        // A nested function can run after a later assignment.
                        // For eager reads, select the last completed write.
                        if self.dynamic || deferred || skip_class {
                            return None;
                        }
                        let writes = &self.timelines[index];
                        let count = writes.partition_point(|n| n.end_byte() <= start);
                        return Some((writes[count.checked_sub(1)?], PyValue::Alias));
                    }
                    if let PyValue::Package(group) = value {
                        return package(group, deferred);
                    }
                    if matches!(value, PyValue::Global) {
                        // A function can run after a later module import.
                        deferred |= parent.kind() == "function_definition";
                        break;
                    }
                    // self is a parameter: its function body need not have ended.
                    return (stmt.end_byte() <= start
                        || deferred
                        || (matches!(value, PyValue::Receiver)
                            && stmt
                                .child_by_field_name("body")
                                .is_some_and(|body| body.start_byte() <= start)))
                    .then_some((stmt, value));
                }
            }
            deferred |= matches!(parent.kind(), "function_definition" | "lambda");
            call = parent;
        }
        let &(stmt, value) = self.module.get(key)?;
        // globals().update(...) or an escaping namespace can replace a
        // module alias without producing a syntactic write to its name.
        if self.dynamic && matches!(value, PyValue::Alias) {
            return None;
        }
        if let PyValue::Package(group) = value {
            return package(group, deferred);
        }
        (deferred || stmt.end_byte() <= start).then_some((stmt, value))
    }
}

impl<'t> Walker<'t> {
    // Capture the expression before the upstream name-only deduplication
    // discards both scope and multiplicity. Values are not invocations.
    fn emit_python_value(&mut self, from: u32, node: Node<'t>, name: &str) {
        if self.bg_names.wildcard || node.has_error() || util::is_generated_file(self.file_path) {
            return;
        }
        let (target, kind, key) = if let Some(key) = name.strip_prefix("self.") {
            let Some((method, PyValue::Receiver)) = self.bg_names.binding(node, "self") else {
                return;
            };
            let Some(class) = method.parent().and_then(|block| block.parent()) else {
                return;
            };
            if class.kind() != "class_definition"
                || self.bg_names.assigned_members.contains(&(class.id(), key))
            {
                return;
            }
            let Some(&(target, PyValue::Method)) = self
                .bg_names
                .local
                .get(&class.id())
                .and_then(|names| names.get(key))
            else {
                return;
            };
            (target, "method", key)
        } else {
            match self.bg_names.binding(node, name) {
                Some((target, PyValue::Class)) => (target, "class", name),
                Some((target, PyValue::Function | PyValue::Decorated)) => {
                    (target, "function", name)
                }
                _ => return,
            }
        };
        if !self.bg_names.values.insert((from, node.id())) {
            return;
        }
        let line = self.line_of(target);
        self.push_ref_at(from, &format!("{kind} {line} {key}"), 224, node);
    }

    // Resolve each RHS at the point where it was read,
    // not in a closure or comprehension that later calls the saved value.
    // The strictly decreasing position also rules out alias cycles.
    fn assigned_import(
        &self,
        mut assignment: Node<'t>,
        call: Node<'t>,
        callee: &str,
    ) -> Option<String> {
        let mut selector = callee.to_owned();
        let mut before = call.start_byte();
        for _ in 0..32 {
            if assignment.end_byte() > before {
                return None;
            }
            before = assignment.start_byte();
            let rhs = assignment.child_by_field_name("right")?;
            let value = self.text(rhs);
            let (_, tail) = selector.split_once('.').unwrap_or((&selector, ""));
            selector = if tail.is_empty() {
                value.to_owned()
            } else {
                format!("{value}.{tail}")
            };
            let key = value.split('.').next()?;
            if self.bg_names.wrote_member(assignment, key, &selector) {
                return None;
            }
            let (origin, binding) = self.bg_names.selected(assignment, key, &selector)?;
            match binding {
                PyValue::Alias => assignment = origin,
                PyValue::Import(module, member) if origin.end_byte() <= before => {
                    // A write in a capturing closure or through a second
                    // alias may never touch the original import spelling.
                    return (!self.bg_names.alias_mutated(call, &selector))
                        .then(|| format!("{selector} {module} {member}"));
                }
                _ => return None,
            }
        }
        None
    }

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
            match self.bg_names.selected(node, key, callee) {
                Some((stmt, PyValue::Alias)) => {
                    if let Some(spec) = self.assigned_import(stmt, node, callee) {
                        self.push_ref_at(from, &spec, 221, node);
                        return;
                    }
                    if bare {
                        kind = 223;
                    }
                }
                Some((stmt, PyValue::Import(module, member))) => {
                    if self.bg_names.wrote_member(node, key, callee) {
                        self.push_ref_at(from, callee, 223, node);
                        return;
                    }
                    if stmt.parent().is_some_and(|p| p.kind() == "module")
                        && !self.bg_names.import_writes.contains_key(&(0, key))
                        && !matches!(
                            self.bg_names.module.get(key),
                            Some((_, PyValue::Package(_)))
                        )
                    {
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

    // Upper bounds only: no wildcard ever creates a function binding.
    // Unknown expressions, escapes and mutations invalidate the whole bound.
    fn export_bound(&self, root: Node<'t>) -> Option<String> {
        let mut keys = Vec::new();
        if self.bg_names.exports.is_empty() {
            // Without __all__, accept only modules made up of assignments
            // of literal constants. No imports, calls or control flow.
            for stmt in root.named_children(&mut root.walk()) {
                if stmt.kind() == "comment" {
                    continue;
                }
                if stmt.kind() != "expression_statement" || stmt.named_child_count() != 1 {
                    return None;
                }
                let mut expr = stmt.named_child(0)?;
                while expr.kind() == "assignment" {
                    let key = expr.child_by_field_name("left")?;
                    if key.kind() != "identifier" || expr.child_by_field_name("type").is_some() {
                        return None;
                    }
                    if !self.text(key).starts_with('_') {
                        keys.push(self.text(key));
                    }
                    expr = expr.child_by_field_name("right")?;
                }
                match expr.kind() {
                    "integer" | "float" | "true" | "false" | "none" => {}
                    "string" if self.text(expr).starts_with(['\'', '"']) => {}
                    _ => return None,
                }
            }
        } else {
            if self.bg_names.exports.len() != self.src.matches("__all__").count() {
                return None;
            }
            // collect visits siblings in reverse source order. The only
            // permitted mutation is literal +=, even on a conditional path.
            for (i, &stmt) in self.bg_names.exports.iter().rev().enumerate() {
                if i == 0 {
                    if stmt.kind() != "assignment" || stmt.parent()?.parent()?.kind() != "module" {
                        return None;
                    }
                } else if stmt.kind() != "augmented_assignment"
                    || self.text(stmt.child_by_field_name("operator")?) != "+="
                {
                    return None;
                }
                let rhs = stmt.child_by_field_name("right")?;
                if !matches!(rhs.kind(), "tuple" | "list" | "expression_list") {
                    return None;
                }
                for n in rhs.named_children(&mut rhs.walk()) {
                    if n.kind() == "comment" {
                        continue;
                    }
                    if n.kind() != "string" {
                        return None;
                    }
                    let s = self.text(n);
                    let key = s
                        .strip_prefix('\'')
                        .and_then(|v| v.strip_suffix('\''))
                        .or_else(|| s.strip_prefix('"')?.strip_suffix('"'))?;
                    if key.is_empty()
                        || !key.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_')
                    {
                        return None;
                    }
                    keys.push(key);
                }
            }
        }
        // Keep the fact nonempty even for an empty export tuple.
        Some(format!("bound {}", keys.join(" ")))
    }

    // A PEP 562 hook normally makes from-package child lookup uncertain.
    // Prove only the negative branch: one literal name can be handled,
    // every other lookup raises the builtin AttributeError. Never treat
    // the positive branch as evidence of a concrete target.
    fn lazy_exception(&self) -> Option<(&'t str, Node<'t>)> {
        let names = &self.bg_names;
        let &(function, PyValue::Function) = names.module.get("__getattr__")? else {
            return None;
        };
        if names.directory_read
            && ["list", "globals"].iter().any(|key| {
                names.module.contains_key(*key)
                    || names.local.values().any(|locals| locals.contains_key(*key))
            })
        {
            return None;
        }
        if names.dynamic
            || names.module.contains_key("AttributeError")
            || names
                .local
                .get(&function.id())
                .is_some_and(|s| s.contains_key("AttributeError"))
            || function.child(0)?.kind() != "def"
        {
            return None;
        }
        let params = function.child_by_field_name("parameters")?;
        let param = params.named_child(0)?;
        if params.named_child_count() != 1 || param.kind() != "identifier" {
            return None;
        }
        let body = function.child_by_field_name("body")?;
        let branch = body.named_child(0)?;
        if branch.kind() != "if_statement" {
            return None;
        }
        let condition = branch.child_by_field_name("condition")?;
        if condition.kind() != "comparison_operator"
            || condition.child_count() != 3
            || self.text(condition.child(0)?) != self.text(param)
            || condition.child(1)?.kind() != "=="
        {
            return None;
        }
        let value = self.text(condition.child(2)?);
        let key = value
            .strip_prefix('"')
            .and_then(|v| v.strip_suffix('"'))
            .or_else(|| value.strip_prefix('\'')?.strip_suffix('\''))?;
        if key.is_empty() || !key.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_') {
            return None;
        }
        let fallback = match (
            body.named_child_count(),
            branch.child_by_field_name("alternative"),
        ) {
            (2, None) => body.named_child(1)?,
            (1, Some(other)) if other.kind() == "else_clause" => {
                let block = other.child_by_field_name("body")?;
                if block.named_child_count() != 1 {
                    return None;
                }
                block.named_child(0)?
            }
            _ => return None,
        };
        if fallback.kind() != "raise_statement" || fallback.named_child_count() != 1 {
            return None;
        }
        let error = fallback.named_child(0)?;
        if self.text(error) != "AttributeError"
            && !(error.kind() == "call"
                && self.text(error.child_by_field_name("function")?) == "AttributeError")
        {
            return None;
        }
        // Even a yield in the untaken branch makes this a generator.
        // Do not assume arbitrary error formatting is side-effect free.
        let mut todo = vec![body];
        while let Some(node) = todo.pop() {
            if node.kind() == "yield" {
                return None;
            }
            if node.start_byte() > error.start_byte()
                && matches!(
                    node.kind(),
                    "call" | "named_expression" | "attribute" | "subscript" | "await"
                )
            {
                return None;
            }
            todo.extend(node.named_children(&mut node.walk()));
        }
        Some((key, function))
    }

    fn emit_python_names(&mut self, root: Node<'t>) {
        if self.bg_names.malformed {
            self.push_ref_at(0, "*", 225, root);
            return;
        }
        if self.bg_names.wildcard {
            if self.bg_names.dynamic
                || self.bg_names.directory_read
                || !self.file_path.ends_with("/__init__.py")
            {
                self.push_ref_at(0, "*", 220, root);
                return;
            }
            // A star package remains opaque for direct exports. Retain all
            // explicit masks and let the linker prove child exclusions.
            for (module, stmt) in std::mem::take(&mut self.bg_names.stars) {
                self.push_ref_at(0, module, 226, stmt);
            }
            for (key, (stmt, _)) in std::mem::take(&mut self.bg_names.module) {
                self.push_ref_at(0, key, 220, stmt);
            }
            return;
        }
        if !self.bg_names.dynamic
            && !self.bg_names.directory_read
            && self.file_path.contains('/')
            && !self.file_path.ends_with("__init__.py")
        {
            if let Some(bound) = self.export_bound(root) {
                self.push_ref_at(0, &bound, 227, root);
            }
        }
        if self.file_path.ends_with("/__init__.py") {
            if let Some((key, hook)) = self.lazy_exception() {
                self.push_ref_at(0, key, 228, hook);
            }
        }
        let names = std::mem::take(&mut self.bg_names);
        for (&local, (n, item)) in &names.module {
            // Call sites for a modified module carry their own proven
            // prefix. Do not export the receiver through a second file.
            if names.import_writes.contains_key(&(0, local)) {
                self.push_ref_at(0, local, 220, *n);
                continue;
            }
            match item {
                PyValue::Function => self.push_ref_at(0, local, 219, *n),
                PyValue::Import(module, member) => {
                    self.push_ref_at(0, &format!("{local} {module} {member}"), 218, *n);
                }
                PyValue::Unknown
                | PyValue::Alias
                | PyValue::Class
                | PyValue::Decorated
                | PyValue::Package(_)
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
