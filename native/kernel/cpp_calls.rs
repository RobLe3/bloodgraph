// Private ABI facts for the current parse only. Never resolve a bare name
// across files, or transport an unremapped row number through the .mm split.
impl<'t> Walker<'t> {
    fn bg_cpp_definition(&mut self, node: Node<'t>, row: u32) -> Option<()> {
        if self.variant != Variant::Cpp
            || node.kind() != "function_definition"
            || node.has_error()
            || node.child_by_field_name("body").is_none()
            || node
                .children(&mut node.walk())
                .any(|n| n.kind() == "virtual")
        {
            return None;
        }
        let decl = node.child_by_field_name("declarator")?;
        if decl.kind() != "function_declarator"
            || !matches!(
                decl.child_by_field_name("declarator")?.kind(),
                "identifier" | "field_identifier"
            )
            || decl
                .named_children(&mut decl.walk())
                .any(|n| n.kind() == "virtual_specifier")
        {
            return None;
        }
        let mut parent = node.parent()?;
        let mut qualified = false;
        while parent.kind() != "translation_unit" {
            match parent.kind() {
                "namespace_definition" | "class_specifier" | "struct_specifier" => {
                    parent.child_by_field_name("name")?;
                    qualified = true;
                }
                "field_declaration_list" => {
                    let mut public = parent.parent()?.kind() == "struct_specifier";
                    for item in parent.named_children(&mut parent.walk()) {
                        if item.start_byte() >= node.start_byte() {
                            break;
                        }
                        if item.kind() == "access_specifier" {
                            public = self.text(item).trim_end_matches(':') == "public";
                        }
                    }
                    if !public {
                        return None;
                    }
                }
                "declaration_list" => (),
                _ => return None,
            }
            parent = parent.parent()?;
        }
        if !qualified {
            return None;
        }
        let params = decl.child_by_field_name("parameters")?;
        let mut arity = 0;
        for param in params
            .children(&mut params.walk())
            .filter(|n| !n.is_extra())
        {
            match param.kind() {
                "parameter_declaration" if self.text(param) == "void" => (),
                "parameter_declaration" => arity += 1,
                "(" | ")" | "," => (),
                _ => return None,
            }
        }
        self.push_ref_at(row, &arity.to_string(), 162, node);
        Some(())
    }

    // Some prototypes never receive symbol rows. Even an unindexed overload
    // must block a same-name link. Prefer missing evidence over a guessed tie.
    fn bg_cpp_prototype(&mut self, node: Node<'t>) {
        if self.variant != Variant::Cpp
            || !matches!(node.kind(), "declaration" | "field_declaration")
        {
            return;
        }
        for mut decl in node.children_by_field_name("declarator", &mut node.walk()) {
            while let Some(inner) = decl.child_by_field_name("declarator") {
                if decl.kind() == "function_declarator" {
                    let mut parts = vec![self.text(inner)];
                    let mut scope = node.parent();
                    while let Some(owner) = scope {
                        if matches!(
                            owner.kind(),
                            "namespace_definition" | "class_specifier" | "struct_specifier"
                        ) {
                            if let Some(name) = owner.child_by_field_name("name") {
                                parts.push(self.text(name));
                            }
                        }
                        scope = owner.parent();
                    }
                    parts.reverse();
                    self.push_ref_at(0, &parts.join("::"), 161, node);
                    break;
                }
                decl = inner;
            }
        }
    }

    fn bg_cpp_call(&self, node: Node<'t>) -> Option<String> {
        if self.variant != Variant::Cpp || node.has_error() {
            return None;
        }
        let func = node.child_by_field_name("function")?;
        let argc = self.bg_argc(node)?;
        let (head, member) = if func.kind() == "qualified_identifier" {
            (self.text(func).split_once("::")?.0, None)
        } else {
            let (recv, method) = self.bg_arrow(func)?;
            (recv, Some(method))
        };
        let owner = self.bg_call_owner(node, head)?;
        if owner.kind() != "function_definition"
            || !matches!(
                owner.parent()?.kind(),
                "translation_unit" | "linkage_specification"
            )
        {
            return None;
        }
        let decl = owner.child_by_field_name("declarator")?;
        if decl.child_by_field_name("declarator")?.kind() != "identifier" {
            return None;
        }
        let Some(method) = member else {
            return Some(format!(
                "function {argc} {}",
                self.text(func).trim_start_matches("::")
            ));
        };
        let params = decl.child_by_field_name("parameters")?;
        let mut found = None;
        for param in params
            .named_children(&mut params.walk())
            .filter(|n| !n.is_extra())
        {
            let Some(ptr) = param.child_by_field_name("declarator") else {
                continue;
            };
            if ptr.kind() != "pointer_declarator" {
                continue;
            }
            let name = ptr.child_by_field_name("declarator")?;
            if name.kind() == "identifier" && self.text(name) == head {
                let ty = param.child_by_field_name("type")?;
                if !matches!(ty.kind(), "qualified_identifier" | "type_identifier")
                    || found.is_some()
                {
                    return None;
                }
                found = Some(self.text(ty).trim_start_matches("::"));
            }
        }
        Some(format!("method {argc} {}::{method}", found?))
    }
}
