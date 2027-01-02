// Retain the declaration's signature (including defaults) even when the
// upstream walker relocates its symbol to an implementation with no defaults.
struct BgRoutine<'t> {
    row: usize,
    header: Node<'t>,
    required: usize,
    types: Vec<&'t str>,
}

impl<'t> Walker<'t> {
    fn bg_routine(&self, cand: &Candidate<'t>) -> Option<BgRoutine<'t>> {
        if !cand.implemented || cand.body.is_none() {
            return None;
        }
        let shape = self.bg_shape(cand.node, cand.bg_header)?;
        (shape.types.len() == cand.params.len()).then_some(shape)
    }

    fn bg_shape(&self, row: usize, header: Node<'t>) -> Option<BgRoutine<'t>> {
        if header.has_error()
            || !header
                .child_by_field_name("name")
                .is_some_and(|n| n.kind() == "identifier")
            || header.named_children(&mut header.walk()).any(|n| {
                n.kind() == "procAttribute"
                    && !matches!(
                        self.text(n).to_ascii_lowercase().as_str(),
                        "overload" | "inline"
                    )
            })
        {
            return None;
        }
        let mut types = Vec::new();
        let mut required = 0;
        if let Some(args) = header.child_by_field_name("args") {
            for arg in args
                .named_children(&mut args.walk())
                .filter(|n| !n.is_extra())
            {
                if arg.kind() != "declArg" {
                    return None;
                }
                let ty = self.text(arg.child_by_field_name("type")?);
                // The grammar only labels the first name in some groups.
                // Count direct identifiers, not the nested type or default.
                let count = arg
                    .named_children(&mut arg.walk())
                    .filter(|n| n.kind() == "identifier")
                    .count();
                if count == 0 {
                    return None;
                }
                if arg.child_by_field_name("defaultValue").is_none() {
                    if required != types.len() {
                        return None;
                    }
                    required += count;
                }
                types.resize(types.len() + count, ty);
            }
        }
        Some(BgRoutine {
            row,
            header,
            required,
            types,
        })
    }

    // Only literal integers, string literals or directly forwarded scalar
    // parameters establish an overload here. No implicit conversions.
    fn bg_actual(&self, arg: Node<'t>, caller: Option<Node<'t>>) -> Option<&'t str> {
        match arg.kind() {
            "literalNumber" if self.text(arg).parse::<i32>().is_ok() => Some("integer"),
            "literalString" => Some("string"),
            "identifier" => {
                let def = caller?;
                // An unrelated nested routine does not hide an enclosing
                // parameter. Reject other locals and competing declarations.
                if def
                    .children_by_field_name("local", &mut def.walk())
                    .any(|n| {
                        n.kind() != "defProc"
                            || !n
                                .child_by_field_name("header")
                                .and_then(|h| h.child_by_field_name("name"))
                                .is_some_and(|id| {
                                    id.kind() == "identifier"
                                        && !self.text(id).eq_ignore_ascii_case(self.text(arg))
                                })
                    })
                {
                    return None;
                }
                let args = def
                    .child_by_field_name("header")?
                    .child_by_field_name("args")?;
                for formal in args.named_children(&mut args.walk()) {
                    if formal
                        .named_children(&mut formal.walk())
                        .filter(|n| n.kind() == "identifier")
                        .any(|n| self.text(n).eq_ignore_ascii_case(self.text(arg)))
                    {
                        return Some(self.text(formal.child_by_field_name("type")?));
                    }
                }
                None
            }
            _ => None,
        }
    }

    fn bg_explicit_calls(&mut self, root: Node<'t>) {
        if root.has_error() || self.bg_parens.is_empty() {
            return;
        }
        let cutoff = |s: &str| {
            s.lines()
                .position(|line| line.contains("{$") || line.contains("(*$"))
                .unwrap_or(usize::MAX)
        };
        let limit = cutoff(self.src).min(self.written.map_or(usize::MAX, cutoff));
        let mut families = HashMap::<String, Vec<_>>::new();
        let mut bodies = HashMap::new();
        for c in &self.cands {
            let sym = &self.nodes[c.node];
            if sym.kind == "function" && sym.qn == sym.name {
                families
                    .entry(sym.name.to_ascii_lowercase())
                    .or_default()
                    .push(c);
                if let Some(def) = c.body {
                    bodies.insert(c.node, def);
                }
            }
        }
        let mut shapes = HashMap::new();
        for (name, family) in families {
            let Some(entries) = family
                .iter()
                .map(|c| self.bg_routine(c))
                .collect::<Option<Vec<_>>>()
            else {
                continue;
            };
            if entries.iter().any(|e| e.header.end_position().row >= limit) {
                continue;
            }
            let typed = family.iter().all(|c| {
                (family.len() == 1 || c.overloaded)
                    && c.params.iter().all(|param| {
                        matches!(
                            param.as_str(),
                            ":integer" | "kConst:integer" | ":string" | "kConst:string"
                        )
                    })
            });
            shapes.insert(name, (entries, typed));
        }
        // A nested routine belongs to its immediate caller, not to the
        // file-level overload family. A conflicting or unsupported local
        // declaration still masks that family.
        let mut locals = HashMap::new();
        let mut names = HashMap::new();
        for sym in &self.nodes {
            *names.entry(sym.name.to_ascii_lowercase()).or_insert(0usize) += 1;
        }
        for &(parent, row, header) in &self.bg_nested {
            let name = self.nodes[row].name.to_ascii_lowercase();
            let shape = self.bg_shape(row, header).filter(|_| {
                !header.child_by_field_name("args").is_some_and(|args| {
                    args.named_children(&mut args.walk()).any(|arg| {
                        arg.named_children(&mut arg.walk())
                            .any(|n| matches!(n.kind(), "kVar" | "kOut" | "kConstref"))
                    })
                })
            });
            locals
                .entry((parent, name))
                .and_modify(|s| *s = None)
                .or_insert(shape);
        }
        let mut direct = Vec::new();
        for (index, call, masked) in std::mem::take(&mut self.bg_parens) {
            let site = &mut self.refs[index];
            if call.end_position().row >= limit {
                continue;
            }
            let key = (site.from, site.name.to_ascii_lowercase());
            let (family, typed, nested) = match locals.get(&key) {
                Some(Some(dst)) => (std::slice::from_ref(dst), true, true),
                Some(None) => {
                    site.kind = 194;
                    continue;
                }
                None => {
                    let Some((entries, typed)) = shapes.get(&key.1) else {
                        continue;
                    };
                    (entries.as_slice(), *typed, false)
                }
            };
            // Keep the unresolved call in refs without letting the generic
            // name-only join reintroduce a disproved or shadowed target.
            if masked {
                site.kind = 194;
                continue;
            }
            let actual = call
                .child_by_field_name("args")
                .map_or_else(Vec::new, |args| {
                    args.named_children(&mut args.walk())
                        .filter(|n| !n.is_extra())
                        .collect::<Vec<_>>()
                });
            if actual.iter().any(|n| n.kind() == "legacyFormat") {
                continue;
            }
            let mut candidates = family
                .iter()
                .filter(|e| (e.required..=e.types.len()).contains(&actual.len()));
            let Some(dst) = candidates.next() else {
                site.kind = 194;
                continue;
            };
            if family.len() == 1
                && site.name == self.nodes[dst.row].name
                && (!nested || names.get(&key.1) == Some(&1))
            {
                // Preserve the established lexical route for a compatible
                // singleton. This pass never emits the same call twice.
                continue;
            }
            site.kind = 194;
            let source = site.from;
            if !typed || !(nested || source == 0 || bodies.contains_key(&source)) {
                continue;
            }
            let caller = bodies.get(&source).copied();
            let matches = |entry: &&BgRoutine<'t>| {
                actual.iter().zip(&entry.types).all(|(&arg, ty)| {
                    self.bg_actual(arg, caller)
                        .is_some_and(|t| t.eq_ignore_ascii_case(ty))
                })
            };
            let mut selected = std::iter::once(dst).chain(candidates).filter(matches);
            let Some(chosen) = selected.next() else {
                continue;
            };
            if selected.next().is_none() && chosen.header.start_byte() < call.start_byte() {
                direct.push((source, call, chosen.row));
            }
        }
        for (source, call, dst) in direct {
            self.bg_unit_ref(source, call, format!("direct {dst}"));
        }
    }
}
