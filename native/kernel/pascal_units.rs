// Retain the interface / implementation boundary before the ordinary Pascal
// extractor collapses the two headers into one declaration.
impl<'t> Walker<'t> {
    fn bg_unit_ref(&mut self, from: usize, node: Node<'t>, name: String) {
        self.charge_names(name.len());
        if self.name_bytes <= self.name_budget {
            self.refs.push(RefRec {
                from,
                kind: 253,
                name,
                line: self.line_of(node),
                col: self.col_of(node),
            });
        }
    }

    fn bg_header(&self, header: Node<'t>) -> Option<(String, usize)> {
        let name = header.child_by_field_name("name")?;
        if name.kind() != "identifier" || header.child_by_field_name("attribute").is_some() {
            return None;
        }
        let mut count = 0;
        if let Some(args) = header.child_by_field_name("args") {
            for arg in args.named_children(&mut args.walk()) {
                if arg.kind() != "declArg" || arg.child_by_field_name("defaultValue").is_some() {
                    return None;
                }
                let n = arg.children_by_field_name("name", &mut arg.walk()).count();
                if n == 0 {
                    return None;
                }
                count += n;
            }
        }
        Some((self.text(name).to_ascii_lowercase(), count))
    }

    fn bg_unit_sites(&mut self, from: usize, body: Node<'t>, blocked: &HashSet<String>) {
        let mut todo = vec![body];
        while let Some(node) = todo.pop() {
            if matches!(
                node.kind(),
                "with" | "defProc" | "declProc" | "lambda" | "asm"
            ) {
                continue;
            }
            todo.extend(node.named_children(&mut node.walk()));
            let (expr, arity, kind) = match node.kind() {
                "statement" if node.named_child_count() == 1 => (node.named_child(0), 0, "bare"),
                "exprCall" => {
                    let Some(args) = node.child_by_field_name("args") else {
                        continue;
                    };
                    (
                        node.child_by_field_name("entity"),
                        args.named_child_count(),
                        "call",
                    )
                }
                _ => continue,
            };
            let Some(expr) = expr else { continue };
            let name = match expr.kind() {
                "identifier" => self.text(expr).to_ascii_lowercase(),
                "exprDot" => {
                    let (Some(lhs), Some(rhs)) = (
                        expr.child_by_field_name("lhs"),
                        expr.child_by_field_name("rhs"),
                    ) else {
                        continue;
                    };
                    if lhs.kind() != "identifier" || rhs.kind() != "identifier" {
                        continue;
                    }
                    format!("{}.{}", self.text(lhs), self.text(rhs)).to_ascii_lowercase()
                }
                _ => continue,
            };
            if name.is_ascii() && !blocked.contains(name.split('.').next().unwrap()) {
                self.bg_unit_ref(from, expr, format!("{kind} {name} {arity}"));
            }
        }
    }

    fn bg_units(&mut self, root: Node<'t>) {
        let Some(unit) = root
            .named_children(&mut root.walk())
            .find(|n| matches!(n.kind(), "unit" | "program"))
        else {
            return;
        };
        if root.has_error() {
            self.bg_unit_ref(0, unit, "partial tree".into());
        }
        let Some(module) = self.first_named(unit, "moduleName") else {
            return;
        };
        // An intact leading unit header still establishes file identity
        // when an unrelated body is malformed. It never grants visibility.
        if unit.kind() == "unit"
            && !module.has_error()
            && self.src[..module.start_byte()]
                .trim()
                .eq_ignore_ascii_case("unit")
            && self.src[module.end_byte()..].trim_start().starts_with(';')
        {
            self.bg_unit_ref(
                0,
                module,
                format!("header {}", self.text(module).to_ascii_lowercase()),
            );
        }
        if root.has_error() || self.written.is_some() {
            return;
        }
        // A conditional or included declaration could override an import.
        if self.src.contains("(*$")
            || self.src.split("{$").skip(1).any(|s| {
                !s.get(..8)
                    .is_some_and(|k| k.eq_ignore_ascii_case("APPTYPE "))
            })
        {
            return;
        }
        let mut headers = std::collections::BTreeMap::new();
        let mut definitions = Vec::new();
        let mut todo = vec![unit];
        while let Some(section) = todo.pop() {
            for child in section.named_children(&mut section.walk()) {
                match child.kind() {
                    "interface" | "implementation" => todo.push(child),
                    "declProc" if section.kind() == "interface" => {
                        let Some(id) = child.child_by_field_name("name") else {
                            return;
                        };
                        let name = self.text(id).to_ascii_lowercase();
                        let sig = self.bg_header(child).map(|_| self.text(child));
                        headers.entry(name).and_modify(|v| *v = None).or_insert(sig);
                    }
                    "defProc" => definitions.push(child),
                    "block" | "initialization" | "finalization" => {
                        self.bg_unit_sites(0, child, &HashSet::new());
                    }
                    _ => {}
                }
            }
        }
        self.bg_unit_ref(
            0,
            module,
            format!("{} {}", unit.kind(), self.text(module).to_ascii_lowercase()),
        );
        for name in headers.keys() {
            self.bg_unit_ref(0, module, format!("public {name}"));
        }
        let indices: HashMap<_, _> = self
            .nodes
            .iter()
            .enumerate()
            .filter(|(_, s)| s.kind == "function" && s.qn == s.name)
            .map(|(i, s)| ((s.start_line, s.start_col), i))
            .collect();
        for def in definitions {
            let (Some(h), Some(body)) = (
                def.child_by_field_name("header"),
                def.child_by_field_name("body"),
            ) else {
                continue;
            };
            let Some((name, arity)) = self.bg_header(h) else {
                continue;
            };
            let Some(&row) = indices.get(&(self.line_of(h), self.col_of(h))) else {
                continue;
            };
            if self.nodes[row].name.to_ascii_lowercase() != name {
                continue;
            }
            let public = headers.get(&name).copied().flatten().is_some_and(|decl| {
                decl.split_ascii_whitespace()
                    .map(str::to_ascii_lowercase)
                    .eq(self
                        .text(h)
                        .split_ascii_whitespace()
                        .map(str::to_ascii_lowercase))
            });
            let kind = if public { "export" } else { "local" };
            self.bg_unit_ref(row, h, format!("{kind} {name} {arity}"));
            // Do not mistake a local routine, variable or parameter for a unit.
            if def.child_by_field_name("local").is_some() {
                continue;
            }
            let mut blocked = HashSet::new();
            if let Some(args) = h.child_by_field_name("args") {
                for arg in args.named_children(&mut args.walk()) {
                    for id in arg.children_by_field_name("name", &mut arg.walk()) {
                        blocked.insert(self.text(id).to_ascii_lowercase());
                    }
                }
            }
            self.bg_unit_sites(row, body, &blocked);
        }
    }
}

impl<'t> Walker<'t> {
    fn bg_type(&mut self, row: usize, decl: Node<'t>, body: Node<'t>) {
        let Some(section) = self.anc.last().copied() else {
            return;
        };
        if section.kind() != "declTypes"
            || self.nodes[row].qn != self.nodes[row].name
            || decl.has_error()
        {
            return;
        }
        let Some(first) = body.named_child(0) else {
            return;
        };
        let role = match (body.kind(), first.kind()) {
            ("declClass", "kClass") if body.named_child_count() == 1 => "forward",
            ("declClass", "kClass") => "class",
            ("declClass", "kRecord") => "record",
            ("declHelper", "kClass") => "class_helper",
            ("declHelper", "kRecord") => "record_helper",
            _ => return,
        };
        if role != "forward"
            && !body
                .named_children(&mut body.walk())
                .any(|n| n.kind() == "kEnd")
        {
            return;
        }
        let name = format!("{role} {}", section.start_byte());
        self.charge_names(name.len());
        self.refs.push(RefRec {
            from: row,
            kind: 254,
            name,
            line: self.line_of(decl),
            col: self.col_of(decl),
        });
    }
}
