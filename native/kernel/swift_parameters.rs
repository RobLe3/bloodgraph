// Keep the parameter type on direct Swift calls. Package membership is
// established later, using the complete transaction, not the directory alone.
impl<'t> Walker<'t> {
    fn bg_target_function(&mut self, row: u32, kind: &str, func: Node<'t>) {
        // The upstream walker keeps extensions as class symbols to
        // preserve their members. They do not declare a second type.
        if kind == "class"
            && func.kind() == "class_declaration"
            && func
                .child_by_field_name("name")
                .is_some_and(|id| id.kind() == "user_type")
            && func
                .children(&mut func.walk())
                .any(|n| n.kind() == "extension")
        {
            self.push_ref_at(row, "extension", 196, func);
            return;
        }
        if !matches!(kind, "method" | "function")
            || self.tree_has_error
            || !self.file_path.split('/').any(|p| p == "Sources")
            || func.kind() != "function_declaration"
            || bg_conditional_owner(func, self.src)
            || func.named_children(&mut func.walk()).any(|n| {
                matches!(n.kind(), "type_parameters" | "type_constraints")
                    || (n.kind() == "modifiers"
                        && self
                            .text(n)
                            .split_whitespace()
                            .any(|w| !matches!(w, "public" | "internal" | "final")))
            })
        {
            return;
        }
        let (Some(parent), Some(body)) = (func.parent(), func.child_by_field_name("body")) else {
            return;
        };
        if kind == "method" {
            let Some(owner) = parent.parent() else { return };
            if parent.kind() != "class_body"
                || owner.kind() != "class_declaration"
                || !owner.parent().is_some_and(|p| p.kind() == "source_file")
                || func
                    .named_children(&mut func.walk())
                    .any(|p| p.kind() == "parameter")
            {
                return;
            }
            let (Some(ty), Some(name)) = (
                owner.child_by_field_name("name"),
                func.child_by_field_name("name"),
            ) else {
                return;
            };
            let head = self.src[owner.start_byte()..parent.start_byte()].trim();
            let ty = self.text(ty);
            if [
                "struct",
                "public struct",
                "internal struct",
                "final class",
                "public final class",
                "internal final class",
            ]
            .iter()
            .any(|prefix| head == format!("{prefix} {ty}"))
            {
                self.push_ref_at(row, &format!("{ty}::{}", self.text(name)), 198, func);
            }
            return;
        }
        if parent.kind() != "source_file"
            || parent
                .named_children(&mut parent.walk())
                .any(|n| n.kind() == "import_declaration")
        {
            return;
        }
        let mut params = HashMap::new();
        for p in func
            .named_children(&mut func.walk())
            .filter(|p| p.kind() == "parameter")
        {
            let Some(id) = p.child_by_field_name("name") else {
                return;
            };
            let key = self.text(id);
            if id.kind() != "simple_identifier" || key == "_" {
                continue;
            }
            // Keep one optional or array layer for checked local binding.
            let Some((_, ty)) = self.text(p).split_once(':') else {
                return;
            };
            let ty = ty.trim();
            let simple = ty
                .strip_suffix('?')
                .or_else(|| ty.strip_prefix('[')?.strip_suffix(']'))
                .unwrap_or(ty);
            if simple.is_empty()
                || !simple
                    .chars()
                    .all(|c| c == '_' || c.is_ascii_alphanumeric())
            {
                continue;
            }
            if params.insert(key, ty).is_some() {
                return;
            }
        }
        if params.is_empty() {
            return;
        }
        let Some(block) = body.named_child(0).filter(|n| n.kind() == "statements") else {
            return;
        };
        let mut blocks = vec![(block, params)];
        let mut sites = Vec::new();
        // Keep bindings local to the branch that introduces them. guard
        // changes the following statements, never its own else block.
        while let Some((block, mut scope)) = blocks.pop() {
            for stmt in block
                .named_children(&mut block.walk())
                .filter(|s| !s.is_extra())
            {
                match stmt.kind() {
                    "if_statement" | "guard_statement" => {
                        let guard = stmt.kind() == "guard_statement";
                        let parts: Vec<_> = stmt.named_children(&mut stmt.walk()).collect();
                        if !matches!(parts.len(), 4..=6)
                            || self.text(parts[0]) != "let"
                            || parts[0].kind() != "value_binding_pattern"
                            || parts[1].kind() != "simple_identifier"
                            || parts[2].kind() != "simple_identifier"
                            || stmt.child_by_field_name("bound_identifier") != Some(parts[1])
                        {
                            return;
                        }
                        let introduced = self.text(parts[1]);
                        let source = self.text(parts[2]);
                        let mut inner = scope.clone();
                        inner.remove(introduced);
                        if let Some(ty) = scope.get(source).and_then(|ty| ty.strip_suffix('?')) {
                            inner.insert(introduced, ty);
                        }
                        if guard {
                            if parts.len() != 5
                                || parts[3].kind() != "else"
                                || parts[4].kind() != "statements"
                            {
                                return;
                            }
                            blocks.push((parts[4], scope));
                            scope = inner;
                        } else {
                            if parts[3].kind() != "statements" {
                                return;
                            }
                            blocks.push((parts[3], inner));
                            if parts.len() != 4 {
                                if parts.len() != 6
                                    || parts[4].kind() != "else"
                                    || parts[5].kind() != "statements"
                                {
                                    return;
                                }
                                blocks.push((parts[5], scope.clone()));
                            }
                        }
                        continue;
                    }
                    "for_statement" => {
                        let (Some(pat), Some(source), Some(inner)) = (
                            stmt.child_by_field_name("item"),
                            stmt.child_by_field_name("collection"),
                            stmt.named_child(2),
                        ) else {
                            return;
                        };
                        let Some(id) = pat.child_by_field_name("bound_identifier") else {
                            return;
                        };
                        if stmt.named_child_count() != 3
                            || self.text(pat) != self.text(id)
                            || source.kind() != "simple_identifier"
                            || inner.kind() != "statements"
                        {
                            return;
                        }
                        let mut local = scope.clone();
                        local.remove(self.text(id));
                        if let Some(ty) = scope
                            .get(self.text(source))
                            .and_then(|ty| ty.strip_prefix('[')?.strip_suffix(']'))
                        {
                            local.insert(self.text(id), ty);
                        }
                        blocks.push((inner, local));
                        continue;
                    }
                    _ => (),
                }
                let mut pending = vec![stmt];
                while let Some(n) = pending.pop() {
                    match n.kind() {
                        "statements"
                        | "value_binding_pattern"
                        | "lambda_literal"
                        | "function_declaration"
                        | "class_declaration"
                        | "property_declaration"
                        | "pattern"
                        | "typealias_declaration" => return,
                        "call_expression"
                            if n.named_child_count() == 2
                                && n.named_child(1).is_some_and(|v| self.text(v) == "()") =>
                        {
                            if let Some(key) = self.bg_parameter_call(n, &scope) {
                                sites.push((key, n));
                            }
                        }
                        _ => (),
                    }
                    pending.extend(n.named_children(&mut n.walk()));
                }
            }
        }
        for (key, site) in sites {
            self.push_ref_at(row, &key, 199, site);
        }
    }

    fn bg_parameter_call(&self, n: Node<'t>, scope: &HashMap<&str, &str>) -> Option<String> {
        let f = n
            .named_child(0)
            .filter(|v| v.kind() == "navigation_expression")?;
        let obj = f
            .child_by_field_name("target")
            .filter(|v| v.kind() == "simple_identifier")?;
        let member = f
            .child_by_field_name("suffix")?
            .child_by_field_name("suffix")
            .filter(|v| v.kind() == "simple_identifier")?;
        let ty = scope.get(self.text(obj))?;
        let name = self.text(member);
        (!ty.ends_with(['?', ']']) && self.text(f) == format!("{}.{name}", self.text(obj)))
            .then(|| format!("{ty}::{name}"))
    }
}
