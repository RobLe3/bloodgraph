// Extension of the pinned R walker. Prove a closed set of top-level
// definitions and explicit loads; never evaluate user input.
impl<'t> Walker<'t> {
    fn bg_r_fact(&mut self, kind: u8, name: &str, at: Node<'t>) {
        self.tables.push_ref(&RefRow {
            from_idx: 0,
            kind,
            line: self.line_of(at),
            column: self.col_of(at),
            reference_name: self.arena.put(name),
            candidates: NONE_STR,
            from_id_str: NONE_STR,
        });
    }

    fn bg_r_name(&self, n: Node<'t>) -> Option<&'t str> {
        (n.kind() == "identifier" && !self.text(n).starts_with('`')).then(|| self.text(n))
    }

    fn bg_r_literal(&self, n: Node<'t>) -> Option<&'t str> {
        let s = self.text(n);
        if n.kind() != "string" || !s.starts_with(['"', '\'']) || s.contains(['\\', '\n', '\r']) {
            return None;
        }
        s.get(1..s.len().checked_sub(1)?).filter(|v| !v.is_empty())
    }

    fn bg_r_args(&self, n: Node<'t>) -> Option<Vec<(&'t str, Node<'t>)>> {
        let args = n.child_by_field_name("arguments")?;
        let mut result = Vec::new();
        for arg in args.named_children(&mut args.walk()) {
            match arg.kind() {
                "comment" | "comma" => continue,
                "argument" => {
                    let key = arg.child_by_field_name("name").map_or("", |k| self.text(k));
                    result.push((key, arg.child_by_field_name("value")?));
                }
                _ => return None,
            }
        }
        Some(result)
    }

    fn bg_r_source(&self, call: Node<'t>) -> Option<(&'t str, &'t str)> {
        let head = self.text(call.child_by_field_name("function")?);
        if !matches!(head, "sys.source" | "base::sys.source") {
            return None;
        }
        let args = self.bg_r_args(call)?;
        let (file, env) = match args.as_slice() {
            [("" | "file", file), ("" | "envir", env)] | [("envir", env), ("" | "file", file)] => {
                (*file, *env)
            }
            _ => return None,
        };
        let path = self.bg_r_literal(file)?;
        // Assume the indexed workspace is the initial working directory.
        let path = path.strip_prefix("./").unwrap_or(path);
        if path.contains(':') || path.split('/').any(|p| matches!(p, "" | "." | "..")) {
            return None;
        }
        Some((self.bg_r_name(env)?, path))
    }

    fn bg_r_unit(&mut self, root: Node<'t>) -> Option<()> {
        if root.has_error() {
            return None;
        }
        let mut names = std::collections::HashSet::new();
        let mut envs = std::collections::HashMap::<&str, Option<&str>>::new();
        let mut functions = Vec::new();
        for stmt in root.named_children(&mut root.walk()) {
            match stmt.kind() {
                "comment" => continue,
                "call" => {
                    let (name, path) = self.bg_r_source(stmt)?;
                    if names.contains("sys.source") {
                        return None;
                    }
                    if envs.get_mut(name)?.replace(path).is_some() {
                        return None;
                    }
                }
                "binary_operator"
                    if matches!(self.text(stmt.child_by_field_name("operator")?), "<-" | "=") =>
                {
                    let name = self.bg_r_name(stmt.child_by_field_name("lhs")?)?;
                    if !names.insert(name) || name == "new.env" {
                        return None;
                    }
                    let rhs = stmt.child_by_field_name("rhs")?;
                    match rhs.kind() {
                        "function_definition" => functions.push((name, rhs)),
                        "call"
                            if matches!(
                                self.text(rhs.child_by_field_name("function")?),
                                "new.env" | "base::new.env"
                            ) && self.bg_r_args(rhs)?.is_empty() =>
                        {
                            envs.insert(name, None::<&str>);
                        }
                        _ => return None,
                    }
                }
                _ => return None,
            }
        }
        if envs.is_empty() {
            if !functions.is_empty() {
                self.bg_r_fact(168, "functions", root);
            }
            return Some(());
        }
        for (name, fun) in functions {
            let _ = self.bg_r_body(name, fun, &envs);
        }
        Some(())
    }

    fn bg_r_body(
        &mut self,
        owner: &str,
        fun: Node<'t>,
        envs: &std::collections::HashMap<&str, Option<&str>>,
    ) -> Option<()> {
        let params = fun.child_by_field_name("parameters")?;
        for param in params
            .named_children(&mut params.walk())
            .filter(|p| p.kind() == "parameter")
        {
            if param.child_by_field_name("default").is_some()
                || envs.contains_key(self.bg_r_name(param.child_by_field_name("name")?)?)
            {
                return None;
            }
        }
        // Only descend into evaluated expression forms. Do not count
        // quoted code, callback values, lazy arguments or rebinding bodies.
        let mut sites = Vec::new();
        let body = fun.child_by_field_name("body")?;
        let mut aliases = std::collections::HashMap::new();
        let mut todo = vec![body];
        while let Some(node) = todo.pop() {
            match node.kind() {
                "braced_expression" | "parenthesized_expression" => {}
                // Evaluate straight-line local aliases in source order only.
                "binary_operator"
                    if node.parent() == Some(body)
                        && body.kind() == "braced_expression"
                        && matches!(
                            self.text(node.child_by_field_name("operator")?),
                            "<-" | "="
                        ) =>
                {
                    let local = self.bg_r_name(node.child_by_field_name("lhs")?)?;
                    let target = self.bg_r_name(node.child_by_field_name("rhs")?)?;
                    let path = aliases
                        .get(target)
                        .copied()
                        .or_else(|| envs.get(target).copied().flatten())?;
                    aliases.insert(local, path);
                    continue;
                }
                "binary_operator"
                    if matches!(
                        self.text(node.child_by_field_name("operator")?),
                        "+" | "-" | "*" | "/"
                    ) => {}
                "identifier" | "comment" | "float" | "integer" => continue,
                "call" => {
                    let f = node.child_by_field_name("function")?;
                    let (receiver, member) = match f.kind() {
                        "extract_operator"
                            if self.text(f.child_by_field_name("operator")?) == "$" =>
                        {
                            (
                                self.bg_r_name(f.child_by_field_name("lhs")?)?,
                                self.bg_r_name(f.child_by_field_name("rhs")?)?,
                            )
                        }
                        "subset2" => {
                            let args = self.bg_r_args(f)?;
                            let [("", key)] = args.as_slice() else {
                                return None;
                            };
                            (
                                self.bg_r_name(f.child_by_field_name("function")?)?,
                                self.bg_r_literal(*key)?,
                            )
                        }
                        _ => return None,
                    };
                    let path = aliases
                        .get(receiver)
                        .copied()
                        .or_else(|| envs.get(receiver).copied().flatten())?;
                    if member.contains(' ')
                        || self.bg_r_args(node)?.iter().any(|(_, v)| {
                            !matches!(
                                v.kind(),
                                "identifier"
                                    | "float"
                                    | "integer"
                                    | "string"
                                    | "true"
                                    | "false"
                                    | "null"
                            )
                        })
                    {
                        return None;
                    }
                    sites.push((node, format!("{owner} {member} {path}")));
                    continue;
                }
                _ => return None,
            }
            let start = todo.len();
            todo.extend(node.named_children(&mut node.walk()));
            todo[start..].reverse();
        }
        for (node, fact) in sites {
            self.bg_r_fact(169, &fact, node);
        }
        Some(())
    }
}
