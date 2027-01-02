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
                // exprCall always has parentheses. Only nonempty argument
                // lists have an exprArgs child in tree-sitter-pascal.
                "exprCall" => (
                    node.child_by_field_name("entity"),
                    node.child_by_field_name("args").map_or(0, |a| a.named_child_count()),
                    "call",
                ),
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
        if !root.has_error() {
            self.bg_inherited();
        }
        if root.has_error() || self.written.is_some() {
            return;
        }
        // A conditional or include can change which declarations are visible.
        // Accept a single ObjFPC mode selection immediately after the unit
        // header, not a later mode switch, prefix match or extra option.
        if self.src.contains("(*$") {
            return;
        }
        for (at, _) in self.src.match_indices("{$") {
            let tail = &self.src[at + 2..];
            if tail.get(..8).is_some_and(|k| k.eq_ignore_ascii_case("APPTYPE ")) {
                continue;
            }
            if unit.kind() != "unit"
                || self.src.get(module.end_byte()..at).map(str::trim) != Some(";")
            {
                return;
            }
            let Some((directive, _)) = tail.split_once('}') else {
                return;
            };
            let mut words = directive.split_ascii_whitespace();
            if !words.next().is_some_and(|w| w.eq_ignore_ascii_case("mode"))
                || !words.next().is_some_and(|w| w.eq_ignore_ascii_case("objfpc"))
                || words.next().is_some()
            {
                return;
            }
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

// An inherited call bypasses virtual dispatch. Preserve the argument shape
// before the ordinary reference walker drops it. Never infer a method body
// from a declaration alone or treat an arbitrary expression as an Integer.
impl<'t> Walker<'t> {
    fn bg_ancestor_arity(
        &self,
        site: Node<'t>,
        method: &str,
        param: Option<&str>,
        function: bool,
    ) -> Option<u8> {
        let parent = site.parent()?;
        let bare = parent.kind() == "statement" && parent.named_child_count() == 1;
        if site.named_child_count() == 1 {
            // inherited; forwards the current arguments.
            return bare.then_some(u8::from(param.is_some()));
        }
        let name = site.named_child(1)?;
        if site.named_child_count() != 2
            || name.kind() != "identifier"
            || !self.text(name).eq_ignore_ascii_case(method)
        {
            return None;
        }
        if bare
            || (function
                && parent.kind() == "assignment"
                && parent.child_by_field_name("rhs") == Some(site))
        {
            return Some(0);
        }
        if parent.kind() != "exprCall" || parent.child_by_field_name("entity") != Some(site) {
            return None;
        }
        let Some(args) = parent.child_by_field_name("args") else {
            return Some(0);
        };
        match args.named_child_count() {
            0 => Some(0),
            1 => {
                let arg = args.named_child(0)?;
                let text = self.text(arg);
                match arg.kind() {
                    "identifier" if param.is_some_and(|p| p.eq_ignore_ascii_case(text)) => Some(1),
                    "literalNumber" if text.parse::<i32>().is_ok() => Some(1),
                    _ => None,
                }
            }
            _ => None,
        }
    }

    fn bg_inherited(&mut self) {
        let mut sites = Vec::new();
        let mut methods = Vec::new();
        // Preprocessor state before a declaration can alter either overload
        // set. A directive after both bodies does not change those calls.
        let cutoff = |s: &str| {
            ["{$", "(*$"]
                .iter()
                .filter_map(|p| s.find(p))
                .min()
                .unwrap_or(s.len())
        };
        let limit = cutoff(self.src).min(self.written.map_or(usize::MAX, cutoff));
        for cand in &self.cands {
            let from = cand.node;
            let sym = &self.nodes[from];
            if sym.kind != "method" || !sym.name.is_ascii() {
                continue;
            }
            let Some(def) = cand.body else { continue };
            let (Some(h), Some(body)) = (
                def.child_by_field_name("header"),
                def.child_by_field_name("body"),
            ) else {
                continue;
            };
            if def.has_error()
                || def.end_byte() > limit
                || self.line_of(h) != sym.start_line
                || self.col_of(h) != sym.start_col
            {
                continue;
            }
            let Some(id) = h.child_by_field_name("name") else {
                continue;
            };
            if id.kind() != "genericDot"
                || !self
                    .text(id)
                    .replace('.', "::")
                    .eq_ignore_ascii_case(&sym.qn)
            {
                continue;
            }
            let param = match cand.signature.as_str() {
                "" if h.child_by_field_name("args").is_none() => None,
                ":integer" => {
                    let Some(arg) = h.child_by_field_name("args").and_then(|a| a.named_child(0))
                    else {
                        continue;
                    };
                    let Some(name) = arg.child_by_field_name("name") else {
                        continue;
                    };
                    if !arg
                        .child_by_field_name("type")
                        .is_some_and(|t| self.text(t).eq_ignore_ascii_case("integer"))
                    {
                        continue;
                    }
                    Some(self.text(name))
                }
                _ => continue,
            };
            let result = cand.result.as_str();
            let function = !result.is_empty();
            if result.len() > 64
                || !result
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b == b'_')
                || !h
                    .named_child(0)
                    .is_some_and(|k| k.kind() == if function { "kFunction" } else { "kProcedure" })
                || !h
                    .child_by_field_name("type")
                    .map_or("", |t| self.text(t))
                    .eq_ignore_ascii_case(result)
            {
                continue;
            }
            methods.push((from, h, param.is_some(), result.to_owned()));
            if def.child_by_field_name("local").is_some() {
                continue;
            }
            let mut todo = vec![body];
            while let Some(node) = todo.pop() {
                if matches!(
                    node.kind(),
                    "with" | "defProc" | "declProc" | "lambda" | "asm"
                ) {
                    continue;
                }
                todo.extend(node.named_children(&mut node.walk()));
                if node.kind() == "inherited" {
                    if let Some(arity) = self.bg_ancestor_arity(node, &sym.name, param, function) {
                        sites.push((from, node, format!("ancestor {arity}:{result}")));
                    }
                }
            }
        }
        if sites.is_empty() {
            return;
        }
        for (row, node, one, result) in methods {
            self.bg_unit_ref(row, node, format!("method {}:{result}", u8::from(one)));
        }
        for (row, node, shape) in sites {
            self.bg_unit_ref(row, node, shape);
        }
    }
}

impl<'t> Walker<'t> {
    // A Pascal statement may be a call without an argument list. Match
    // both the syntax and the scope-aware reference; neither an expression
    // read nor a matching method name in another class is sufficient.
    fn bg_implicit_statements(&mut self, root: Node<'t>) {
        if root.has_error() {
            return;
        }
        let mut sites = HashMap::new();
        let mut handled = HashSet::new();
        for r in &self.refs {
            let at = (r.from, r.line, r.col);
            if r.kind == 253 && r.name.starts_with("bare ") {
                // The ordinary unit pass owns this site, including imports.
                handled.insert(at);
            } else if r.kind == edge_kind_index("references").unwrap()
                && (r.name.starts_with("{call@") || r.name.starts_with("{call}."))
            {
                sites.insert(at, r.name.as_str());
            }
        }
        if sites.is_empty() {
            return;
        }

        // Conditional sections may change ownership or the overload set.
        // Preparse can change byte offsets; compare source rows instead.
        let cutoff = |s: &str| {
            s.lines()
                .position(|line| line.contains("{$") || line.contains("(*$"))
                .unwrap_or(usize::MAX)
        };
        let limit = cutoff(self.src).min(self.written.map_or(usize::MAX, cutoff));
        let mut unique = HashMap::new();
        for (row, sym) in self.nodes.iter().enumerate() {
            unique
                .entry(sym.qn.to_ascii_lowercase())
                .and_modify(|v| *v = None)
                .or_insert(Some(row));
        }
        let mut targets = HashSet::new();
        let mut callers = Vec::new();
        for cand in &self.cands {
            let row = cand.node;
            let sym = &self.nodes[row];
            let Some(def) = cand.body else { continue };
            let (Some(h), Some(body)) = (
                def.child_by_field_name("header"),
                def.child_by_field_name("body"),
            ) else {
                continue;
            };
            if def.end_position().row >= limit
                || self.line_of(h) != sym.start_line
                || self.col_of(h) != sym.start_col
                || !sym.qn.is_ascii()
                || !matches!(sym.kind, "function" | "method")
                || !h
                    .named_child(0)
                    .is_some_and(|k| matches!(k.kind(), "kFunction" | "kProcedure"))
            {
                continue;
            }
            let Some(name) = h.child_by_field_name("name") else {
                continue;
            };
            if !self
                .text(name)
                .replace('.', "::")
                .eq_ignore_ascii_case(&sym.qn)
            {
                continue;
            }
            if cand.params.is_empty() && h.child_by_field_name("args").is_none() {
                targets.insert(row);
            }
            callers.push((row, def, body));
        }
        let mut direct = Vec::new();
        for (row, def, body) in callers {
            let caller = &self.nodes[row];
            let prefix = match caller.qn.rsplit_once("::") {
                Some((owner, _)) if caller.kind == "method" => Some(owner),
                None if caller.kind == "function" => None,
                _ => continue,
            };
            // The upstream walker indexes nested routines as defProc
            // symbols, outside its list of ordinary routine candidates.
            let mut local_bodies = HashSet::new();
            for child in def.named_children(&mut def.walk()) {
                if child.kind() == "defProc"
                    && child.child_by_field_name("body").is_some()
                    && child.child_by_field_name("header").is_some_and(|h| {
                        h.child_by_field_name("args").is_none()
                            && h.child_by_field_name("name")
                                .is_some_and(|n| n.kind() == "identifier")
                    })
                {
                    local_bodies.insert((self.line_of(child), self.col_of(child)));
                }
            }
            let mut todo = vec![body];
            while let Some(node) = todo.pop() {
                if matches!(
                    node.kind(),
                    "with" | "defProc" | "declProc" | "lambda" | "asm"
                ) {
                    continue;
                }
                todo.extend(node.named_children(&mut node.walk()));
                if node.kind() != "statement" || node.named_child_count() != 1 {
                    continue;
                }
                let Some(id) = node.named_child(0).filter(|n| n.kind() == "identifier") else {
                    continue;
                };
                let at = (row, self.line_of(id), self.col_of(id));
                let Some(marker) = sites.get(&at) else {
                    continue;
                };
                if handled.contains(&at) {
                    continue;
                }
                let name = self.text(id);
                let (proof, key) = match prefix {
                    Some(owner) => (
                        format!("{{call@{owner}}}.{name}"),
                        format!("{owner}::{name}"),
                    ),
                    None => (format!("{{call}}.{name}"), name.to_string()),
                };
                if !marker.eq_ignore_ascii_case(&proof) {
                    continue;
                }
                // A local routine masks the member even when it takes
                // arguments or has no usable implementation. Never fall
                // back to a different owner after finding a local name.
                let local = format!("{}::{name}", caller.qn).to_ascii_lowercase();
                if let Some(binding) = unique.get(&local) {
                    if let Some(&dst) = binding.as_ref() {
                        let target = &self.nodes[dst];
                        if target.kind == "function"
                            && local_bodies.contains(&(target.start_line, target.start_col))
                            && (target.start_line, target.start_col) < (at.1, at.2)
                        {
                            direct.push((row, id, dst));
                        }
                    }
                    continue;
                }
                let Some(&Some(dst)) = unique.get(&key.to_ascii_lowercase()) else {
                    continue;
                };
                let target = &self.nodes[dst];
                if targets.contains(&dst)
                    && caller.kind == target.kind
                    && (prefix.is_some() || (target.start_line, target.start_col) <= (at.1, at.2))
                {
                    direct.push((row, id, dst));
                }
            }
        }
        for (row, id, dst) in direct {
            self.bg_unit_ref(row, id, format!("direct {dst}"));
        }
    }
}
