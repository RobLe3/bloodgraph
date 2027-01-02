//! Package-private is not exported. Record file-local syntax proofs, then
//! join within a language, directory and declared package on every relink.
mod imports;
mod locals;
use super::{java_args, params, Connection, HashMap, Node, Res};
use imports::{Import, Imports};
use std::collections::HashSet;
use std::path::Path;

fn anchor(db: &Connection, path: &str, q: &str, kind: &str, item: Node) -> Res<Option<String>> {
    Ok(db
        .prepare_cached(
            "SELECT CASE WHEN count(*)=1 THEN min(id) END FROM symbols
         WHERE path=? AND q=? AND kind=? AND start=?",
        )?
        .query_row(params![path, q, kind, item.start_position().row + 1], |r| {
            r.get(0)
        })?)
}

// Two overloads may share a line. Java's syntax nodes use UTF-8 bytes;
// the emitted symbols use UTF-16 columns. Do not select by line alone.
fn java_method(db: &Connection, path: &str, src: &str, q: &str, item: Node) -> Res<Option<String>> {
    let point = item.start_position();
    let prefix = &src[item.start_byte() - point.column..item.start_byte()];
    let col = prefix.encode_utf16().count();
    Ok(db
        .prepare_cached(
            "SELECT CASE WHEN count(*)=1 THEN min(id) END FROM symbols
         WHERE path=? AND q=? AND kind='method' AND start=? AND col=?",
        )?
        .query_row(params![path, q, point.row + 1, col], |r| r.get(0))?)
}

fn record(db: &Connection, path: &str, id: &str, key: &str, kind: &str, n: Node) -> Res<()> {
    db.prepare_cached("INSERT INTO refs VALUES(?,?,?,?,?)")?
        .execute(params![path, id, key, kind, n.start_position().row + 1])?;
    Ok(())
}

// No build context: omit test, platform, cgo and constraint-specific files.
// GOOS/GOARCH suffixes follow Go's internal/syslist (including past targets).
fn ordinary_go(path: &str, src: &str) -> bool {
    let file = path.rsplit('/').next().unwrap_or(path);
    let stem = file.split('.').next().unwrap_or("");
    let targets = "aix android darwin dragonfly freebsd hurd illumos ios js linux nacl netbsd openbsd plan9 solaris wasip1 windows zos 386 amd64 amd64p32 arm armbe arm64 arm64be loong64 mips mipsle mips64 mips64le mips64p32 mips64p32le ppc ppc64 ppc64le riscv riscv64 s390 s390x sparc sparc64 wasm";
    !file.starts_with(['.', '_'])
        && !file.ends_with("_test.go")
        && !stem
            .rsplit_once('_')
            .is_some_and(|(_, s)| targets.split_whitespace().any(|t| t == s))
        && !src.contains("//go:build")
        && !src.contains("+build")
}

fn go_arity(list: Node) -> Option<usize> {
    let mut arity = 0;
    for p in list
        .named_children(&mut list.walk())
        .filter(|n| !n.is_extra())
    {
        if p.kind() != "parameter_declaration" {
            return None;
        }
        arity += p
            .children_by_field_name("name", &mut p.walk())
            .count()
            .max(1);
    }
    Some(arity)
}

fn receiver_type<'a>(param: Node, src: &'a str, go: bool) -> Option<&'a str> {
    let mut ty = param.child_by_field_name("type")?;
    if go && ty.kind() == "pointer_type" {
        ty = ty.named_child(0)?;
    }
    (ty.kind() == "type_identifier" && param.child_by_field_name("dimensions").is_none())
        .then(|| &src[ty.byte_range()])
}

// Only strip arguments from a single nominal type. In particular,
// Outer<X>.Inner<Y> and T[] cannot be treated as package peers.
fn parameterized<'a>(param: Node, src: &'a str) -> Option<(&'a str, usize)> {
    let ty = param.child_by_field_name("type")?;
    if ty.kind() != "generic_type"
        || ty.has_error()
        || param.child_by_field_name("dimensions").is_some()
    {
        return None;
    }
    let mut cursor = ty.walk();
    let mut children = ty.named_children(&mut cursor).filter(|n| !n.is_extra());
    let name = children.next()?;
    let args = children.next()?;
    if name.kind() != "type_identifier"
        || args.kind() != "type_arguments"
        || children.next().is_some()
    {
        return None;
    }
    let count = args
        .named_children(&mut args.walk())
        .filter(|n| !n.is_extra())
        .count();
    (count > 0).then(|| (&src[name.byte_range()], count))
}

// Java package keys cannot begin with a digit. Strip the arity before
// checking uniqueness: Pair<T> and Pair<T,U> still conflict by name.
fn java_key(key: &str) -> (&str, usize) {
    if key.as_bytes().first().is_some_and(u8::is_ascii_digit) {
        if let Some((count, key)) = key.split_once('/') {
            if let Ok(n) = count.parse() {
                return (key, n);
            }
        }
    }
    (key, 0)
}

// A Go receiver declaration and its struct may occupy different files.
// Record both independently: removing either one must retract callers.
fn go_declaration(db: &Connection, path: &str, src: &str, package: &str, item: Node) -> Res<()> {
    let text = |n: Node| &src[n.byte_range()];
    if item.kind() == "type_declaration" {
        for spec in item.named_children(&mut item.walk()) {
            if spec.kind() != "type_spec"
                || spec.child_by_field_name("type_parameters").is_some()
                || !spec
                    .child_by_field_name("type")
                    .is_some_and(|n| n.kind() == "struct_type")
            {
                continue;
            }
            if let Some(name) = spec.child_by_field_name("name").map(text) {
                if let Some(id) = anchor(db, path, name, "struct", spec)? {
                    record(
                        db,
                        path,
                        &id,
                        &format!("{package} {name}"),
                        "pkg_class",
                        spec,
                    )?;
                }
            }
        }
        return Ok(());
    }
    let (Some(receiver), Some(name), Some(arity), Some(_)) = (
        item.child_by_field_name("receiver"),
        item.child_by_field_name("name").map(text),
        item.child_by_field_name("parameters").and_then(go_arity),
        item.child_by_field_name("body"),
    ) else {
        return Ok(());
    };
    if receiver.named_child_count() != 1 || name == "_" {
        return Ok(());
    }
    if let Some(ty) = receiver
        .named_child(0)
        .and_then(|p| receiver_type(p, src, true))
    {
        if let Some(id) = anchor(db, path, &format!("{ty}::{name}"), "method", item)? {
            record(
                db,
                path,
                &id,
                &format!("{package} {ty}.#{name}/{arity}"),
                "pkg_member",
                item,
            )?;
        }
    }
    Ok(())
}

// Only imports with a known local binding can be subtracted from the
// candidate set. In particular a Go package name need not match its path.
fn import_names<'a>(n: Node, src: &'a str, go: bool, names: &mut Imports<'a>) -> bool {
    if n.has_error() {
        return false;
    }
    if !go {
        let children = n
            .named_children(&mut n.walk())
            .filter(|c| !c.is_extra())
            .collect::<Vec<_>>();
        let [item] = children.as_slice() else {
            return false;
        };
        if item.kind() != "scoped_identifier" {
            return false;
        }
        let Some(name) = item.child_by_field_name("name") else {
            return false;
        };
        // Single static imports can also introduce a nested type or field.
        let qualified = &src[item.byte_range()];
        let is_static = n.children(&mut n.walk()).any(|x| x.kind() == "static");
        let value = qualified
            .split('.')
            .all(crate::resolve::identifier)
            .then_some(if is_static {
                Import::Static(qualified)
            } else {
                Import::JavaType(qualified)
            });
        names.insert(&src[name.byte_range()], value);
        return true;
    }
    let mut todo = vec![n];
    while let Some(node) = todo.pop() {
        match node.kind() {
            "import_spec_list" | "import_declaration" => {
                todo.extend(
                    node.named_children(&mut node.walk())
                        .filter(|x| !x.is_extra()),
                );
            }
            "import_spec" => {
                let Some(alias) = node.child_by_field_name("name") else {
                    return false;
                };
                match alias.kind() {
                    "blank_identifier" => (),
                    "package_identifier" => {
                        let target = node.child_by_field_name("path").and_then(|p| {
                            let s = &src[p.byte_range()];
                            let path = s.strip_prefix('"')?.strip_suffix('"')?;
                            path.bytes()
                                .all(|c| c.is_ascii_alphanumeric() || b"-_./".contains(&c))
                                .then_some(Import::Go(path))
                        });
                        names.insert(&src[alias.byte_range()], target);
                    }
                    _ => return false,
                }
            }
            _ => return false,
        }
    }
    true
}

pub(super) fn capture(db: &Connection, path: &str, lang: &str, src: &str, root: Node) -> Res<()> {
    let text = |n: Node| &src[n.byte_range()];
    let go = lang == "go";
    if go && !ordinary_go(path, src) {
        return Ok(());
    }
    let mut package = "";
    let mut items = Vec::new();
    let mut unknown_imports = false;
    let mut imports = Imports::default();
    for n in root.named_children(&mut root.walk()) {
        match n.kind() {
            "package_clause" | "package_declaration" => {
                let Some(name) = n.named_child(0) else {
                    return Ok(());
                };
                if !matches!(
                    name.kind(),
                    "package_identifier" | "identifier" | "scoped_identifier"
                ) {
                    return Ok(());
                }
                package = text(name);
            }
            "import_declaration" => {
                if go && (text(n).contains("\"C\"") || text(n).contains("`C`")) {
                    return Ok(());
                }
                unknown_imports |= !import_names(n, src, go, &mut imports);
            }
            "function_declaration" | "class_declaration" | "record_declaration" => items.push(n),
            "type_declaration" | "method_declaration" if go => items.push(n),
            _ => (),
        }
    }
    if go && package.is_empty() {
        return Ok(());
    }
    if go {
        db.prepare_cached(
            "INSERT INTO refs SELECT path,id,?2,'pkg_owner',start
            FROM symbols WHERE path=?1 AND kind='file'",
        )?
        .execute(params![path, package])?;
    }
    for item in items {
        if go && item.kind() != "function_declaration" {
            go_declaration(db, path, src, package, item)?;
            continue;
        }
        let Some(name) = item.child_by_field_name("name").map(text) else {
            continue;
        };
        if go {
            if matches!(name, "_" | "init") || item.child_by_field_name("type_parameters").is_some()
            {
                continue;
            }
            let Some(id) = anchor(db, path, name, "function", item)? else {
                continue;
            };
            let Some(params) = item.child_by_field_name("parameters") else {
                continue;
            };
            if let Some(arity) =
                go_arity(params).filter(|_| item.child_by_field_name("body").is_some())
            {
                record(
                    db,
                    path,
                    &id,
                    &format!("{package} {name}/{arity}"),
                    "pkg_member",
                    item,
                )?;
            }
            if !unknown_imports {
                sites(db, path, src, package, &id, item, None, &imports)?;
            }
        } else {
            let qualified = if package.is_empty() {
                name.to_owned()
            } else {
                format!("{package}::{name}")
            };
            let Some(class) = anchor(db, path, &qualified, "class", item)? else {
                continue;
            };
            let owner = if let Some(params) = item.child_by_field_name("type_parameters") {
                let count = params
                    .named_children(&mut params.walk())
                    .filter(|n| n.kind() == "type_parameter")
                    .count();
                format!("{count}/{package} {name}")
            } else {
                format!("{package} {name}")
            };
            record(db, path, &class, &owner, "pkg_class", item)?;
            let Some(body) = item.child_by_field_name("body") else {
                continue;
            };
            // No classpath: inherited fields, nested types and imports can
            // all change a simple qualifier's meaning.
            let simple = !unknown_imports
                && ["superclass", "interfaces", "type_parameters"]
                    .iter()
                    .all(|f| item.child_by_field_name(f).is_none());
            let mut blocked = HashSet::from([name]);
            let mut methods = Vec::new();
            for node in body.named_children(&mut body.walk()) {
                if node.kind() == "method_declaration" {
                    methods.push(node);
                } else {
                    let mut todo = vec![node];
                    while let Some(n) = todo.pop() {
                        if n.kind() == "identifier" {
                            blocked.insert(text(n));
                        }
                        todo.extend(n.named_children(&mut n.walk()));
                    }
                }
            }
            // The Java walker synthesizes both a field and a zero-argument
            // method at a record component. Only the latter is callable.
            // An explicit method owns its own source location, even when
            // it shares the line with the component.
            if item.kind() == "record_declaration" {
                if let Some(params) = item.child_by_field_name("parameters") {
                    for param in params.named_children(&mut params.walk()) {
                        let Some(component) = component_name(param) else {
                            continue;
                        };
                        let member = text(component);
                        blocked.insert(member);
                        let q = format!("{qualified}::{member}");
                        if let Some(id) = java_method(db, path, src, &q, component)? {
                            record(
                                db,
                                path,
                                &id,
                                &format!("{package} {name}.#{member}()"),
                                "pkg_member",
                                component,
                            )?;
                        }
                    }
                }
            }
            let public_class = imports::modifier(item, "public")
                && !package.is_empty()
                && path == format!("{}/{}.java", package.replace('.', "/"), name);
            for &m in &methods {
                if let Some(local) = m.child_by_field_name("name").map(text) {
                    if matches!(imports.get(local), Some(Import::Static(_))) {
                        blocked.insert(local);
                    }
                }
            }
            for m in methods {
                let Some(member) = m.child_by_field_name("name").map(text) else {
                    continue;
                };
                let Some(id) = java_method(db, path, src, &format!("{qualified}::{member}"), m)?
                else {
                    continue;
                };
                let modifiers = m.named_child(0).filter(|n| n.kind() == "modifiers");
                let has = |kind: &str| {
                    modifiers.is_some_and(|n| n.children(&mut n.walk()).any(|x| x.kind() == kind))
                };
                let static_method = has("static");
                if (static_method || m.child_by_field_name("body").is_some())
                    && !has("private")
                    && m.child_by_field_name("type_parameters").is_none()
                {
                    if let Some(sig) = m
                        .child_by_field_name("parameters")
                        .and_then(|a| signature(a, src, true))
                    {
                        if public_class
                            && static_method
                            && has("public")
                            && sig.is_empty()
                            && m.child_by_field_name("body").is_some()
                        {
                            record(
                                db,
                                path,
                                &id,
                                &format!("{package}.{name}.{member}"),
                                "pkg_public",
                                m,
                            )?;
                        }
                        let marker = if static_method { "" } else { "#" };
                        record(
                            db,
                            path,
                            &id,
                            &format!("{package} {name}.{marker}{member}({sig})"),
                            "pkg_member",
                            m,
                        )?;
                    }
                }
                if simple {
                    sites(db, path, src, package, &id, m, Some(&blocked), &imports)?;
                }
            }
        }
    }
    Ok(())
}

fn component_name(param: Node) -> Option<Node> {
    let decl = match param.kind() {
        "formal_parameter" => param,
        "spread_parameter" => param
            .named_children(&mut param.walk())
            .find(|n| n.kind() == "variable_declarator")?,
        _ => return None,
    };
    decl.child_by_field_name("name")
}

fn instance_key(package: &str, ty: &str, arity: usize, member: &str, sig: &str) -> String {
    if arity == 0 {
        format!("{package} {ty}.#{member}({sig})")
    } else {
        format!("{arity}/{package} {ty}.#{member}({sig})")
    }
}

fn signature(args: Node, src: &str, formal: bool) -> Option<String> {
    if args.named_child_count() == 0 {
        return Some(String::new());
    }
    // An unqualified String may denote a project type, not java.lang.String.
    let types = java_args(args, src, formal)?;
    (!types.contains(&"String")).then(|| types.join(","))
}

fn sites(
    db: &Connection,
    path: &str,
    src: &str,
    package: &str,
    id: &str,
    item: Node,
    fields: Option<&HashSet<&str>>,
    imports: &Imports<'_>,
) -> Res<()> {
    let text = |n: Node| &src[n.byte_range()];
    let mut blocked = HashSet::new();
    let mut calls = Vec::new();
    let mut imported = Vec::new();
    let mut instances = Vec::new();
    let mut locals = locals::Locals::default();
    let mut receivers = HashMap::new();
    let params = item.child_by_field_name("parameters");
    if let Some(list) = params {
        for p in list.named_children(&mut list.walk()) {
            if !matches!(p.kind(), "parameter_declaration" | "formal_parameter") {
                continue;
            }
            let plain = receiver_type(p, src, fields.is_none()).map(|ty| (ty, 0));
            if let Some((ty, arity)) = plain.or_else(|| fields.and_then(|_| parameterized(p, src)))
            {
                for name in p.children_by_field_name("name", &mut p.walk()).map(text) {
                    if name != "_"
                        && !imports.contains(ty)
                        && !fields.is_some_and(|f| f.contains(ty))
                    {
                        receivers.insert(name, (ty, arity));
                    }
                }
            }
        }
    }
    let mut todo = vec![item];
    while let Some(n) = todo.pop() {
        if fields.is_some() {
            locals.observe(n, src);
        }
        match n.kind() {
            "func_literal" | "lambda_expression" | "class_body" => continue,
            "call_expression" if fields.is_none() => {
                if let (Some(f), Some(args)) = (
                    n.child_by_field_name("function")
                        .filter(|f| f.kind() == "selector_expression"),
                    n.child_by_field_name("arguments"),
                ) {
                    if let (Some(obj), Some(method)) = (
                        f.child_by_field_name("operand")
                            .filter(|o| o.kind() == "identifier"),
                        f.child_by_field_name("field"),
                    ) {
                        let head = text(obj);
                        if let Some(Import::Go(package)) = imports.get(head) {
                            let symbol = text(method);
                            if args.named_child_count() == 0
                                && symbol.starts_with(|c: char| c.is_ascii_uppercase())
                            {
                                imported.push((head, format!("{package} {symbol}/0"), n));
                            }
                        }
                        if let Some((ty, _)) = receivers.get(head) {
                            let arity = args
                                .named_children(&mut args.walk())
                                .filter(|a| !a.is_extra())
                                .count();
                            instances.push((
                                head,
                                format!("{package} {ty}.#{}/{arity}", text(method)),
                                n,
                            ));
                        }
                    }
                }
                let Some(f) = n
                    .child_by_field_name("function")
                    .filter(|x| x.kind() == "identifier")
                else {
                    todo.extend(n.named_children(&mut n.walk()));
                    continue;
                };
                if let Some(args) = n.child_by_field_name("arguments") {
                    let name = text(f);
                    calls.push((
                        name,
                        format!(
                            "{package} {name}/{}",
                            args.named_children(&mut args.walk())
                                .filter(|n| !n.is_extra())
                                .count()
                        ),
                        n,
                    ));
                }
            }
            "method_invocation" if fields.is_some() => {
                if n.child_by_field_name("type_arguments").is_none()
                    && n.child_by_field_name("arguments")
                        .is_some_and(|a| a.named_child_count() == 0)
                {
                    if let Some(member) = n.child_by_field_name("name").map(text) {
                        match n.child_by_field_name("object") {
                            Some(obj) if obj.kind() == "identifier" => {
                                let owner = text(obj);
                                if let Some(Import::JavaType(class)) = imports.get(owner) {
                                    imported.push((owner, format!("{class}.{member}"), n));
                                }
                            }
                            Some(obj) if obj.kind() == "field_access" => {
                                locals.static_field(obj, member, n, src);
                            }
                            None => {
                                if let Some(Import::Static(target)) = imports.get(member) {
                                    imported.push((member, target.to_owned(), n));
                                }
                            }
                            _ => (),
                        }
                    }
                }
                if let (Some(obj), Some(name), Some(sig)) = (
                    n.child_by_field_name("object")
                        .filter(|x| x.kind() == "identifier"),
                    n.child_by_field_name("name"),
                    n.child_by_field_name("arguments")
                        .and_then(|a| signature(a, src, false)),
                ) {
                    let owner = text(obj);
                    if let Some((ty, arity)) = receivers.get(owner) {
                        if n.child_by_field_name("type_arguments").is_none() {
                            instances.push((
                                owner,
                                instance_key(package, ty, *arity, text(name), &sig),
                                n,
                            ));
                        }
                    } else {
                        if n.child_by_field_name("type_arguments").is_none() {
                            locals.call(owner, text(name), sig.clone(), n);
                        }
                        calls.push((owner, format!("{package} {owner}.{}({sig})", text(name)), n));
                    }
                }
            }
            // Block throughout the containing function, even when the
            // declaration shadows the name only for a smaller block.
            "short_var_declaration"
            | "range_clause"
            | "receive_statement"
            | "type_switch_statement" => {
                if let Some(lhs) = n
                    .child_by_field_name("left")
                    .or_else(|| n.child_by_field_name("alias"))
                {
                    for ident in lhs.named_children(&mut lhs.walk()) {
                        blocked.insert(text(ident));
                        receivers.remove(text(ident));
                    }
                    blocked.insert(text(lhs));
                    receivers.remove(text(lhs));
                }
            }
            "parameter_declaration"
            | "variadic_parameter_declaration"
            | "var_spec"
            | "const_spec"
            | "type_spec"
            | "type_alias"
            | "formal_parameter"
            | "variable_declarator"
            | "catch_formal_parameter"
            | "enhanced_for_statement"
            | "resource"
            | "class_declaration"
            | "record_declaration" => {
                for name in n.children_by_field_name("name", &mut n.walk()) {
                    blocked.insert(text(name));
                    if n.parent() != params {
                        receivers.remove(text(name));
                    }
                }
            }
            "type_parameter" | "type_pattern" | "instanceof_expression" | "spread_parameter" => {
                return Ok(())
            }
            _ => (),
        }
        todo.extend(n.named_children(&mut n.walk()));
    }
    if let Some(fields) = fields {
        locals.publish(
            db, path, src, package, id, imports, fields, item, &blocked, &receivers,
        )?;
    }
    for (name, key, call) in imported {
        if !blocked.contains(name) && !fields.is_some_and(|f| f.contains(name)) {
            record(db, path, id, &key, "pkg_import_site", call)?;
        }
    }
    for (name, key, call) in instances {
        if receivers.contains_key(name) {
            record(db, path, id, &key, "pkg_site", call)?;
        }
    }
    for (name, key, call) in calls {
        if !blocked.contains(name)
            && !imports.contains(name)
            && !fields.is_some_and(|f| f.contains(name))
        {
            record(db, path, id, &key, "pkg_site", call)?;
        }
    }
    Ok(())
}

pub(crate) fn link(db: &Connection) -> Res<()> {
    imports::link(db)?;
    // Keep only declarations resident. Do not retain all call sites while
    // building a package lookup, or read unrelated languages' references.
    let mut declarations = HashMap::new();
    let mut read = db.prepare(
        "SELECT f.lang,r.path,r.src,r.name,r.line FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang IN ('go','java') AND f.error='' AND r.kind IN (?1,?2)",
    )?;
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,1)")?;
    for members in [true, false] {
        let kinds = if members {
            ["pkg_member", "pkg_class"]
        } else {
            ["pkg_site", "pkg_site"]
        };
        let mut rows = read.query(kinds)?;
        while let Some(row) = rows.next()? {
            let lang: String = row.get(0)?;
            let path: String = row.get(1)?;
            let mut key: String = row.get(3)?;
            let dir = Path::new(&path)
                .parent()
                .unwrap_or(Path::new(""))
                .to_owned();
            let java = lang == "java";
            let arity = if java {
                let (base, count) = java_key(&key);
                key.drain(..key.len() - base.len());
                count
            } else {
                0
            };
            let lookup = (lang, dir, key);
            if members {
                declarations
                    .entry(lookup)
                    .and_modify(|v| *v = None)
                    .or_insert(Some((path, row.get::<_, String>(2)?, arity)));
                continue;
            }
            let Some(Some((file, dst, _))) = declarations.get(&lookup) else {
                continue;
            };
            // Go already resolves same-file receivers during extraction.
            // Java's package sites contain only qualified calls: a sibling
            // type is visible even if it shares the compilation unit.
            if !java && file == &path {
                continue;
            }
            if java || lookup.2.contains(".#") {
                let (lang, dir, key) = lookup;
                let Some((class, _)) = key.rsplit_once('.') else {
                    continue;
                };
                let Some(Some((owner, _, declared))) =
                    declarations.get(&(lang, dir, class.to_owned()))
                else {
                    continue;
                };
                if java && (owner != file || (arity != 0 && arity != *declared)) {
                    continue;
                }
            }
            insert.execute(params![
                path,
                row.get::<_, String>(2)?,
                dst,
                row.get::<_, i64>(4)?
            ])?;
        }
    }
    Ok(())
}
