// Included in the pinned Ruby walker. Parameter declarations, not the
// identifiers in their default expressions, hide bare calls in a block.
impl<'t> Walker<'t> {
    fn visit_for_calls_and_structure(&mut self, node: Node<'t>) {
        stack_guard!();
        match node.kind() {
            "class" | "module" | "singleton_class" | "method" | "singleton_method" => {
                let outer = std::mem::take(&mut self.bg_locals);
                self.bg_visit_body(node);
                self.bg_locals = outer;
            }
            "do_block" | "block" | "lambda" => {
                let Some(parameters) = node.child_by_field_name("parameters") else {
                    return self.bg_visit_body(node);
                };
                let mut names = Vec::new();
                let mut pending = vec![parameters];
                while let Some(parameter) = pending.pop() {
                    let name = match parameter.kind() {
                        "block_parameters" | "lambda_parameters" | "destructured_parameter" => {
                            pending.extend(parameter.named_children(&mut parameter.walk()));
                            continue;
                        }
                        "identifier" => parameter,
                        "optional_parameter"
                        | "keyword_parameter"
                        | "splat_parameter"
                        | "hash_splat_parameter"
                        | "block_parameter" => {
                            let Some(id) = parameter.child_by_field_name("name") else {
                                continue;
                            };
                            id
                        }
                        _ => continue,
                    };
                    if name.kind() == "identifier" && !name.is_missing() {
                        let key = self.text(name);
                        *self.bg_locals.entry(key).or_default() += 1;
                        names.push(key);
                    }
                }
                self.bg_visit_body(node);
                for name in names {
                    let count = self.bg_locals.get_mut(name).unwrap();
                    *count -= 1;
                    if *count == 0 {
                        self.bg_locals.remove(name);
                    }
                }
            }
            _ => self.bg_visit_body(node),
        }
    }
}
