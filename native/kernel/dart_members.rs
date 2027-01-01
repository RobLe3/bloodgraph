// Link a class-qualified invocation only when the declaration and its
// argument shape are known in this unit. Instance methods are not targets.
struct BgMember<'t> {
    row: u32,
    constructor: bool,
    constant: bool,
    params: Node<'t>,
}

struct BgSelection<'t> {
    class: Node<'t>,
    member: Node<'t>,
    args: Node<'t>,
    constructor: bool,
    constant: bool,
}

impl<'t> Walker<'t> {
    fn bg_fits(&self, params: Node<'t>, args: Node<'t>) -> bool {
        let mut positional = 0;
        let mut names = HashSet::new();
        for arg in args.named_children(&mut args.walk()) {
            match arg.kind() {
                "argument" if names.is_empty() => positional += 1,
                "named_argument" => {
                    let Some(id) = arg.named_child(0).and_then(|l| l.named_child(0)) else {
                        return false;
                    };
                    if !names.insert(self.text(id)) {
                        return false;
                    }
                }
                _ if is_comment(arg) => {}
                _ => return false,
            }
        }
        let mut required = 0;
        let mut optional = 0;
        for param in params.named_children(&mut params.walk()) {
            match param.kind() {
                "formal_parameter" => required += 1,
                "optional_formal_parameters" => {
                    let named = self.text(param).starts_with('{');
                    let mut needed = false;
                    for p in param.children(&mut param.walk()) {
                        if p.kind() == "required" {
                            needed = true;
                        }
                        if p.kind() != "formal_parameter" {
                            continue;
                        }
                        if named {
                            let Some(id) = p.child_by_field_name("name").or_else(|| {
                                p.named_child(0)
                                    .filter(|c| c.kind() == "constructor_param")
                                    .and_then(|c| c.named_child(1))
                            }) else {
                                return false;
                            };
                            if !names.remove(self.text(id)) && needed {
                                return false;
                            }
                        } else {
                            optional += 1;
                        }
                        needed = false;
                    }
                }
                _ if is_comment(param) => {}
                _ => return false,
            }
        }
        names.is_empty() && (required..=required + optional).contains(&positional)
    }

    fn bg_selection(&self, n: Node<'t>) -> Option<BgSelection<'t>> {
        let (class, member, args, constructor) = match n.kind() {
            "selector" => {
                let part = n.named_child(0)?;
                if part.kind() != "argument_part" || part.named_child_count() != 1 {
                    return None;
                }
                let dot = prev_named(n)?;
                let head = prev_named(dot)?;
                let generic = head.kind() == "selector"
                    && head.named_child_count() == 1
                    && head
                        .named_child(0)
                        .is_some_and(|t| t.kind() == "type_arguments");
                let class = if generic { prev_named(head)? } else { head };
                let select = dot.named_child(0)?;
                if class.kind() != "identifier"
                    || dot.kind() != "selector"
                    || select.kind() != "unconditional_assignable_selector"
                    || !self.text(dot).starts_with('.')
                {
                    return None;
                }
                (class, select.named_child(0)?, part.named_child(0)?, generic)
            }
            "relational_expression" => {
                // Tree-sitter can read C<T>.named() as two comparisons.
                let site = self.misparsed_ctor(n)?;
                if site.head != site.type_name {
                    return None;
                }
                let args = next_named(site.name.parent()?)?
                    .named_child(0)?
                    .named_child(0)?;
                (site.type_name, site.name, args, true)
            }
            "new_expression" | "const_object_expression" => {
                let mut kids = n
                    .named_children(&mut n.walk())
                    .filter(|c| !is_comment(*c) && c.kind() != "const_builtin")
                    .collect::<Vec<_>>();
                let args = kids.pop()?;
                let member = kids.pop()?;
                if kids.last()?.kind() == "type_arguments" {
                    kids.pop();
                }
                if kids.len() != 1 || kids[0].kind() != "type_identifier" {
                    return None;
                }
                (kids[0], member, args, true)
            }
            _ => return None,
        };
        if member.kind() != "identifier" || args.kind() != "arguments" {
            return None;
        }
        Some(BgSelection {
            class,
            member,
            args,
            constructor,
            constant: n.kind() == "const_object_expression",
        })
    }

    // Only members declared in this class participate in lexical
    // shadowing. An inherited field doesn't hide a library declaration.
    fn bg_member_masks(&self, root: Node<'t>) -> HashMap<&'t str, HashSet<&'t str>> {
        let mut masks = HashMap::new();
        for class in root.named_children(&mut root.walk()) {
            if class.kind() != "class_definition" {
                continue;
            }
            let Some(name) = class.child_by_field_name("name") else {
                continue;
            };
            let mut work = vec![class];
            let blocked = masks.entry(self.text(name)).or_insert_with(HashSet::new);
            while let Some(n) = work.pop() {
                let id = match n.kind() {
                    "class_definition"
                    | "class_body"
                    | "declaration"
                    | "method_signature"
                    | "type_parameters"
                    | "initialized_identifier_list"
                    | "static_final_declaration_list" => {
                        work.extend(n.named_children(&mut n.walk()));
                        continue;
                    }
                    "initialized_identifier" | "static_final_declaration" | "type_parameter" => {
                        n.named_child(0)
                    }
                    "function_signature" | "getter_signature" | "setter_signature" => {
                        n.child_by_field_name("name")
                    }
                    _ => None,
                };
                if let Some(id) = id {
                    blocked.insert(self.text(id));
                }
            }
        }
        masks
    }

    fn bg_members(&mut self, root: Node<'t>) {
        if self.bg_classes.is_empty() {
            return;
        }
        let mut targets = HashMap::new();
        for scope in &self.value_scopes {
            let node = scope.node;
            let Some(class) = self.enclosing_type_name(node) else {
                continue;
            };
            if !matches!(self.bg_classes.get(class), Some(Some(_))) {
                continue;
            }
            let ctor = self.constructor_signature(node);
            let sig = if let Some(c) = ctor {
                if scope.name == class || self.ctor_info(node).is_none() {
                    continue;
                }
                c
            } else if self.is_static_of(node) {
                let Some(f) = node
                    .named_children(&mut node.walk())
                    .find(|c| c.kind() == "function_signature")
                else {
                    continue;
                };
                f
            } else {
                continue;
            };
            let Some(params) = sig
                .named_children(&mut sig.walk())
                .find(|p| p.kind() == "formal_parameter_list")
            else {
                continue;
            };
            let target = BgMember {
                row: scope.row,
                constructor: ctor.is_some(),
                constant: self.text(sig).starts_with("const "),
                params,
            };
            targets
                .entry((class, scope.name.as_str()))
                .and_modify(|t| *t = None)
                .or_insert(Some(target));
        }
        if targets.is_empty() {
            return;
        }
        let masks = self.bg_member_masks(root);
        let calls = edge_kind_index("calls").unwrap();
        let refs = edge_kind_index("references").unwrap();
        for scope in &self.value_scopes {
            let node = scope.node;
            let mut work = vec![node];
            match node.kind() {
                "function_signature" if node.parent() == Some(root) => {}
                "method_signature" => {}
                "static_final_declaration" => {}
                _ => continue,
            }
            if node.kind() != "static_final_declaration" {
                let Some(body) = self.resolve_body(node) else {
                    continue;
                };
                work.push(body);
            }
            let mut sites = Vec::new();
            let mut blocked = HashSet::new();
            let mut budget = MAX_VALUE_REF_NODES;
            while let Some(n) = work.pop() {
                if budget == 0
                    || matches!(n.kind(), "local_function_declaration" | "catch_clause")
                    || n.kind().ends_with("_pattern")
                {
                    sites.clear();
                    break;
                }
                budget -= 1;
                // A lambda owns its own bindings; do not discard adjacent calls.
                if matches!(n.kind(), "function_expression" | "function_expression_body") {
                    continue;
                }
                let binder = match n.kind() {
                    "formal_parameter"
                    | "initialized_variable_definition"
                    | "declared_identifier" => n.child_by_field_name("name"),
                    "initialized_identifier" | "type_parameter" => n.named_child(0),
                    _ => None,
                };
                if let Some(id) = binder {
                    blocked.insert(self.text(id));
                }
                if let Some(site) = self.bg_selection(n) {
                    sites.push(site);
                }
                work.extend(n.named_children(&mut n.walk()));
            }
            let members = self
                .enclosing_type_name(node)
                .and_then(|owner| masks.get(owner));
            for site in sites.into_iter().rev() {
                let class = self.text(site.class);
                if blocked.contains(class) || members.is_some_and(|names| names.contains(class)) {
                    continue;
                }
                let Some(Some(target)) = targets.get(&(class, self.text(site.member))) else {
                    continue;
                };
                if (site.constructor && !target.constructor)
                    || (site.constant && !target.constant)
                    || !self.bg_fits(target.params, site.args)
                {
                    continue;
                }
                let Some(&Some(row)) = self.bg_classes.get(class) else {
                    continue;
                };
                for (target_idx, kind, token) in
                    [(target.row, calls, site.member), (row, refs, site.class)]
                {
                    self.tables.push_edge(&EdgeRow {
                        source_idx: scope.row,
                        target_idx,
                        kind,
                        provenance: 0,
                        line: self.line_of(token),
                        column: self.col_of(token),
                        metadata_json: NONE_STR,
                        source_id_str: NONE_STR,
                        target_id_str: NONE_STR,
                    });
                }
            }
        }
    }
}
