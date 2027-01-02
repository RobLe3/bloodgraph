// Local construction evidence. Keys include the syntax scope, not just
// the class spelling. A method row is a destination only if it owns a body.
#[derive(Default)]
struct BgConstructors<'t> {
    macros: std::collections::HashSet<&'t str>,
    hidden: std::collections::HashSet<(usize, &'t str)>,
    classes: HashMap<(usize, &'t str), Option<BgClass<'t>>>,
}

struct BgClass<'t> {
    param: Option<&'t str>,
    bodies: HashMap<Vec<&'t str>, Option<u32>>,
}

impl<'t> Walker<'t> {
    // A non-type name can hide a class even in well-formed C++. Keep
    // macros blocked after #undef too: we do not expand preprocessing.
    fn bg_ctor_declaration(&mut self, node: Node<'t>) -> Option<()> {
        if self.variant != Variant::Cpp || self.file_path.ends_with(".mm") {
            return None;
        }
        match node.kind() {
            "class_specifier" | "struct_specifier" => return self.bg_ctor_type(node),
            "preproc_def" | "preproc_function_def" => {
                let name = self.text(node.child_by_field_name("name")?);
                self.bg_ctors.macros.insert(name);
            }
            "declaration" | "function_definition" | "using_declaration" => {
                let mut scope = node.parent()?;
                if scope.kind() == "template_declaration" {
                    scope = scope.parent()?;
                }
                if !matches!(scope.kind(), "translation_unit" | "declaration_list") {
                    return None;
                }
                if node.kind() == "using_declaration" {
                    let name = self.text(node.named_child(0)?).rsplit("::").next()?;
                    self.bg_ctors.hidden.insert((scope.id(), name));
                }
                for mut d in node.children_by_field_name("declarator", &mut node.walk()) {
                    while let Some(inner) = d.child_by_field_name("declarator") {
                        d = inner;
                    }
                    if d.kind() == "identifier" {
                        self.bg_ctors.hidden.insert((scope.id(), self.text(d)));
                    }
                }
            }
            _ => (),
        }
        Some(())
    }

    fn bg_ctor_params(&self, node: Node<'t>, param: Option<&str>) -> Option<Vec<&'t str>> {
        let decl = node.child_by_field_name("declarator")?;
        let params = decl.child_by_field_name("parameters")?;
        let mut signature = Vec::new();
        for arg in params
            .children(&mut params.walk())
            .filter(|n| !n.is_extra())
        {
            match arg.kind() {
                "(" | ")" | "," => continue,
                "parameter_declaration" => (),
                _ => return None,
            }
            let ty = arg.child_by_field_name("type")?;
            if arg
                .named_children(&mut arg.walk())
                .any(|n| !n.is_extra() && n != ty && n.kind() != "identifier")
            {
                return None;
            }
            let name = self.text(ty);
            if !matches!(name, "int" | "double") && Some(name) != param {
                return None;
            }
            signature.push(name);
        }
        Some(signature)
    }

    fn bg_ctor_class(&self, node: Node<'t>, name: &str) -> Option<BgClass<'t>> {
        let parent = node.parent()?;
        let param = if parent.kind() == "template_declaration" {
            let ps = parent.child_by_field_name("parameters")?;
            let p = ps.named_child(0)?;
            if ps.named_child_count() != 1
                || p.kind() != "type_parameter_declaration"
                || p.named_child_count() != 1
            {
                return None;
            }
            Some(self.text(p.named_child(0)?))
        } else {
            None
        };
        let body = node.child_by_field_name("body")?;
        let mut public = node.kind() == "struct_specifier";
        let mut bodies = HashMap::new();
        for member in body
            .named_children(&mut body.walk())
            .filter(|n| !n.is_extra())
        {
            match member.kind() {
                "access_specifier" => public = self.text(member).trim_end_matches(':') == "public",
                "field_declaration" => (),
                "function_definition" | "declaration" => {
                    let decl = member.child_by_field_name("declarator")?;
                    let Some(id) = decl.child_by_field_name("declarator") else {
                        continue;
                    };
                    if self.text(id) != name {
                        continue;
                    }
                    // Unsupported overloads can affect even an exact match
                    // (default parameters, initializer_list, deleted bodies).
                    if !public
                        || decl.kind() != "function_declarator"
                        || (member.kind() == "function_definition"
                            && member.child_by_field_name("body").is_none())
                        || decl
                            .named_children(&mut decl.walk())
                            .any(|n| !n.is_extra() && n != id && n.kind() != "parameter_list")
                    {
                        return None;
                    }
                    if bodies
                        .insert(self.bg_ctor_params(member, param)?, None)
                        .is_some()
                    {
                        return None;
                    }
                }
                _ => return None,
            }
        }
        (!bodies.is_empty()).then_some(BgClass { param, bodies })
    }

    fn bg_ctor_type(&mut self, node: Node<'t>) -> Option<()> {
        if self.variant != Variant::Cpp || self.file_path.ends_with(".mm") || node.has_error() {
            return None;
        }
        let id = node.child_by_field_name("name")?;
        if id.kind() != "type_identifier" {
            return None;
        }
        let name = self.text(id);
        let mut scope = node.parent()?;
        if scope.kind() == "template_declaration" {
            scope = scope.parent()?;
        }
        if !matches!(scope.kind(), "translation_unit" | "declaration_list") || scope.has_error() {
            return None;
        }
        let class = self.bg_ctor_class(node, name);

        self.bg_ctors
            .classes
            .entry((scope.id(), name))
            .and_modify(|v| *v = None)
            .or_insert(class);
        Some(())
    }

    fn bg_ctor_body(&mut self, node: Node<'t>, row: u32) -> Option<()> {
        if self.bg_ctors.classes.is_empty()
            || node.child_by_field_name("type").is_some()
            || node.child_by_field_name("body")?.kind() != "compound_statement"
        {
            return None;
        }
        let id = node
            .child_by_field_name("declarator")?
            .child_by_field_name("declarator")?;
        let mut scope = node.parent()?;
        let name = if scope.kind() == "field_declaration_list" {
            let owner = scope.parent()?;
            if self.text(owner.child_by_field_name("name")?) != self.text(id) {
                return None;
            }
            scope = owner.parent()?;
            if scope.kind() == "template_declaration" {
                scope = scope.parent()?;
            }
            self.text(id)
        } else {
            let (class, method) = self.text(id).split_once("::")?;
            if class != method {
                return None;
            }
            class
        };
        let key = (scope.id(), name);
        let param = self.bg_ctors.classes.get(&key)?.as_ref()?.param;
        let sig = self.bg_ctor_params(node, param)?;
        let class = self.bg_ctors.classes.get_mut(&key)?.as_mut()?;
        let slot = class.bodies.get_mut(&sig)?;
        if slot.replace(row).is_some() {
            class.bodies.clear();
        }
        Some(())
    }

    fn bg_ctor_target(&self, node: Node<'t>, ty: Node<'t>, args: Option<Node<'t>>) -> Option<u32> {
        let mut stmt = node;
        if stmt.kind() == "call_expression" {
            stmt = stmt.parent()?;
            if stmt.kind() != "expression_statement" {
                return None;
            }
        }
        let block = stmt.parent()?;
        let caller = block.parent()?;
        let scope = caller.parent()?;
        if block.kind() != "compound_statement"
            || caller.kind() != "function_definition"
            || caller.child_by_field_name("body")? != block
            || caller.has_error()
        {
            return None;
        }
        let decl = caller.child_by_field_name("declarator")?;
        if decl.child_by_field_name("declarator")?.kind() != "identifier" {
            return None;
        }
        let mut name = self.text(ty);
        if let Some((ns, local)) = name.split_once("::") {
            if self.text(scope.parent()?.child_by_field_name("name")?) != ns {
                return None;
            }
            name = local;
        }
        let (name, special) = match name.split_once('<') {
            Some((base, arg)) => (base, Some(arg.strip_suffix('>')?.trim())),
            None => (name, None),
        };
        let key = (scope.id(), name);
        let class = self.bg_ctors.classes.get(&key)?.as_ref()?;
        if self.bg_ctors.hidden.contains(&key) || self.bg_ctors.macros.contains(name) {
            return None;
        }
        if let Some(ns) = self.text(ty).split_once("::").map(|x| x.0) {
            if self.bg_ctors.macros.contains(ns) {
                return None;
            }
        }
        if class.param.is_some() != special.is_some()
            || !matches!(special, None | Some("int" | "double"))
        {
            return None;
        }
        // No guessed receiver through a parameter, local shadow or macro.
        let mentions = |n| {
            self.text(n)
                .split(|c: char| !c.is_alphanumeric() && c != '_')
                .any(|word| word == name)
        };
        if mentions(decl) {
            return None;
        }
        for prev in block
            .named_children(&mut block.walk())
            .take_while(|n| n.start_byte() < stmt.start_byte())
        {
            match prev.kind() {
                "declaration" => {
                    if prev
                        .children_by_field_name("declarator", &mut prev.walk())
                        .any(|d| mentions(d))
                    {
                        return None;
                    }
                }
                "type_definition" | "alias_declaration" | "using_declaration"
                | "struct_specifier" | "class_specifier"
                    if mentions(prev) =>
                {
                    return None
                }
                _ => (),
            }
        }
        let mut types = Vec::new();
        if let Some(list) = args {
            if !matches!(list.kind(), "argument_list" | "initializer_list") {
                return None;
            }
            for a in list
                .named_children(&mut list.walk())
                .filter(|n| !n.is_extra())
            {
                let word = self.text(a);
                if a.kind() != "number_literal" {
                    return None;
                }
                if word.bytes().all(|c| c.is_ascii_digit()) && word.parse::<i32>().is_ok() {
                    types.push("int");
                } else if word.contains('.')
                    && word.bytes().all(|c| c == b'.' || c.is_ascii_digit())
                    && word.parse::<f64>().ok()?.is_finite()
                {
                    types.push("double");
                } else {
                    return None;
                }
            }
        }
        let mut matches = class.bodies.iter().filter(|(sig, _)| {
            sig.iter()
                .map(|t| {
                    if Some(*t) == class.param {
                        special.unwrap_or("")
                    } else {
                        *t
                    }
                })
                .eq(types.iter().copied())
        });
        let target = *matches.next()?.1;
        if matches.next().is_some() {
            return None;
        }
        target
    }

    fn bg_ctor_edge(&mut self, target_idx: u32, site: Node<'t>) {
        self.tables.push_edge(&EdgeRow {
            source_idx: self.top_row(),
            target_idx,
            kind: edge_kind_index("calls").unwrap(),
            provenance: 0,
            line: self.line_of(site),
            column: self.col_of(site),
            metadata_json: NONE_STR,
            source_id_str: NONE_STR,
            target_id_str: NONE_STR,
        });
    }

    fn bg_ctor_site(&mut self, node: Node<'t>) -> bool {
        if self.bg_ctors.classes.is_empty() || self.stack.is_empty() || node.has_error() {
            return false;
        }
        if node.kind() == "call_expression" {
            if let (Some(ty), Some(args)) = (
                node.child_by_field_name("function"),
                node.child_by_field_name("arguments"),
            ) {
                if let Some(row) = self.bg_ctor_target(node, ty, Some(args)) {
                    self.bg_ctor_edge(row, node);
                    self.push_ref_at(
                        self.top_row(),
                        self.text(ty),
                        edge_kind_index("instantiates").unwrap(),
                        node,
                    );
                    return true;
                }
            }
        } else if let Some(ty) = node.child_by_field_name("type") {
            if node
                .named_children(&mut node.walk())
                .any(|n| n.kind() == "storage_class_specifier" && self.text(n) == "extern")
            {
                return false;
            }
            for d in node.children_by_field_name("declarator", &mut node.walk()) {
                let args = match d.kind() {
                    "identifier" => None,
                    "init_declarator"
                        if d.child_by_field_name("declarator")
                            .is_some_and(|id| id.kind() == "identifier") =>
                    {
                        let Some(value) = d.child_by_field_name("value") else {
                            continue;
                        };
                        Some(value)
                    }
                    _ => continue,
                };
                if let Some(row) = self.bg_ctor_target(node, ty, args) {
                    self.bg_ctor_edge(row, d);
                }
            }
        }
        false
    }
}
