//! Direct file modules, not a path search. Root syntax establishes the
//! caller's namespace; child syntax establishes parent-visible declarations.
use super::{params, Connection, HashMap, HashSet, Node, Path, Res};

pub(super) fn plain(mut item: Node) -> bool {
    while let Some(prev) = item.prev_named_sibling() {
        match prev.kind() {
            "line_comment" | "block_comment" => item = prev,
            "attribute_item" => return false,
            _ => break,
        }
    }
    true
}

fn visible(n: Node, src: &str) -> bool {
    n.named_child(0).is_some_and(|v| {
        v.kind() == "visibility_modifier"
            && matches!(&src[v.byte_range()], "pub" | "pub(crate)" | "pub(super)")
    })
}

pub(super) fn parameter<'a>(ty: &'a str, children: &HashSet<&str>) -> Option<&'a str> {
    let path = ty.strip_prefix("crate::").unwrap_or(ty);
    let (module, owner) = path.split_once("::")?;
    (children.contains(module) && crate::resolve::identifier(owner)).then_some(path)
}

// Only plain inherent methods on parent-visible, non-generic structs.
// Matching an impl alone cannot prove the parameter type is accessible.
fn methods(db: &Connection, path: &str, src: &str, item: Node) -> Res<()> {
    let (Some(ty), Some(body)) = (
        item.child_by_field_name("type")
            .filter(|t| t.kind() == "type_identifier"),
        item.child_by_field_name("body"),
    ) else {
        return Ok(());
    };
    if item.child_by_field_name("trait").is_some() || !eligible(item) {
        return Ok(());
    }
    let text = |n: Node| &src[n.byte_range()];
    for m in body.named_children(&mut body.walk()) {
        if m.kind() != "function_item" || !visible(m, src) || !eligible(m) {
            continue;
        }
        let (Some(name), Some(args)) = (
            m.child_by_field_name("name"),
            m.child_by_field_name("parameters"),
        ) else {
            continue;
        };
        if !args.named_child(0).is_some_and(|n| text(n) == "&self")
            || args
                .named_children(&mut args.walk())
                .skip(1)
                .any(|p| p.kind() != "parameter")
        {
            continue;
        }
        let q = format!("{}::{}", text(ty), text(name));
        let key = format!("{q}/{}", args.named_child_count() - 1);
        db.prepare_cached(
            "INSERT INTO refs SELECT path,id,?4,'rust_visible_method',start FROM symbols
            WHERE path=?1 AND q=?2 AND kind='method' AND start=?3",
        )?
        .execute(params![path, q, m.start_position().row + 1, key])?;
    }
    Ok(())
}

// Lint levels do not change which child modules exist. Do not look
// through cfg_attr, custom attributes, macros or non-list options.
fn lint_only(node: Node, src: &str) -> bool {
    let Some(attr) = node.named_child(0).filter(|n| n.kind() == "attribute") else {
        return false;
    };
    let Some(name) = attr.named_child(0).filter(|n| n.kind() == "identifier") else {
        return false;
    };
    if !matches!(
        &src[name.byte_range()],
        "allow" | "warn" | "deny" | "forbid"
    ) {
        return false;
    }
    let Some(args) = attr.child_by_field_name("arguments") else {
        return false;
    };
    let text = &src[args.byte_range()];
    let Some(list) = text.strip_prefix('(').and_then(|s| s.strip_suffix(')')) else {
        return false;
    };
    list.split(',')
        .all(|name| crate::resolve::identifier(name.trim()))
}

pub(super) fn declarations<'a>(
    db: &Connection,
    path: &str,
    src: &'a str,
    root: Node,
) -> Res<HashSet<&'a str>> {
    let mut children = HashSet::new();
    if root.has_error() {
        return Ok(children);
    }
    let file = Path::new(path);
    let supported = |dir: &Path| dir.as_os_str().is_empty() || dir.ends_with("src");
    let Some(directory) = file.parent() else {
        return Ok(children);
    };
    let name = file.file_name().and_then(|v| v.to_str());
    // Deeper files cannot be direct children of an eligible root. Avoid
    // persisting visibility facts for them, even on a future module edit.
    if !supported(directory)
        && !(name == Some("mod.rs") && directory.parent().is_some_and(supported))
    {
        return Ok(children);
    }
    if root
        .named_children(&mut root.walk())
        .any(|n| n.kind() == "inner_attribute_item" && !lint_only(n, src))
    {
        return Ok(children);
    }
    let at_root = matches!(name, Some("lib.rs" | "main.rs")) && supported(directory);
    let mut seen = HashSet::new();
    let mut conflicts = HashSet::new();
    let mut record = db.prepare_cached(
        "INSERT INTO refs SELECT path,id,name,'rust_visible_fn',start FROM symbols
         WHERE path=?1 AND q=?2 AND kind='function' AND start=?3",
    )?;
    for n in root.named_children(&mut root.walk()) {
        if !at_root && n.kind() == "impl_item" {
            methods(db, path, src, n)?;
            continue;
        }
        let Some(name) = n.child_by_field_name("name") else {
            continue;
        };
        let key = &src[name.byte_range()];
        if at_root && !seen.insert(key) {
            conflicts.insert(key);
        }
        match n.kind() {
            "mod_item" if at_root && n.child_by_field_name("body").is_none() && plain(n) => {
                children.insert(key);
            }
            "function_item" if !at_root && plain(n) && visible(n, src) => {
                record.execute(params![path, key, n.start_position().row + 1])?;
            }
            "struct_item" if !at_root && eligible(n) && visible(n, src) => {
                db.prepare_cached(
                    "INSERT INTO refs SELECT path,id,name,'rust_visible_type',start FROM symbols
                    WHERE path=?1 AND q=?2 AND kind='struct' AND start=?3",
                )?
                .execute(params![path, key, n.start_position().row + 1])?;
            }
            _ => {}
        }
    }
    children.retain(|name| !conflicts.contains(name));
    Ok(children)
}

pub(super) fn eligible(item: Node) -> bool {
    item.child_by_field_name("type_parameters").is_none() && plain(item)
}

// A block item is in scope throughout the block, even above its textual
// declaration. Only accept simple aliases of a declared root child. A
// nested use, glob or competing alias is not permission to fall back.
pub(super) fn aliases<'a>(
    body: Node,
    src: &'a str,
    children: &HashSet<&str>,
) -> Option<HashMap<&'a str, &'a str>> {
    let mut aliases = HashMap::new();
    for item in body
        .named_children(&mut body.walk())
        .filter(|n| n.kind() == "use_declaration")
    {
        let clause = item.child_by_field_name("argument")?;
        if clause.kind() != "use_as_clause" {
            return None;
        }
        let name = &src[clause.child_by_field_name("alias")?.byte_range()];
        let path = &src[clause.child_by_field_name("path")?.byte_range()];
        let module = path.strip_prefix("crate::").unwrap_or(path);
        if name == "_" || !children.contains(module) || aliases.insert(name, module).is_some() {
            return None;
        }
    }
    // Chained aliases need a separate name-resolution pass.
    if aliases.values().any(|target| aliases.contains_key(target)) {
        return None;
    }
    Some(aliases)
}

pub(crate) fn link(db: &Connection, files: &HashSet<&str>) -> Res<()> {
    let mut calls = db.prepare(
        "SELECT path,src,name,line,kind FROM refs
         WHERE kind IN ('rust_child_call','rust_child_receiver') AND src IS NOT NULL",
    )?;
    let mut add = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(s.id),'calls',?3,1
         FROM symbols s INDEXED BY sym_path JOIN files f ON f.path=s.path
         WHERE s.path=?4 AND s.name=?5 AND s.q=s.name AND s.kind='function'
           AND f.lang='rust' AND f.error=''
         HAVING count(*)=1 AND min(s.id) IN
          (SELECT src FROM refs INDEXED BY refs_path WHERE path=?4 AND kind='rust_visible_fn' AND name=?5)"
    )?;
    let mut method = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(m.id),'calls',?3,1
         FROM symbols m INDEXED BY sym_q JOIN files f ON f.path=m.path
         WHERE m.path=?4 AND m.q=?5 AND m.kind='method' AND f.lang='rust' AND f.error=''
           AND (SELECT count(*) FROM symbols s INDEXED BY sym_q
                WHERE s.path=?4 AND s.q=?6 AND s.kind IN ('struct','enum','union','trait'))=1
           AND EXISTS (SELECT 1 FROM refs INDEXED BY refs_path
                WHERE path=?4 AND kind='rust_visible_type' AND name=?6)
         HAVING count(*)=1 AND min(m.id) IN
           (SELECT src FROM refs INDEXED BY refs_path WHERE path=?4 AND kind='rust_visible_method' AND name=?7)"
    )?;
    let mut rows = calls.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let name = row.get_ref(2)?.as_str()?;
        let Some((child, function)) = name.split_once("::") else {
            continue;
        };
        if !crate::resolve::identifier(child) {
            continue;
        }
        let base = path
            .rsplit_once('/')
            .map_or("", |(dir, _)| &path[..=dir.len()]);
        let choices = [format!("{base}{child}.rs"), format!("{base}{child}/mod.rs")];
        let mut existing = choices.iter().filter(|v| files.contains(v.as_str()));
        let Some(target) = existing.next() else {
            continue;
        };
        if existing.next().is_some() {
            continue;
        }
        if row.get_ref(4)?.as_str()? == "rust_child_receiver" {
            let Some((q, _)) = function.rsplit_once('/') else {
                continue;
            };
            let Some((owner, _)) = q.split_once("::") else {
                continue;
            };
            method.execute(params![
                path,
                row.get_ref(1)?.as_str()?,
                row.get::<_, i64>(3)?,
                target,
                q,
                owner,
                function
            ])?;
        } else if crate::resolve::identifier(function) {
            add.execute(params![
                path,
                row.get_ref(1)?.as_str()?,
                row.get::<_, i64>(3)?,
                target,
                function
            ])?;
        }
    }
    Ok(())
}
