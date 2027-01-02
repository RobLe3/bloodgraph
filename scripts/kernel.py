"""Materialize only the upstream MIT kernel, never edit the reference checkout."""

from pathlib import Path
import embedded_kernel
import subprocess as sp
import sys
import os
import hashlib
import re
import io
import tarfile
from urllib.request import urlopen


def js_scanners(kernel, manifest):
    # The same package bytes and checksums as the unmodified Cargo.lock.
    # Work in private build copies. Never edit Cargo's registry or upstream.
    cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    header = (kernel / "grammars/cfml/cg_wctype.h").read_bytes()
    for lang, version, checksum, variants in [
        (
            "typescript",
            "0.23.2",
            "6c5f76ed8d947a75cc446d5fccd8b602ebf0cde64ccf2ffa434d873d7a575eff",
            ["typescript", "tsx"],
        ),
        (
            "javascript",
            "0.25.0",
            "68204f2abc0627a90bdf06e605f5c470aa26fdcb2081ea553a04bdad756693f5",
            [""],
        ),
    ]:
        name = "tree-sitter-" + lang
        folder = name + "-" + version
        filename = folder + ".crate"
        cache = kernel.parent / filename
        source = next((cargo / "registry/cache").glob("*/" + filename), cache)
        data = (
            source.read_bytes()
            if source.exists()
            else urlopen(
                f"https://static.crates.io/crates/{name}/{filename}", timeout=60
            ).read()
        )
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError(f"grammar checksum mismatch: {filename}")
        if not source.exists():
            cache.write_bytes(data)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            archive.extractall(kernel, filter="data")
        for variant in variants:
            src = kernel / folder / variant / "src"
            (src / "cg_wctype.h").write_bytes(header)
            scanner = src / "scanner.c"
            scanner.write_bytes(b'#include "cg_wctype.h"\n' + scanner.read_bytes())
        dep = f'{name} = "{version.rsplit(".", 1)[0]}"'
        if manifest.count(dep) != 1:
            raise ValueError(f"unexpected dependency {name}")
        manifest = manifest.replace(dep, f'{name} = {{ path = "{folder}" }}')
    # The upstream tree policy permits non-ASCII error recovery only
    # when scanner character classes match those of the WASM runtime.
    tree = kernel / "src/tree.rs"
    policy = tree.read_text()
    for lang in ("typescript", "tsx", "javascript", "jsx"):
        branch = f'"{lang}" => Policy::Ascii,'
        if policy.count(branch) != 1:
            raise ValueError(f"unexpected tree policy for {lang}")
        policy = policy.replace(branch, f'"{lang}" => Policy::All,')
    tree.write_text(policy)
    return manifest


pin = "84428f9836c126e8fff812c0e4bb592d0bc3f13f"
root = Path(__file__).resolve().parents[1]
out = root / ".build" / "codegraph-kernel"
marker = out / ".bloodgraph-pin"
receivers = root / "native/kernel/receivers.rs"
vb_return = root / "native/kernel/vb_return.rs"
adapter = root / "native/kernel/embedded.rs"
python_imports = root / "native/kernel/python_imports.rs"
stamp = hashlib.sha256(
    Path(__file__).read_bytes()
    + receivers.read_bytes()
    + python_imports.read_bytes()
    + vb_return.read_bytes()
    + (adapter.parent / "dotnet.rs").read_bytes()
    + (adapter.parent / "r_env.rs").read_bytes()
    + (adapter.parent / "solidity.rs").read_bytes()
    + Path(embedded_kernel.__file__).read_bytes()
    + adapter.read_bytes()
    + (adapter.parent / "ruby_append.rs").read_bytes()
    + (adapter.parent / "ruby_scope.rs").read_bytes()
    + (adapter.parent / "ruby_relative.rs").read_bytes()
    + (adapter.parent / "ruby_class.rs").read_bytes()
    + (adapter.parent / "swift_manifest.rs").read_bytes()
    + (adapter.parent / "swift_parameters.rs").read_bytes()
    + (adapter.parent / "swift_owner.rs").read_bytes()
    + (adapter.parent / "dart_library.rs").read_bytes()
    + (adapter.parent / "dart_members.rs").read_bytes()
    + (adapter.parent / "pascal_units.rs").read_bytes()
    + (adapter.parent / "pascal_calls.rs").read_bytes()
    + (adapter.parent / "terraform_scope.rs").read_bytes()
    + (adapter.parent / "terraform_provider.rs").read_bytes()
    + (adapter.parent / "swift_values.rs").read_bytes()
    + (adapter.parent / "swift_stored.rs").read_bytes()
    + (adapter.parent / "c_linkage.rs").read_bytes()
    + (adapter.parent / "cpp_calls.rs").read_bytes()
    + (adapter.parent / "cpp_constructors.rs").read_bytes()
    + (adapter.parent / "cpp_sites.rs").read_bytes()
    + (adapter.parent / "java_records.rs").read_bytes()
    + (adapter.parent / "php_functions.rs").read_bytes()
    + (adapter.parent / "objc_messages.rs").read_bytes()
    + (adapter.parent / "lua_tables.rs").read_bytes()
    + (adapter.parent / "jvm_objects.rs").read_bytes()
    + (adapter.parent / "jvm_bridge.rs").read_bytes()
).hexdigest()
# Inspect the input stamp before any checkout, download or regeneration.
# This is not a binary identity check. Compare actual graphs separately.
if sys.argv[1:] == ["--check"]:
    if not marker.is_file():
        raise SystemExit("missing kernel input stamp; run make worker")
    if marker.read_text() != stamp:
        raise SystemExit(f"stale kernel input stamp: expected {stamp} (run make worker)")
    if not all((out / file).is_file() for file in ("Cargo.toml", "src/lib.rs")):
        raise SystemExit("missing kernel sources; use a clean build directory")
    print(stamp)
    raise SystemExit(0)
if sys.argv[1:]:
    raise SystemExit("usage: python3 scripts/kernel.py [--check]")

src = Path(os.environ.get("CODEGRAPH_SRC", root.parent / "codegraph")).resolve()
if not (src / ".git").exists():
    src = root / ".build/reference"
    if not src.exists():
        sp.run(
            [
                "git",
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                "https://github.com/colbymchenry/codegraph.git",
                src,
            ],
            check=True,
        )
if not marker.exists() or marker.read_text() != stamp:
    marker.unlink(missing_ok=True)
    proc = sp.Popen(
        ["git", "-C", src, "archive", pin, "codegraph-kernel"], stdout=sp.PIPE
    )
    sp.run(["tar", "-xf", "-", "-C", root / ".build"], stdin=proc.stdout, check=True)
    if proc.wait():
        raise SystemExit("missing pinned CodeGraph revision")
    embedded_kernel.apply(out, adapter)
    java = out / "src/java.rs"
    source = java.read_text()
    for before, after in (
        ("        let (mut taken_methods, mut taken_fields) = self.declared_member_names(record_row);",
         "        self.bg_record_accessors(record_node, &mut taken_methods);"),
        ("""            if param.kind() != "formal_parameter" {
                continue;
            }
            let (Some(name_node), Some(type_node)) =
                (param.child_by_field_name("name"), param.child_by_field_name("type"))
            else {
                continue;
            };""",
         "            let Some((name_node, type_node, spread)) = self.bg_component(param) else { continue };"),
        ("            let type_text = util::js_trim(self.text(type_node)).to_string();",
         '            let type_text = if spread { format!("{type_text}[]") } else { type_text };'),
        ("                let return_type = self.normalize_java_type(Some(type_node));",
         "                let return_type = if spread { None } else { return_type };"),
    ):
        if source.count(before) != 1:
            raise SystemExit("unexpected Java record walker: " + before)
        source = source.replace(before, after if before.startswith("            if") else before + "\n" + after)
    create = '        let Some(row) = self.create_node("interface", &name, node, extra) else { return };'
    if source.count(create) != 1:
        raise SystemExit("unexpected Java interface hook")
    source = source.replace(create, create + """
        if node.kind() == "annotation_type_declaration"
            && node.parent().is_some_and(|p| p.kind() == "program" && !p.has_error())
            && node.child_by_field_name("body").is_some_and(|b|
                b.named_children(&mut b.walk()).all(|m| m.is_extra() ||
                    (m.kind() == "annotation_type_element_declaration"
                        && m.child_by_field_name("value").is_some())))
            && node.named_children(&mut node.walk()).all(|c|
                c.kind() != "modifiers" || self.text(c).trim() == "public")
        {
            self.push_ref_at(row, "annotation", 195, node);
        }""")
    java.write_text(source + "\n" + (adapter.parent / "java_records.rs").read_text())
    for lang, visit in (("kotlin", "w.visit_node(root);"), ("scala", "w.visit(tree.root_node());")):
        walker = out / f"src/{lang}.rs"
        source = walker.read_text()
        for before, after in (
            ("pub struct Walker<'t> {", "    bg_jvm: JvmObjects<'t>,"),
            ("    let mut w = Walker {", "        bg_jvm: JvmObjects::default(),"),
            ("    fn extract_call(&mut self, node: Node<'t>) {", "        self.bg_jvm_call(node);"),
        ):
            if source.count(before) != 1:
                raise SystemExit(f"unexpected {lang} walker")
            source = source.replace(before, before + "\n" + after)
        if source.count(visit) != 1:
            raise SystemExit(f"unexpected {lang} entry point")
        source = source.replace(visit, "w.bg_jvm_scan(tree.root_node());\n    " + visit)
        if lang == "kotlin":
            decor = '        self.push_ref_at(decorated_row, &name, edge_kind_index("decorates").unwrap(), n);'
            if source.count(decor) != 1:
                raise SystemExit("unexpected Kotlin annotation hook")
            source = source.replace(decor, decor + """
        if self.bg_bridge_scope() && self.text(n).strip_prefix('@') == Some(name.as_str())
            && bg_jvm_ident(&name)
            && n.parent().and_then(|m| m.parent()).is_some_and(|d| d.kind()=="class_declaration"
                && d.parent().is_some_and(|p| p.kind()=="source_file"
                    && !self.bg_jvm.shadows.contains_key(&(p.id(), name.as_str()))))
        {
            let fact = format!("use {}.{name}", self.bg_jvm.package);
            self.bg_jvm_fact(decorated_row, 195, n, &fact);
        }""")
        walker.write_text(source + "\n" + (adapter.parent / "jvm_objects.rs").read_text()
                          + "\n" + (adapter.parent / "jvm_bridge.rs").read_text())
    lua = out / "src/lua.rs"
    source = lua.read_text()
    visit = "    w.visit(tree.root_node());"
    if source.count(visit) != 1:
        raise SystemExit("unexpected Lua entry point")
    source = source.replace(visit, "    w.bg_tables(tree.root_node());\n" + visit)
    lua.write_text(source + "\n" + (adapter.parent / "lua_tables.rs").read_text())
    objc = out / "src/objc.rs"
    source = objc.read_text()
    for before, after in (
        ("        let caller_row = self.top_row();",
         "        if let Some(key) = self.bg_cpp_ivar(node) { self.push_ref_at(caller_row, &key, 163, node); }"),
        ("pub struct Walker<'t> {", "    bg_objc: ObjcMessages,"),
        ("    let mut w = Walker {", "        bg_objc: ObjcMessages::default(),"),
        # Each parameter contributes one colon even without a label.
        # Preserve its position in both declarations and message sends.
        ("        let mut has_parameters = false;", "        let mut bg_arity = 0;"),
        ("                        has_parameters = true;",
         '                        bg_arity += 1; if ids.len() < bg_arity && !node.has_error() { ids.push(""); }'),
        ("        let mut has_colon = false;", "        let mut bg_arity = 0;"),
        ("                    has_colon = true;",
         '                    bg_arity += 1; if keywords.len() < bg_arity && !node.has_error() { keywords.push(""); }'),
        ('        let Some(row) = self.create_node("method", &name, node, extra) else { return };',
         "        self.bg_objc_method(node, row);"),
        ('                            callee_name = format!("{receiver_name}.{method_name}");',
         "                            if self.bg_objc.sites.contains(&node.id()) { self.push_ref_at(caller_row, &callee_name, 187, node); }"),
    ):
        if source.count(before) != 1:
            raise SystemExit("Objective-C message anchor changed: " + before)
        source = source.replace(before, before + "\n" + after)
    visit = "    w.visit_node(tree.root_node());"
    if source.count(visit) != 1:
        raise SystemExit("Objective-C walk anchor changed")
    source = source.replace(visit, "    w.bg_objc = w.bg_objc_scope(tree.root_node());\n" + visit)
    shared_cpp = (adapter.parent / "cpp_sites.rs").read_text()
    objc.write_text(source + "\n" + shared_cpp + "\n" + (adapter.parent / "objc_messages.rs").read_text())
    php = out / "src/php.rs"
    source = php.read_text()
    for before, after in (
        ("pub struct Walker<'t> {", "    bg_functions: Option<PhpFunctions>,"),
        ("    let mut w = Walker {", "        bg_functions: None,"),
        ('        let Some(row) = self.create_node("function", &name, node, extra) else { return };',
         "        self.bg_declare_function(row, node, &name);"),
        ("        let caller = self.top_row();\n        let mut callee_name = String::new();",
         "        if self.bg_function_call(caller, node) { return; }"),
    ):
        if source.count(before) != 1:
            raise SystemExit("PHP function anchor changed")
        source = source.replace(before, before + "\n" + after)
    visit = "    w.visit_node(root);"
    if source.count(visit) != 1:
        raise SystemExit("PHP walk anchor changed")
    source = source.replace(visit, "    w.bg_functions = w.bg_function_scope(root);\n" + visit)
    php.write_text(source + "\n" + (adapter.parent / "php_functions.rs").read_text())
    ccpp = out / "src/ccpp/mod.rs"
    source = ccpp.read_text()
    for before, after in (
        ("        let caller_row = self.top_row();\n        let func = node\n            .child_by_field_name(\"function\")\n            .or_else(|| node.named_child(0));",
         "        if let Some(key) = self.bg_cpp_call(node) { self.push_ref_at(caller_row, &key, 163, node); }"),
        ('        let Some(row) = self.create_node("method", &name, node, extra) else { return };',
         "        self.bg_cpp_definition(node, row);\n        self.bg_ctor_body(node, row);"),
        ("        let mut skip_children = false;", "        self.bg_cpp_prototype(node);"),
        ("            self.extract_variable(node);", "            self.bg_cpp_variables(node);"),
        ("pub struct Walker<'t> {", "    bg_facts: LinkFacts<'t>,\n    bg_ctors: BgConstructors<'t>,"),
        ("    let mut w = Walker {", "        bg_facts: HashMap::new(),\n        bg_ctors: BgConstructors::default(),"),
        ('        let Some(row) = self.create_node("function", &name, node, extra) else { return };',
         """        self.bg_cpp_definition(node, row);
        if let Some(facts) = self.bg_facts.remove(&node.id()) {
            for (code, key, site) in facts {
                self.push_ref_at(row, &key, code, site);
            }
        }"""),
    ):
        if source.count(before) != 1:
            raise SystemExit("C/C++ linkage anchor changed")
        source = source.replace(before, before + "\n" + after)
    for anchor, extra in (
        ("        let mut skip_children = false;", '        self.bg_ctor_declaration(node);'),
        ("    fn extract_call(&mut self, node: Node<'t>) {", "        if self.bg_ctor_site(node) { return; }"),
        ("            let (instantiates, arities) = self.cpp_stack_constructions(node);", "            self.bg_ctor_site(node);"),
    ):
        if source.count(anchor) != 1:
            raise SystemExit("C++ construction anchor changed")
        source = source.replace(anchor, anchor + "\n" + extra)
    source += "\n" + (adapter.parent / "cpp_constructors.rs").read_text()
    parse = "    let tree = crate::tree::parse(&mut parser, source, language)?;"
    if source.count(parse) != 1:
        raise SystemExit("C++ alias parse anchor changed")
    source = source.replace(parse, parse + """
    let tree = if variant == Variant::Cpp && source.contains("extern")
        && (source.contains("using") || source.contains("typedef"))
    {
        bg_cpp_aliases(&mut parser, &tree, source).unwrap_or(tree)
    } else {
        tree
    };""")
    visit = "    w.visit_node(tree.root_node());"
    if source.count(visit) != 1:
        raise SystemExit("C/C++ walk anchor changed")
    source = source.replace(visit, "    w.bg_facts = w.bg_visible(tree.root_node());\n" + visit)
    source += "\n" + shared_cpp + "\n" + (adapter.parent / "cpp_calls.rs").read_text()
    ccpp.write_text(source + "\n" + (adapter.parent / "c_linkage.rs").read_text())
    manifest = out / "Cargo.toml"
    s = manifest.read_text()
    s = re.sub(r"(?m)^napi[^\n]*\n", "", s).replace(
        'crate-type = ["cdylib"]', 'crate-type = ["rlib"]'
    )
    manifest.write_text(js_scanners(out, s))
    build = out / "build.rs"
    build.write_text(build.read_text().replace("napi_build::setup();", ""))
    # The reference resolver looks back at source to distinguish this.f()
    # from f(). Preserve this fact while the member AST is still available.
    python = out / "src/python.rs"
    source = python.read_text()
    # Share the pinned parse tree and the walker's actual call owner.
    for before, after in (
        ("    value_scopes: Vec<ValueScope<'t>>,",
         "    value_scopes: Vec<ValueScope<'t>>,\n    bg_names: PyNames<'t>,"),
        ("        value_scopes: Vec::new(),",
         "        value_scopes: Vec::new(),\n        bg_names: PyNames::collect(source, tree.root_node()),"),
        ("    w.visit_node(tree.root_node());",
         "    w.emit_python_names(tree.root_node());\n    w.visit_node(tree.root_node());"),
        ("            self.fn_ref_cands.push(Cand {",
         "            self.emit_python_value(from, v, &name);\n            self.fn_ref_cands.push(Cand {"),
        ('self.push_ref_at(from, &callee_name.clone(), edge_kind_index("calls").unwrap(), node);',
         "self.emit_python_call(from, node, func, &callee_name);"),
    ):
        if source.count(before) != 1:
            raise ValueError(f"unexpected Python walker: {before}")
        source = source.replace(before, after)
    python.write_text(source + "\n" + python_imports.read_text())
    walker = out / "src/tsjs/extractors.rs"
    original = walker.read_text()
    branch = "} else if receiver.is_some_and(|r| self.is_unresolved_member_chain(r)) {"
    if original.count(branch) != 1:
        raise ValueError("unexpected TypeScript receiver walker")
    # Keep the lexical caller but mark calls in anonymous function
    # arguments separately (private ref code 201). A nested named function
    # pushes its own scope and should not inherit the callback attribution.
    # Reuse the pinned method visitor. A returned field owns a callable,
    # but does not introduce a lexical binding in the enclosing function.
    method = original.index("    pub(super) fn extract_method(")
    head = "        let name = self.extract_name(node);"
    start = original.index(head, method)
    if start > original.index('self.create_node("method"', method):
        raise ValueError("unexpected method walker")
    original = (
        original[:start]
        + """        let name = self.extract_name(node);
        self.bg_method_body(node, name);
    }

    pub(super) fn bg_method_body(&mut self, node: Node<'t>, name: String) {"""
        + original[start + len(head) :]
    )
    # Keep the declaration identity, but an anonymous value in an object
    # does not supply a lexical name for a bare recursive call.
    fn_marker = 'let Some(row) = self.create_node("function", &name, node, extra) else {\n            return;\n        };'
    if original.count(fn_marker) != 1:
        raise ValueError("unexpected function walker")
    method_marker = fn_marker.replace('"function"', '"method"')
    if original.count(method_marker) != 1:
        raise ValueError("unexpected method result walker")
    original = original.replace(
        method_marker,
        method_marker
        + "\n        self.flag_generic_result(node, row);"
        + "\n        self.flag_getter_result(node, row);",
    )
    original = original.replace(
        fn_marker,
        """// A multiline initializer can begin many lines below its name.
        // Anchor only a direct, matching variable binding. Its byte range
        // ends at the initializer, excluding sibling declarations.
        let anchor = node.parent().filter(|p|
            matches!(node.kind(), "arrow_function" | "function_expression")
            && p.kind() == "variable_declarator"
            && p.start_position().row < node.start_position().row
            && p.child_by_field_name("value").is_some_and(|v| v.id() == node.id())
            && p.child_by_field_name("name").is_some_and(|k|
                k.kind() == "identifier" && self.text(k) == name)
        ).unwrap_or(node);
        """
        + fn_marker.replace("&name, node, extra", "&name, anchor, extra")
        + """
        self.flag_generic_result(node, row);
        self.flag_async_result(node, row);
        if (node.parent().is_some_and(|p| p.kind() == "pair")
            && node.child_by_field_name("name").is_none())
            || (node.kind() == "method_definition" && node.parent().is_some_and(|p| p.kind() == "object")) {
            self.push_ref(row, &name, 205, node);
        }
        // Only arrows carry this through nested function scopes.
        if node.kind() == "arrow_function" && self.stack.iter().any(|s| s.kind == "method") {
            self.push_ref(row, &name, 209, node);
        }""",
    )
    children = """for c in node.named_children(&mut node.walk()) {
            self.visit_for_calls_and_structure(c);
        }"""
    scope = out / "src/tsjs/mod.rs"
    module = scope.read_text()
    for before, after in [
        (
            "let kind = node.kind();\n        self.maybe_capture_fn_refs(node);",
            """let kind = node.kind();
        // Object methods reached during a body walk own their calls. Objects
        // handled by extract_owned_object_members never enter this branch.
        if kind == "method_definition" && node.parent().is_some_and(|p| p.kind() == "object") {
            if let Some(key) = node.child_by_field_name("name")
                .filter(|key| matches!(key.kind(), "property_identifier" | "identifier")) {
                self.bg_method_body(node, self.text(key).to_owned());
                return;
            }
        }
        if matches!(kind, "arrow_function" | "function_expression" | "generator_function")
            && node.child_by_field_name("name").is_none() {
            if let Some(key) = node.parent()
                .filter(|p| p.kind() == "pair" && p.child_by_field_name("value") == Some(node))
                .and_then(|p| p.child_by_field_name("key"))
                .filter(|key| key.kind() == "property_identifier") {
                self.bg_method_body(node, self.text(key).to_owned());
                return;
            }
        }
        self.maybe_capture_fn_refs(node);""",
        ),
        (
            "let mut skip_children = false;",
            """let mut skip_children = false;
        // A TypeScript namespace is a lexical owner. Qualified members
        // are not module exports, even when marked public in the namespace.
        if self.variant.is_ts() && matches!(kind, "internal_module" | "module") {
            if let (Some(key), Some(body)) = (node.child_by_field_name("name")
                .filter(|n| n.kind() == "identifier"), node.child_by_field_name("body")) {
                let name = self.text(key).to_owned();
                let extra = Extra { is_exported: Some(self.is_exported(node)), ..Extra::default() };
                if let Some(row) = self.create_node("namespace", &name, node, extra) {
                    self.stack.push(Scope { row, kind: "namespace", name });
                    self.visit_node(body);
                    self.stack.pop();
                    return;
                }
            }
        }
        // A local export list can publish an imported module namespace.
        // Preserve the local and public names; type-only names never bind.
        if kind == "export_statement" && node.parent().is_some_and(|p| p.kind() == "program")
            && node.child_by_field_name("source").is_none()
            && !node.children(&mut node.walk()).any(|c| c.kind() == "type") {
            // TypeScript export import X = Module.member is both a
            // local binding and a runtime re-export.
            for binding in node.named_children(&mut node.walk()).filter(|n| n.kind() == "import_alias") {
                if let (Some(key),Some(value)) = (binding.named_child(0),binding.named_child(1)) {
                    if key.kind()=="identifier" && value.kind()=="nested_identifier" {
                        let pair = format!("{} {}",self.text(key),self.text(value));
                        self.push_ref(self.top_row(),&pair,207,binding);
                    }
                }
            }
            for clause in node.named_children(&mut node.walk()).filter(|n| n.kind() == "export_clause") {
                for spec in clause.named_children(&mut clause.walk()).filter(|n| n.kind() == "export_specifier") {
                    if spec.children(&mut spec.walk()).any(|c| c.kind() == "type") { continue; }
                    let Some(name) = spec.child_by_field_name("name") else { continue; };
                    let exposed = spec.child_by_field_name("alias").unwrap_or(name);
                    if name.kind() == "identifier" && exposed.kind() == "identifier" {
                        let pair = format!("{} {}", self.text(name), self.text(exposed));
                        self.push_ref(self.top_row(), &pair, 206, spec);
                    }
                }
            }
        }
        // A named default declaration is not a named export. Preserve the
        // declaration's local name for default imports and barrel aliases.
        if kind == "export_statement" && node.parent().is_some_and(|p| p.kind() == "program")
            && node.children(&mut node.walk()).any(|child| child.kind() == "default") {
            if let Some(name) = node.child_by_field_name("declaration")
                .filter(|d| matches!(d.kind(), "class_declaration" | "function_declaration"))
                .and_then(|d| d.child_by_field_name("name")) {
                self.push_ref(self.top_row(), self.text(name), 203, node);
            } else if let Some(value) = node.child_by_field_name("value")
                .filter(|v| v.kind() == "identifier") {
                // A separate default assignment does not remove a named export.
                self.push_ref(self.top_row(), self.text(value), 208, node);
            }
        }""",
        ),
        (
            'if p.kind() == "export_statement" {\n                return true;\n            }',
            """if p.kind() == "export_statement" {
                return true;
            }
            if matches!(p.kind(), "internal_module" | "module") {
                return false;
            }""",
        ),
        (
            children,
            """let saved = self.callback_owner;
        if is_function_type(kind) && node.parent().is_some_and(|p| p.kind() == "arguments") {
            self.callback_owner = Some(self.top_row());
        }
        """
            + children
            + """
        self.callback_owner = saved;""",
        ),
        (
            "stack: Vec<Scope>,",
            "stack: Vec<Scope>, callback_owner: Option<u32>, bg_locals: std::collections::HashMap<usize, extractors::Locals<'t>>, bg_patterns: std::collections::HashMap<usize, Vec<Node<'t>>>, bg_module_lets: Option<std::collections::HashMap<&'t str, Node<'t>>>, bg_namespace_types: std::collections::HashMap<usize, std::collections::HashMap<&'t str, bool>>, bg_type_masks: std::collections::HashMap<usize, std::collections::HashSet<&'t str>>,",
        ),
        (
            "stack: Vec::new(),",
            "stack: Vec::new(), callback_owner: None, bg_locals: Default::default(), bg_patterns: Default::default(), bg_module_lets: None, bg_namespace_types: Default::default(), bg_type_masks: Default::default(),",
        ),
        (
            'self.push_ref(self.top_row(), name, edge_kind_index("calls").unwrap(), node);',
            """let owner = self.top_row();
         let kind = if self.callback_owner == Some(owner) {201} else {edge_kind_index("calls").unwrap()};
         self.push_ref(owner, name, kind, node);""",
        ),
    ]:
        if module.count(before) != 1:
            raise ValueError("unexpected call reference walker")
        module = module.replace(before, after)
    scope.write_text(module)
    # Keep ordinary instantiation references. Only a bare constructor
    # directly initializing a variable or non-static field supplies a
    # receiver type. A nested factory argument is not that evidence.
    instantiate = 'self.push_ref(from, &class_name, edge_kind_index("instantiates").unwrap(), node);'
    if original.count(instantiate) != 1:
        raise ValueError("unexpected instantiation walker")
    original = original.replace(
        instantiate,
        instantiate
        + """
            if ctor.kind() == "identifier" && node.parent().is_some_and(|p|
                matches!(p.kind(), "public_field_definition" | "field_definition" | "variable_declarator")
                && p.child_by_field_name("value").is_some_and(|v| v.id()==node.id())
                && p.child_by_field_name("type").is_none()
                && !self.is_static(p).unwrap_or(false)
            ) {
                self.push_ref(from, &class_name, 202, node);
            }""",
    )
    # Local const receiver evidence uses the same constructor marker as
    # upstream's direct new C().method(), without traversing the AST twice.
    annotation = "self.extract_variable_type_annotation(child, row);"
    if original.count(annotation) != 1:
        raise ValueError("unexpected variable annotation walker")
    original = original.replace(
        annotation,
        annotation
        + """
                if self.variant.is_ts() {
                    if let Some(ty) = child.child_by_field_name("type") {
                        if let Some((name, null)) = self.text(ty).trim_start_matches(':').split_once('|') {
                            if matches!(null.trim(), "undefined" | "null")
                                && !name.trim().is_empty()
                                && name.trim().chars().all(|c| c.is_alphanumeric() || c=='_') {
                                self.push_ref(row, name.trim(), 204, ty);
                            }
                        }
                    }
                }""",
    )
    simple = 'callee_name = format!("{receiver_name}.{method_name}");'
    if original.count(simple) != 1:
        raise ValueError("unexpected simple member walker")
    original = original.replace(
        simple,
        """match self.local_receiver(r) {
                                Some(Some(Init::Scoped(space, ty))) => callee_name = format!("<scoped {space}::{ty}>.{method_name}"),
                                Some(Some(Init::Declared(ty))) => callee_name = format!("<declared {ty}>.{method_name}"),
                                Some(Some(Init::Inline(ty))) => callee_name = format!("<inline {ty}>.{method_name}"),
                                Some(Some(Init::ThisField(key))) => callee_name = format!("<field {key}>.{method_name}"),
                                Some(Some(Init::Coalesce(a,b))) => callee_name = format!("<fallback {a} {b}>.{method_name}"),
                                Some(Some(Init::CapturedFactory(line,name,origin))) => callee_name = format!("<factory {line} capture {} {name}>.{method_name}", self.node_ids[origin as usize]),
                                Some(Some(Init::Guarded(line,name,key))) => callee_name = format!("<factory {line} guarded {key} {name}>.{method_name}"),
                                Some(Some(Init::FactoryField(line,name,key))) => callee_name = format!("<factory {line} pick {key} {name}>.{method_name}"),
                                Some(Some(Init::CapturedField(line,name,key,origin))) => callee_name = format!("<factory {line} capture {} pick {key} {name}>.{method_name}",self.node_ids[origin as usize]),
                                Some(Some(Init::Awaited(line,name))) => callee_name = format!("<factory {line} await {name}>.{method_name}"),
                                Some(Some(Init::Factory(line,name))) => callee_name = format!("<factory {line} {name}>.{method_name}"),
                                Some(Some(Init::FactoryStep(line,name,step))) => callee_name = format!("<factory {line} {name}().{step}>.{method_name}"),
                                Some(Some(Init::CapturedNew(class))) => callee_name = format!("<captured new {class}>.{method_name}"),
                                Some(Some(Init::New(class))) => callee_name = format!("new {class}().{method_name}"),
                                Some(None) => callee_name = format!("<local {receiver_name}>.{method_name}"),
                                None => {"""
        + simple
        + "}}",
    )
    direct = 'format!("new {ctor}().{method_name}")'
    if original.count(direct) != 1:
        raise ValueError("unexpected direct constructor walker")
    original = original.replace(
        direct,
        """if r.child_by_field_name("constructor").is_some_and(|c| self.local_receiver(c).is_some()) {
                                format!("<local {ctor}>.{method_name}")
                            } else {"""
        + direct
        + "}",
    )
    class_marker = 'self.stack.push(Scope { row, kind: "class", name });'
    chain_marker = "callee_name = chain;"
    if original.count(class_marker) != 1 or original.count(chain_marker) != 1:
        raise ValueError("unexpected class or member chain walker")
    original = original.replace(class_marker, "self.flag_instance_fields(node, row);\n        " + class_marker)
    interface_marker = class_marker.replace('"class"', '"interface"')
    if original.count(interface_marker) != 1:
        raise ValueError("unexpected interface walker")
    original = original.replace(interface_marker, "self.flag_instance_fields(node, row);\n        " + interface_marker)
    original = original.replace(
        chain_marker,
        "callee_name = receiver.and_then(|r| self.annotated_chain(r, &method_name)).unwrap_or(chain);",
    )
    bare = "let func = raw.map(|f| self.peel_await_callee(f));"
    if original.count(bare) != 1:
        raise ValueError("unexpected call callee normalization")
    original = original.replace(bare, bare + """
        if let Some((id, (kind, name))) = func.and_then(|id| self.scoped_call(id).map(|call| (id, call))) {
            self.push_ref(self.top_row(), &name, kind, id);
            return;
        }""")
    original += "\n" + receivers.read_text()
    walker.write_text(
        original.replace(
            branch,
            """} else if receiver.is_some_and(|r| r.kind() == "this") {
                        callee_name = format!("this.{method_name}");
                    } else if receiver.is_some_and(|r| r.kind() == "super") {
                        callee_name = format!("super.{method_name}");
                    } else if let Some(ty) = self.asserted_selection(func) {
                        callee_name = format!("<asserted {ty}>.{method_name}");
                    } else if let Some(Init::FactoryField(line, name, key)) =
                        func.child_by_field_name("object").and_then(|r| self.projected_field(r))
                    {
                        callee_name = format!("<factory {line} pick {key} {name}>.{method_name}");
                    } else if let Some(path) = receiver.and_then(|r| self.nested_self_path(r)) {
                        callee_name = format!("{path}.{method_name}");
                    """
            + branch,
        )
    )
    vb = out / "src/vbnet.rs"
    source = vb.read_text()
    scope_start = 'self.stack.push(Scope { row, kind: "method", name });'
    if source.count(scope_start) != 1:
        raise ValueError("unexpected VB method walker")
    vb.write_text(
        source.replace(
            scope_start, scope_start + "\n        self.recover_return(node, row);"
        )
        + "\n"
        + vb_return.read_text()
    )
    for lang in ("csharp", "vbnet"):
        walker = out / f"src/{lang}.rs"
        source = walker.read_text()
        is_vb = "true" if lang == "vbnet" else "false"
        for before, after in (
            ("pub struct Walker<'t> {", "pub struct Walker<'t> {\n    bg_net: bool,"),
            ("    let mut w = Walker {", "    let mut w = Walker {\n        bg_net: false,"),
            ("    w.visit_node(root);", "    w.bg_net = w.bg_net_file(root, file_path);\n    w.visit_node(root);"),
            (scope_start, f"self.bg_net_method(node, row, {is_vb});\n        " + scope_start),
        ):
            if source.count(before) != 1:
                raise SystemExit(f"unexpected {lang} method walker")
            source = source.replace(before, after)
        walker.write_text(source + "\n" + (adapter.parent / "dotnet.rs").read_text())
    def partial_warning(source, language):
        # Keep recovered symbols but do not claim a complete syntax tree.
        warning = "w.arena.put(&crate::tree::no_symbols_warning(file_path))"
        if source.count(warning) != 1:
            raise SystemExit(f"unexpected {language} diagnostic")
        return source.replace(warning, warning + """
    } else if tree.root_node().has_error() {
        w.arena.put(r#"[{"message":"%s syntax tree contains errors; partial results","severity":"warning","code":"parse_error"}]"#)""" % language)

    rlang = out / "src/rlang.rs"
    source = rlang.read_text()
    visit = "    w.visit(tree.root_node());"
    if source.count(visit) != 1:
        raise SystemExit("unexpected R walker")
    source = source.replace(visit, visit + "\n    let _ = w.bg_r_unit(tree.root_node());")
    source = partial_warning(source, "R")
    rlang.write_text(source + "\n" + (adapter.parent / "r_env.rs").read_text())
    sol = out / "src/solidity.rs"
    source = sol.read_text()
    for before, after in (
        ("    fn extract_import(&mut self, node: Node<'t>) {", "        self.bg_sol_import(node);"),
        ('self.stack.push(Scope { row, kind: "method", name });', "        self.bg_sol_method(node, row);"),
    ):
        if source.count(before) != 1:
            raise SystemExit("unexpected Solidity walker")
        source = source.replace(before, before + "\n" + after)
    source = partial_warning(source, "Solidity")
    sol.write_text(source + "\n" + (adapter.parent / "solidity.rs").read_text())
    lib = out / "src/lib.rs"
    s = lib.read_text()

    def section(start, end):
        i = s.index(start)
        return s[i : s.index(end, i)]

    core = (
        section("macro_rules! stack_guard", "use napi::")
        .replace("mod resolve;", "")
        .replace("mod buffers;", "pub mod buffers;")
    )
    lib.write_text(
        "#![allow(dead_code, unused_imports)]\n"
        + core
        + section("pub fn scaled_parse_budget_ms", "/// Test support:")
        + "pub "
        + section("fn extract_as_written(", "\n}\n")
        + "\n}\n"
        + section("fn guarded<T>(", "\n}\n")
        + "\n}\n"
    )
    with lib.open("a") as f:
        f.write("""
pub use langs::grammar_for;
pub fn extract_extra(path:&str, text:&str, language:&str) -> Result<buffers::EmitOut,String> {
    let kind=match language {
        "svelte"|"vue"|"astro"|"liquid"|"razor"=> Some(language),
        "cfml"|"cfscript"=>Some("cfml"),
        "objc" if path.ends_with(".mm")=>Some("objcpp"),
        "pascal" if path.ends_with(".dfm")||path.ends_with(".fmx")=>Some("dfm"),
        _=>None,
    };
    if let Some(kind)=kind {
        return guarded(Some(20000),text.len(),|| doc::extract(path,text,kind,language));
    }
    guarded(Some(20000),text.len(),|| match language {
        "java"=>java::extract(path,text),
        "python"=>python::extract(path,text),
        "go"=>go::extract(path,text),
        "r"=>rlang::extract(path,text),
        "lua"|"luau"=>lua::extract(path,text,language),
        "scala"=>scala::extract(path,text),
        "dart"=>dart::extract(path,text),
        "nix"=>nix::extract(path,text),
        "terraform"=>terraform::extract(path,text),
        "solidity"=>solidity::extract(path,text),
        "erlang"=>erlang::extract(path,text),
        "arkts"=>tsjs::extract(path,text,language),
        _=>Err("unsupported adapter".to_string()),
    })
}
pub fn has_flow_pragma(text: &str) -> bool {
    preparse::typescript::has_flow_pragma(&text.encode_utf16().take(4096).collect::<Vec<_>>())
}
// This is an explicitly marked native approximation, NOT wasm parity.
pub fn retry_unicode<F>(language: &str, parse: F) -> Result<buffers::EmitOut,String>
where F: FnOnce() -> Result<buffers::EmitOut,String> {
    tree::set_policy_override(language,Some(tree::Policy::All));
    let out=parse();
    tree::set_policy_override(language,None);
    out
}
pub fn extract_ruby(path: &str, text: &str) -> Result<buffers::EmitOut,String> {
    guarded(Some(20000),text.len(),|| ruby::extract(path,text))
}
pub fn extract_rust(path: &str, text: &str) -> Result<buffers::EmitOut,String> {
    guarded(Some(20000),text.len(),|| rustlang::extract(path,text))
}
""")

    marker.write_text(stamp)
