// Included inside the Ruby walker. Keep syntax evidence separate from
// lookup: another file can reopen the same class after an incremental edit.
impl<'t> Walker<'t> {
    // Declarations inside conditionals or generated bodies cannot establish
    // an unconditional owner. A damaged sibling need not hide a clean name.
    fn bg_direct_class(&self, mut n: Node<'t>) -> bool {
        while let Some(parent) = n.parent() {
            match parent.kind() {
                "program" => return true,
                "body_statement" | "module" | "class" => n = parent,
                _ => return false,
            }
        }
        false
    }

    fn bg_class_method(&mut self, row: u32, node: Node<'t>) {
        if let Some(arity) = self.bg_self_arity(node) {
            self.push_ref_at(row, &arity, 237, node);
        }
    }

    fn bg_self_arity(&self, node: Node<'t>) -> Option<String> {
        if !is_class_method(node) || node.has_error() {
            return None;
        }
        let body = node.parent().filter(|n| n.kind() == "body_statement")?;
        let owner = body.parent()?;
        let receiver = match (node.kind(), owner.kind()) {
            ("singleton_method", "class") => node.named_child(0)?,
            ("method", "singleton_class") => owner.named_child(0)?,
            _ => return None,
        };
        if receiver.kind() != "self" {
            return None;
        }
        // Class-side visibility changes, aliases, and dynamic definitions
        // require execution order. Don't infer a public singleton then.
        let outer = if owner.kind() == "singleton_class" {
            let outer = owner.parent()?;
            if outer.parent()?.kind() != "class" {
                return None;
            }
            outer
        } else {
            body
        };
        for sibling in outer.named_children(&mut outer.walk()) {
            match sibling.kind() {
                "comment" | "method" | "singleton_method" => (),
                "singleton_class" if sibling.named_child(0)?.kind() == "self" => {
                    let block = sibling.child_by_field_name("body")?;
                    if block
                        .named_children(&mut block.walk())
                        .any(|n| !matches!(n.kind(), "method" | "comment"))
                    {
                        return None;
                    }
                }
                // Bare instance visibility and mixins do not set the
                // visibility of a method in a separate singleton body.
                "identifier"
                    if matches!(self.text(sibling), "protected" | "private" | "public") =>
                {
                    ()
                }
                "call"
                    if owner.kind() == "singleton_class"
                        && sibling.child_by_field_name("receiver").is_none()
                        && matches!(
                            self.text(sibling.child_by_field_name("method")?),
                            "protected"
                                | "private"
                                | "public"
                                | "include"
                                | "prepend"
                                | "before_action"
                        ) =>
                {
                    ()
                }
                _ => return None,
            }
        }
        let Some(params) = node.child_by_field_name("parameters") else {
            return Some("0".into());
        };
        if params.named_child_count() == 1 && params.named_child(0)?.kind() == "splat_parameter" {
            return Some("*".into());
        }
        params
            .named_children(&mut params.walk())
            .all(|n| n.kind() == "identifier")
            .then(|| params.named_child_count().to_string())
    }

    fn bg_class_call(&mut self, caller: u32, node: Node<'t>, receiver: Node<'t>, method: &str) {
        if node.has_error() || node.child_by_field_name("block").is_some() {
            return;
        }
        let args = node.child_by_field_name("arguments");
        if args.is_some_and(|a| {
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
        }) {
            return;
        }
        let count = args.map_or(0, |n| n.named_child_count());
        self.push_ref_at(
            caller,
            &format!("{} {method} {count}", self.text(receiver)),
            238,
            node,
        );
    }
}

// A class can be replaced without a second class declaration. Keep the
// mutation site's namespace even if the file contains no class of its own.
impl<'t> Walker<'t> {
    fn bg_class_barriers(&mut self, root: Node<'t>) {
        if ![
            "::",
            "const_set",
            "remove_const",
            "private_class_method",
            "define_singleton_method",
        ]
        .iter()
        .any(|key| self.src.contains(key))
        {
            return;
        }
        let mut todo = vec![root];
        while let Some(node) = todo.pop() {
            todo.extend(node.named_children(&mut node.walk()));
            if let Some((path, kind)) = self.bg_class_mutation(node) {
                self.push_ref_at(0, &path, kind, node);
            }
        }
    }

    fn bg_class_mutation(&self, n: Node<'t>) -> Option<(String, u8)> {
        let path = |v: Node<'t>| is_constant_path(v).then(|| self.text(v).trim_start_matches("::"));
        if matches!(n.kind(), "assignment" | "operator_assignment") {
            let lhs = n.child_by_field_name("left")?;
            if lhs.kind() == "scope_resolution" {
                return Some((path(lhs)?.to_owned(), 239));
            }
        }
        if n.kind() != "call" {
            return None;
        }
        let object = path(n.child_by_field_name("receiver")?)?;
        let mut method = self.text(n.child_by_field_name("method")?);
        let args = n.child_by_field_name("arguments")?;
        let mut index = 0;
        if matches!(method, "send" | "__send__" | "public_send") {
            method = self.text(args.named_child(0)?).strip_prefix(':')?;
            index = 1;
        }
        match method {
            "private_class_method" | "define_singleton_method" => Some((object.to_owned(), 240)),
            "const_set" | "remove_const" => {
                let key = self.text(args.named_child(index)?);
                let name = key
                    .strip_prefix(':')
                    .or_else(|| key.strip_prefix('"')?.strip_suffix('"'))
                    .or_else(|| key.strip_prefix('\'')?.strip_suffix('\''));
                let target = match name {
                    Some(name) if name.chars().all(|c| c == '_' || c.is_alphanumeric()) => {
                        format!("{object}::{name}")
                    }
                    _ => object.to_owned(),
                };
                Some((target, 239))
            }
            _ => None,
        }
    }
}
