"""Install host-coordinate adapters into the build copy, never into CodeGraph."""

from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen


# Keep each correction separate from the benchmark pins.
CFML_PIN = "14b05d6f5d09f4bf5ae718335f927f74d1509258"
CFML_FILES = {
    "cfscript.rs": "dcecf06e20e658bc5cc2f87f9eab7c135016e06c18402a19c2f503f0ef3099ec",
    "doc/cfml.rs": "06036c6cf394938388415e83e241b710be22ccf061909317c67b0f1a53b1c68d",
}


RUBY_PIN = "f2f9e787f8ab52fef8add2e6c87a0fde3c121fed"
RUBY_FILES = {
    "ruby.rs": "f4495f70ec048c00ca271b568adf8c399b894c2d0e1b18e981f554b1b22ff7d6",
    "parse_budget.rs": "58e422b5c46de61207c10b9a6da5341478dc4e9d7cfaee8cdd7745fd2c8d1acd",
}


def readers(kernel: Path, label, pin, files):
    cache = kernel.parent / f"{label}-{pin}"
    for name, digest in files.items():
        cached = cache / name
        if cached.exists():
            data = cached.read_bytes()
        else:
            url = f"https://raw.githubusercontent.com/colbymchenry/codegraph/{pin}/codegraph-kernel/src/{name}"
            with urlopen(url, timeout=60) as response:
                data = response.read()
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"{label} reader checksum mismatch: {name}")
        if not cached.exists():
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
        (kernel / "src" / name).write_bytes(data)


def apply(kernel: Path, adapter: Path):
    def edit(file, *pairs):
        target = kernel / "src" / file
        text = target.read_text()
        for before, after in pairs:
            if text.count(before) != 1:
                raise ValueError(f"unexpected document walker: {file}: {before}")
            text = text.replace(before, after)
        target.write_text(text)

    readers(kernel, "cfml", CFML_PIN, CFML_FILES)
    # The pinned CFScript lexer also treats U+200B and U+2060 as
    # separators. Retain the qualifier across exactly this whitespace.
    # Inspect the original UTF-8 bytes at char boundaries; never trim or
    # rewrite the source, which would move subsequent reference columns.
    edit(
        "cfscript.rs",
        (
            "let mut after_dot = false;",
            r"""let mut after_dot = false;
    let bg_cf_space = |c: char| is_js_space(c) || matches!(c, '\u{200b}' | '\u{2060}');""",
        ),
        (
            """if source.is_char_boundary(at) && !source[at..].chars().next().is_some_and(is_js_space) {
                after_dot = ch == T::from(b'.');
            }""",
            """if source.is_char_boundary(at) && !source[at..].chars().next().is_some_and(bg_cf_space) {
                after_dot = ch == T::from(b'.')
                    || (ch == T::from(b':') && source[..at].ends_with(':'));
            }""",
        ),
        (
            """let prev = at.checked_sub(1).map(|i| source.as_bytes()[i]);
            if !prev.is_some_and(|c| !c.is_ascii() || c.is_ascii_alphanumeric() || matches!(c, b'_' | b'.' | b'$')) {""",
            r"""let prefix = source[..at].chars().next_back();
            let identifier = prefix.is_some_and(|c| {
                !bg_cf_space(c) && (c >= '\u{7f}' || c.is_ascii_alphanumeric() || matches!(c, '_' | '.' | '$'))
            });
            if !identifier {""",
        ),
    )
    readers(kernel, "ruby", RUBY_PIN, RUBY_FILES)
    edit(
        "terraform.rs",
        (
            'let tree = crate::tree::parse(&mut parser, source, "terraform")?;',
            'let mut tree = crate::tree::parse(&mut parser, source, "terraform")?;\n'
            '    let mut recovered = false;\n'
            '    if tree.root_node().has_error() && file_path.ends_with(".tf") {\n'
            '        if let Some(clean) = bg_recover_attribute(&mut parser, source) {\n'
            '            tree = clean; recovered = true;\n'
            '        }\n'
            '    }',
        ),
        (
            'let errors = if w.error_tree && w.tables.node_count <= 1 {',
            'let errors = if recovered { w.arena.put(r#"[{"code":"tf_trailing_bracket","severity":"warning","message":"Recovered after stray closing bracket; partial results"}]"#) }\n'
            '    else if w.error_tree && w.tables.node_count > 1 { w.arena.put(r#"[{"code":"tf_partial_tree","severity":"warning","message":"Terraform syntax tree contains errors; partial results"}]"#) }\n'
            '    else if w.error_tree && w.tables.node_count <= 1 {',
        ),
        (
            "if let Some(body) = body {\n            self.stack.push(row);",
            "self.bg_provider(node, row, block_type, &labels, body);\n"
            "        if let Some(body) = body {\n            self.stack.push(row);",
        ),
        ("    error_tree: bool,", "    error_tree: bool,\n    bg_bound: std::collections::HashSet<usize>,"),
        ("error_tree: tree.root_node().has_error(),", "error_tree: tree.root_node().has_error(),\n        bg_bound: Default::default(),"),
        ('w.visit(&mut cursor, "", "");', 'w.bg_scopes(tree.root_node());\n    w.visit(&mut cursor, "", "");'),
        ("if is_builtin_head(head) {", "if is_builtin_head(head) || self.bg_bound.contains(&var_expr.start_byte()) {"),
    )
    with (kernel / "src/terraform.rs").open("a") as out:
        out.write("\n" + (adapter.parent / "terraform_scope.rs").read_text())
        out.write("\n" + (adapter.parent / "terraform_provider.rs").read_text())

    edit(
        "pascal.rs",
        ("w.visit_node(root, None);", "w.visit_node(root, None);\n    w.bg_units(root);\n    w.bg_implicit_statements(root);\n    w.bg_explicit_calls(root);"),
        ("struct Candidate<'t> {", "struct Candidate<'t> {\n    bg_header: Node<'t>,"),
        ("let cand = Candidate {", "let cand = Candidate {\n            bg_header: header,"),
        (
            "    cands: Vec<Candidate<'t>>,",
            "    cands: Vec<Candidate<'t>>,\n"
            "    bg_parens: Vec<(usize, Node<'t>, bool)>,\n"
            "    bg_nested: Vec<(usize, usize, Node<'t>)>,",
        ),
        (
            "        cands: Vec::new(),",
            "        cands: Vec::new(),\n        bg_parens: Vec::new(),\n        bg_nested: Vec::new(),",
        ),
        (
            "self.walk_routine(node, row, class_qn, name.to_lowercase(), qn);",
            "self.bg_nested.push((self.top(), row, decl_proc));\n"
            "        self.walk_routine(node, row, class_qn, name.to_lowercase(), qn);",
        ),
        (
            'if !callee.is_empty() && !vague_link && !with_member {',
            """if !callee.is_empty() && !vague_link && !with_member {
            if first.kind() == "identifier" {
                let masked = self.with_depth > 0
                    || self.local_type(&callee.to_ascii_lowercase(), None).is_some();
                self.bg_parens.push((self.refs.len(), node, masked));
            }""",
        ),
        (
            "if let Some(c) = decl_class {\n                    self.extract_inheritance(c, row);",
            "self.bg_type(row, node, body);\n                if let Some(c) = decl_class {\n                    self.extract_inheritance(c, row);",
        ),
    )
    with (kernel / "src/pascal.rs").open("a") as out:
        out.write("\n" + (adapter.parent / "pascal_units.rs").read_text())
        out.write("\n" + (adapter.parent / "pascal_calls.rs").read_text())

    edit(
        "dart.rs",
        (
            "let ref_name = self.text(n);",
            """// A qualified selector isn't a bare constant. bg_members
                    // already handled the class and its lexical masks.
                    if n.parent().is_some_and(|p| p.kind() == "unconditional_assignable_selector") {
                        continue;
                    }
                    let ref_name = self.text(n);""",
        ),
        ("    value_scopes: Vec<ValueScope<'t>>,", "    value_scopes: Vec<ValueScope<'t>>,\n    bg_classes: HashMap<String, Option<u32>>,"),
        ("        value_scopes: Vec::new(),", "        value_scopes: Vec::new(),\n        bg_classes: HashMap::new(),"),
        (
            "self.node_ids.push(id.clone());",
            """self.node_ids.push(id.clone());
        if kind == "class" && node.kind() == "class_definition" {
            self.bg_classes.entry(name.to_owned()).and_modify(|r| *r = None).or_insert(Some(row));
        }""",
        ),
        ("w.flush_fn_ref_candidates();", "w.bg_library(tree.root_node());\n    w.flush_fn_ref_candidates();"),
        (
            "fn extract_name(&self, node: Node<'t>) -> String {",
            """fn extract_name(&self, node: Node<'t>) -> String {
        // The ON type is a receiver constraint, not a local declaration.
        if node.kind() == "extension_declaration" && node.child_by_field_name("name").is_none() {
            return format!("<extension@{}:{}>", self.line_of(node), self.col_of(node));
        }""",
        ),
    )
    with (kernel / "src/dart.rs").open("a") as out:
        out.write("\n" + (adapter.parent / "dart_library.rs").read_text())
        out.write("\n" + (adapter.parent / "dart_members.rs").read_text())

    edit(
        "swift.rs",
        (
            "let func = peel_call_wrappers(func, self.src);",
            """let func = peel_call_wrappers(func, self.src);
        if let Some(slot) = bg_tuple_slot(func) {
            self.push_ref_at(caller, self.text(slot), 165, node);
            return;
        }""",
        ),
        ("self.node_ids.push(id);", "self.node_ids.push(id);\n        self.bg_target_function(row, kind, node);"),
        ("    tree_has_error: bool,", "    bg_owner_syntax: bool,\n    tree_has_error: bool,"),
        (
            "tree_has_error: tree.root_node().has_error(),",
            "bg_owner_syntax: bg_owner_syntax(tree.root_node(), source),\n        tree_has_error: tree.root_node().has_error(),",
        ),
        (
            "w.visit_node(tree.root_node());",
            'if w.tree_has_error && w.bg_owner_syntax { w.push_ref_at(0, "composition", 248, tree.root_node()); }\n    w.visit_node(tree.root_node());',
        ),
        (
            "w.flush_fn_ref_candidates();",
            "w.bg_manifest(tree.root_node());\n    w.bg_values(tree.root_node());\n    w.flush_fn_ref_candidates();",
        ),
        (
            'self.push_ref_at(from_row, &type_name, edge_kind_index("references").unwrap(), node);',
            'self.bg_field_alias(from_row, node);\n                self.push_ref_at(from_row, &type_name, edge_kind_index("references").unwrap(), node);',
        ),
        (
            'self.push_ref_at(caller, &callee_name.clone(), edge_kind_index("calls").unwrap(), node);',
            'if let Some(q) = self.bg_stored(node, func) { self.push_ref_at(caller, &q, 249, node); }\n            '
            'let kind = if self.bg_struct_init(node, func) { 247 } else { self.bg_instance(node, func).unwrap_or_else(|| edge_kind_index("calls").unwrap()) };'
            '\n            self.push_ref_at(caller, &callee_name, kind, node);',
        ),
    )
    with (kernel / "src/swift.rs").open("a") as out:
        out.write("\n" + (adapter.parent / "swift_manifest.rs").read_text())
        out.write("\n" + (adapter.parent / "swift_parameters.rs").read_text())
        out.write("\n" + (adapter.parent / "swift_owner.rs").read_text())
        out.write("\n" + (adapter.parent / "swift_values.rs").read_text())
        out.write("\n" + (adapter.parent / "swift_stored.rs").read_text())

    edit(
        "ruby.rs",
        (
            'let Some(row) = self.create_node("class", &name, node, extra) else { return };',
            'let Some(row) = self.create_node("class", &name, node, extra) else { return };'
            '\n        if self.bg_direct_class(node) { self.push_ref_at(row, &name, 236, node); }',
        ),
        (
            'let Some(row) = self.create_node("method", &name, node, extra) else { return };',
            'let Some(row) = self.create_node("method", &name, node, extra) else { return };'
            '\n        self.bg_class_method(row, node);',
        ),
        (
            "if !skip && is_constant_path(receiver) {",
            "if !skip && is_constant_path(receiver) {\n            self.bg_class_call(caller, node, receiver, method_name);",
        ),
        (
            "    w.visit_node(tree.root_node());",
            "    w.visit_node(tree.root_node());\n    w.bg_relative(tree.root_node());\n    w.bg_class_barriers(tree.root_node());",
        ),
        (
            "    fs_values: HashMap<String, u32>,",
            "    bg_locals: HashMap<&'t str, usize>,\n    fs_values: HashMap<String, u32>,",
        ),
        (
            "        fs_values: HashMap::new(),",
            "        bg_locals: HashMap::new(),\n        fs_values: HashMap::new(),",
        ),
        (
            "    fn visit_for_calls_and_structure(&mut self, node: Node<'t>) {",
            "    fn bg_visit_body(&mut self, node: Node<'t>) {",
        ),
        (
            "        is_bare_call(name, node.parent()?.kind()).then_some(name)",
            "        (is_bare_call(name, node.parent()?.kind()) && !self.bg_locals.contains_key(name)).then_some(name)",
        ),
        (
            '    let mut tree = crate::tree::parse(&mut parser, source, "ruby")?;\n    if may_have_quoted_append(source, &tree) {',
            '''    let original = crate::tree::parse(&mut parser, source, "ruby");
    let retry = match &original {
        Ok(t) => t.root_node().is_error(),
        Err(e) => e.starts_with("defer: parse tree contains errors") && !source.is_ascii(),
    };
    let repaired = if retry { bg_recover_appends(&mut parser, source)? } else { None };
    let recovered = repaired.is_some();
    let mut tree = match repaired { Some(t) => t, None => original? };
    if !recovered && may_have_quoted_append(source, &tree) {''',
        ),
    )
    with (kernel / "src/ruby.rs").open("a") as out:
        for source in ("ruby_append.rs", "ruby_scope.rs", "ruby_relative.rs", "ruby_class.rs"):
            out.write("\n" + (adapter.parent / source).read_text())
    (kernel / "src/doc/embedded.rs").write_bytes(adapter.read_bytes())
    edit("doc/mod.rs", ("pub mod astro;", "mod embedded;\npub mod astro;"))
    edit(
        "jstext.rs",
        (
            "impl Text {",
            """impl Text {
    pub fn host_column(&self, offset: usize) -> u32 {
        let n=self.newlines_before(offset);
        let start=if n==0 {0} else {self.newlines[n-1] as usize+1};
        (offset-start) as u32
    }
""",
        ),
    )
    for host in ("svelte", "vue"):
        before = (
            "let fold = Fold { file_path, component_row, line_offset: block.start_line"
        )
        pairs = [
            (
                before,
                "super::embedded::project(&mut part.result, 1, text.host_column(block.content.0));\n        "
                + before,
            )
        ]
        if host == "svelte":
            pairs.append(
                (
                    "let part = read_part(file_path,",
                    "let mut part = read_part(file_path,",
                )
            )
        edit(f"doc/{host}.rs", *pairs)
    edit(
        "doc/astro.rs",
        ("parts: Vec<(String, usize)>", "parts: Vec<(String, usize, u32)>"),
        ("parts.push((content, open + 1));", "parts.push((content, open + 1, 0));"),
        (
            "text.newlines_before(content.0)));",
            "text.newlines_before(content.0), text.host_column(content.0)));",
        ),
        (
            """for (content, start_line) in &parts {
        let part = read_part(file_path, content, "typescript")?;""",
            """for (content, start_line, column) in &parts {
        let mut part = read_part(file_path, content, "typescript")?;
        super::embedded::project(&mut part.result, 1, *column);""",
        ),
    )
    read = 'let part = read_part(self.file_path, &inner, "cfscript")?.result;'
    edit(
        "doc/cfml.rs",
        (
            read,
            read.replace("let part", "let mut part")
            + "\n        super::embedded::project(&mut part, 1, self.text.host_column(a));",
        ),
    )
    edit(
        "doc/razor.rs",
        (
            "    pub content: (usize, usize),",
            "    pub content: (usize, usize),\n    pub member: bool,",
        ),
        (
            "CodeBlock { content: (open + 1, close),",
            "CodeBlock { member:open!=at+1, content: (open + 1, close),",
        ),
        (
            "for block in code_blocks(&text, &mut scan)? {",
            """let cleaned=blank_razor_comments(u).map(Text::from_units);
    for block in code_blocks(cleaned.as_ref().unwrap_or(&text), &mut scan)? {""",
        ),
        (
            """let part = read_part_with(file_path, &wrapped, "csharp", PartErrors::Drop)?;
        for r in part.result.refs {
            out.refs.push(VRef {
                from: component(),""",
            """let mut part = read_part_with(file_path, &wrapped, "csharp", PartErrors::Drop)?;
        if block.member {
            super::embedded::members(&mut part.result, &mut out, component_name,
                block.content.0,block.line_offset as u32,text.host_column(block.content.0));
        }
        for r in part.result.refs {
            out.refs.push(VRef {
                from: if block.member { r.from } else { component() },""",
        ),
    )
