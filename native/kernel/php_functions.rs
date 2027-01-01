// Build-only extension of the pinned PHP walker. A namespace import
// chooses a function name, not a file. Record loading separately.
#[derive(Default)]
struct PhpFunctions {
    namespace: String,
    // ASCII PHP names compare case-insensitively. A collision is a veto.
    imports: HashMap<String, Option<(usize, String)>>,
}

impl<'t> Walker<'t> {
    fn bg_function_scope(&mut self, root: Node<'t>) -> Option<PhpFunctions> {
        if root.has_error() {
            return None;
        }
        let mut scope = PhpFunctions::default();
        let mut loads = Vec::new();
        let mut reachable = true;
        for child in root.named_children(&mut root.walk()) {
            match child.kind() {
                "namespace_definition" => {
                    // The pinned walker's owner stack models one flat namespace.
                    if !scope.namespace.is_empty() || child.child_by_field_name("body").is_some() {
                        return None;
                    }
                    let ns = self.text(child.child_by_field_name("name")?);
                    scope.namespace = format!("{}\\", ns.to_ascii_lowercase());
                }
                "namespace_use_declaration" => {
                    let group = child.child_by_field_name("body");
                    let prefix = if group.is_some() {
                        let name = child
                            .named_children(&mut child.walk())
                            .find(|c| c.kind() == "namespace_name")?;
                        format!("{}\\", self.text(name))
                    } else {
                        String::new()
                    };
                    let clauses = group.unwrap_or(child);
                    // In a comma list the grammar puts "function" on
                    // the first clause. Mixed groups type each member.
                    let mut list_type = child.child_by_field_name("type");
                    for clause in clauses.named_children(&mut clauses.walk()) {
                        if clause.kind() != "namespace_use_clause" {
                            continue;
                        }
                        let ty = clause.child_by_field_name("type").or(list_type);
                        if group.is_none() {
                            list_type = ty;
                        }
                        if !ty.is_some_and(|t| t.kind() == "function") {
                            continue;
                        }
                        let name = clause
                            .named_children(&mut clause.walk())
                            .find(|n| matches!(n.kind(), "name" | "qualified_name"))?;
                        let full = format!("{prefix}{}", self.text(name).trim_start_matches('\\'))
                            .to_ascii_lowercase();
                        let alias = clause
                            .child_by_field_name("alias")
                            .map(|n| self.text(n).to_ascii_lowercase())
                            .unwrap_or_else(|| full.rsplit('\\').next().unwrap().to_owned());
                        scope
                            .imports
                            .entry(alias)
                            .and_modify(|e| *e = None)
                            .or_insert(Some((child.end_byte(), full)));
                    }
                }
                "expression_statement" if reachable => {
                    if let Some(expr) = child.named_child(0) {
                        if matches!(
                            expr.kind(),
                            "require_expression" | "require_once_expression"
                        ) {
                            if let Some(path) = self.bg_required_path(expr) {
                                loads.push((path, expr));
                            }
                        } else if matches!(expr.kind(), "throw_expression" | "exit_statement") {
                            reachable = false;
                        }
                    }
                }
                "return_statement" | "exit_statement" => reachable = false,
                _ => {}
            }
        }
        // The compiler rejects redeclaring an import as a local function.
        if !scope.imports.is_empty() {
            for child in root.named_children(&mut root.walk()) {
                if child.kind() == "function_definition" {
                    let name = self
                        .text(child.child_by_field_name("name")?)
                        .to_ascii_lowercase();
                    if let Some(binding) = scope.imports.get_mut(&name) {
                        *binding = None;
                    }
                }
            }
        }
        for (path, node) in loads {
            self.push_ref_at(0, &format!("{} {path}", node.end_byte()), 189, node);
        }
        Some(scope)
    }

    fn bg_required_path(&self, node: Node<'t>) -> Option<String> {
        let mut arg = node.named_child(0)?;
        if arg.kind() == "parenthesized_expression" {
            arg = arg.named_child(0)?;
        }
        let parts = php_concat_parts(arg, self.src)?;
        let (head, rest) = parts.split_first()?;
        if !self.text(*head).eq_ignore_ascii_case("__DIR__") {
            return None;
        }
        let mut suffix = String::new();
        for part in rest {
            suffix.push_str(self.php_literal_text(*part)?);
        }
        let mut path: Vec<_> = self.file_path.split('/').collect();
        path.pop();
        for part in suffix.strip_prefix('/')?.split('/') {
            match part {
                "." => {}
                ".." => {
                    path.pop()?;
                }
                "" => return None,
                name if name.contains('\\') => return None,
                name => path.push(name),
            }
        }
        Some(path.join("/"))
    }

    fn bg_declare_function(&mut self, row: u32, node: Node<'t>, name: &str) {
        if let Some(scope) = &self.bg_functions {
            let full = format!("{}{}", scope.namespace, name.to_ascii_lowercase());
            let direct = node.parent().is_some_and(|p| p.id() == self.root.id());
            self.push_ref_at(row, &full, if direct { 190 } else { 188 }, node);
        }
    }

    fn bg_function_call(&mut self, caller: u32, node: Node<'t>) -> bool {
        if node.kind() != "function_call_expression" {
            return false;
        }
        let Some(func) = node.child_by_field_name("function") else {
            return false;
        };
        let Some(scope) = &self.bg_functions else {
            return false;
        };
        let full = match func.kind() {
            "name" if !scope.imports.is_empty() => {
                let key = self.text(func).to_ascii_lowercase();
                match scope.imports.get(&key) {
                    Some(Some((start, target))) if *start <= node.start_byte() => target.clone(),
                    Some(None) => return true,
                    _ => return false,
                }
            }
            "qualified_name" if self.text(func).starts_with('\\') => {
                self.text(func)[1..].to_ascii_lowercase()
            }
            _ => return false,
        };
        // PHP 8.1 first-class callable syntax obtains a value without calling.
        if node.child_by_field_name("arguments").is_some_and(|args| {
            args.named_children(&mut args.walk())
                .any(|n| n.kind() == "variadic_placeholder")
        }) {
            self.push_ref_at(caller, &full, edge_kind_index("references").unwrap(), node);
        } else {
            // Top-level expressions run immediately. A function body
            // can be invoked after later requires. Preserve byte order
            // even for calls sharing a line with a require.
            let position = if matches!(
                self.stack.last().map(|s| s.kind),
                Some("file" | "namespace")
            ) {
                node.start_byte()
            } else {
                self.src.len()
            };
            self.push_ref_at(caller, &format!("{position} {full}"), 191, node);
        }
        true
    }
}
