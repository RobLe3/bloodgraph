// Build-only supplement. Reuse the parsed tree, never run a Ruby loader.
// A file is a closed provider OR a direct consumer. Mixing the roles,
// top-level control flow and transitive loads need a load-order model.
impl<'t> Walker<'t> {
    fn bg_relative(&mut self, root: Node<'t>) {
        if root.has_error()
            || (!self.src.contains("require_relative") && !self.src.contains("self."))
        {
            return;
        }
        let mut loads = Vec::new();
        let mut methods = Vec::new();
        let mut owners = Vec::new();
        for n in root.named_children(&mut root.walk()) {
            match n.kind() {
                "comment" => (),
                "module" | "class" => owners.push(n),
                "method" => methods.push(n),
                "call" if methods.is_empty() => {
                    let Some(path) = self.bg_literal_load(n) else {
                        return;
                    };
                    loads.push((path, n));
                }
                _ => return,
            }
        }
        if !owners.is_empty() && loads.is_empty() && methods.is_empty() {
            self.bg_providers(owners);
        } else if owners.is_empty() && !loads.is_empty() && !methods.is_empty() {
            self.bg_consumers(loads, methods);
        }
    }

    fn bg_literal_load(&self, n: Node<'t>) -> Option<String> {
        if n.child_by_field_name("receiver").is_some()
            || n.child_by_field_name("block").is_some()
            || self.text(n.child_by_field_name("method")?) != "require_relative"
        {
            return None;
        }
        let args = n.child_by_field_name("arguments")?;
        let string = args.named_child(0)?;
        if args.named_child_count() != 1
            || string.kind() != "string"
            || string.named_child_count() != 1
        {
            return None;
        }
        let content = string.named_child(0)?;
        if content.kind() != "string_content" {
            return None;
        }
        let raw = self.text(content);
        if raw.starts_with('/')
            || raw.ends_with('/')
            || !raw
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"_-./".contains(&b))
        {
            return None;
        }
        let joined = if let Some((dir, _)) = self.file_path.rsplit_once('/') {
            format!("{dir}/{raw}")
        } else {
            raw.to_owned()
        };
        let mut path = posix_normalize(&joined);
        if path.starts_with("../") || matches!(path.as_str(), ".." | "." | "") {
            return None;
        }
        if !path.ends_with(".rb") {
            path.push_str(".rb")
        }
        Some(path)
    }

    fn bg_providers(&mut self, owners: Vec<Node<'t>>) {
        let mut facts = Vec::new();
        let mut seen = HashSet::new();
        for owner in owners {
            let Some(name) = owner
                .child_by_field_name("name")
                .filter(|n| n.kind() == "constant")
            else {
                return;
            };
            let class = self.text(name);
            if owner.child_by_field_name("superclass").is_some() || !seen.insert(class.to_owned()) {
                return;
            }
            facts.push((class.to_owned(), 230, owner));
            let Some(body) = owner.child_by_field_name("body") else {
                continue;
            };
            for method in body.named_children(&mut body.walk()) {
                match method.kind() {
                    "comment" | "method" => continue,
                    "singleton_method"
                        if method.named_child(0).is_some_and(|n| n.kind() == "self") =>
                    {
                        ()
                    }
                    _ => return,
                }
                let Some(id) = method
                    .child_by_field_name("name")
                    .filter(|n| n.kind() == "identifier")
                else {
                    return;
                };
                let key = format!("{class}::{}", self.text(id));
                if !seen.insert(key.clone()) {
                    return;
                }
                let mut arity = 0;
                if let Some(args) = method.child_by_field_name("parameters") {
                    if !args
                        .named_children(&mut args.walk())
                        .all(|n| n.kind() == "identifier")
                    {
                        continue;
                    }
                    arity = args.named_child_count();
                }
                facts.push((format!("{key}/{arity}"), 231, method));
            }
        }
        for (key, kind, n) in facts {
            self.push_ref_at(0, &key, kind, n);
        }
    }

    fn bg_consumers(&mut self, loads: Vec<(String, Node<'t>)>, methods: Vec<Node<'t>>) {
        let mut seen = HashSet::new();
        let mut sites = Vec::new();
        for method in methods {
            let Some(id) = method
                .child_by_field_name("name")
                .filter(|n| n.kind() == "identifier")
            else {
                return;
            };
            let caller = self.text(id);
            if caller == "require_relative" || !seen.insert(caller) {
                return;
            }
            let Some(body) = method.child_by_field_name("body") else {
                continue;
            };
            let mut todo = vec![body];
            while let Some(node) = todo.pop() {
                match node.kind() {
                    "method" | "singleton_method" | "class" | "module" | "singleton_class" => {
                        return
                    }
                    "block" | "do_block" | "lambda" => continue,
                    "call" => {
                        let Some(id) = node.child_by_field_name("method") else {
                            return;
                        };
                        let name = self.text(id);
                        // Store.load(x) is a regular singleton call, not
                        // the implicit Kernel loader.
                        let receiver = node.child_by_field_name("receiver");
                        if (matches!(name, "load" | "require" | "require_relative")
                            && !receiver.is_some_and(|o| {
                                o.kind() == "constant" && self.text(o) != "Kernel"
                            }))
                            || matches!(
                                name,
                                "autoload"
                                    | "const_set"
                                    | "remove_const"
                                    | "define_singleton_method"
                                    | "class_eval"
                                    | "module_eval"
                                    | "eval"
                            )
                        {
                            return;
                        }
                        if let Some(obj) = node
                            .child_by_field_name("receiver")
                            .filter(|o| o.kind() == "constant")
                        {
                            let args = node.child_by_field_name("arguments");
                            if id.kind() == "identifier"
                                && node.child_by_field_name("block").is_none()
                                && !args.is_some_and(|a| {
                                    a.named_children(&mut a.walk()).any(|n| {
                                        matches!(
                                            n.kind(),
                                            "splat_argument"
                                                | "hash_splat_argument"
                                                | "block_argument"
                                                | "forward_argument"
                                                | "pair"
                                        )
                                    })
                                })
                            {
                                let count = args.map_or(0, |n| n.named_child_count());
                                sites.push((
                                    format!(
                                        "{} {caller} {}::{name}/{count}",
                                        self.line_of(method),
                                        self.text(obj)
                                    ),
                                    node,
                                ));
                            }
                        }
                    }
                    _ => (),
                }
                todo.extend(node.named_children(&mut node.walk()));
            }
        }
        if sites.is_empty() {
            return;
        }
        for (path, n) in loads {
            self.push_ref_at(0, &path, 229, n);
        }
        for (key, n) in sites {
            self.push_ref_at(0, &key, 232, n);
        }
    }
}
