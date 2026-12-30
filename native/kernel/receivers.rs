// Compiled inside the pinned walker. Keep this table per file, never across
// edits. A function's row alone cannot distinguish two block-scoped locals.
pub(super) type Locals<'t> = std::collections::HashMap<&'t str, Option<(usize, &'t str)>>;

impl<'t> Walker<'t> {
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
                            continue;
                        }
                        let init = binding
                            .child_by_field_name("value")
                            .filter(|value| value.kind() == "new_expression")
                            .filter(|_| stmt.child(0).is_some_and(|tok| tok.kind() == "const"))
                            .filter(|_| binding.child_by_field_name("type").is_none())
                            .and_then(|value| value.child_by_field_name("constructor"))
                            .filter(|ctor| ctor.kind() == "identifier")
                            .map(|ctor| (binding.end_byte(), self.text(ctor)));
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

    // Only the immediate statement block is authoritative. Never infer a
    // construction across another function, catch binding or loop boundary.
    // None = no block binding. Some(None) masks a parameter or import,
    // but does not prove which instance owns the method.
    fn local_receiver(&mut self, recv: Node<'t>) -> Option<Option<&'t str>> {
        if !self.variant.is_ts() {
            return None;
        }
        let mut p = recv;
        let block = loop {
            p = p.parent()?;
            match p.kind() {
                "statement_block" => break p,
                "program" | "for_statement" | "for_in_statement" | "catch_clause"
                | "method_definition" | "class_body" => return None,
                kind if super::is_function_type(kind) => return None,
                _ => {}
            }
        };
        let key = block.id();
        if !self.bg_locals.contains_key(&key) {
            let locals = self.block_locals(block);
            self.bg_locals.insert(key, locals);
        }
        let locals = self.bg_locals.get(&key)?;
        let binding = *locals.get(self.text(recv))?;
        Some(binding.and_then(|(end, class)| {
            (end <= recv.start_byte() && !locals.contains_key(class)).then_some(class)
        }))
    }
}
