// Compiled inside the pinned walker. Keep this table per file, never across
// edits. A function's row alone cannot distinguish two block-scoped locals.
#[derive(Clone, Copy)]
pub(super) enum Init<'t> {
    New(&'t str),
    Factory(usize, &'t str),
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

    fn block_locals(&self, block: Node<'t>) -> Locals<'t> {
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
                        let init = binding
                            .child_by_field_name("value")
                            .filter(|_| stmt.child(0).is_some_and(|tok| tok.kind() == "const"))
                            .filter(|_| binding.child_by_field_name("type").is_none())
                            .and_then(|value| self.initializer(value))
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

    // A const can be visible in a nested statement block. Never infer
    // through a function, loop binding, catch parameter or class boundary.
    fn local_receiver(&mut self, recv: Node<'t>) -> Option<Option<Init<'t>>> {
        if !self.variant.is_ts() {
            return None;
        }
        let mut p = recv;
        let mut blocks = 0;
        while let Some(parent) = p.parent() {
            p = parent;
            match p.kind() {
                "statement_block" => (),
                "program" | "for_statement" | "for_in_statement" | "catch_clause"
                | "method_definition" | "class_body" | "switch_body" => return None,
                kind if super::is_function_type(kind) => return None,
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
            return Some(binding.and_then(|(end, init)| {
                let unshadowed = match init {
                    Init::New(class) => !locals.contains_key(class),
                    Init::Factory(_, name) => {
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
