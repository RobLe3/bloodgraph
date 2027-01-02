//! Java local types shadow package types only in the declaring block,
//! starting at their declaration. Resolve a variable's type at its
//! declaration, not at a later use with a different type in scope.
use super::{
    imports, java_method, parameterized, receiver_type, record, signature, Connection, HashMap,
    HashSet, Imports, Node, Res,
};
use rusqlite::params;

#[derive(Default)]
pub(super) struct Locals<'t> {
    variables: HashMap<&'t str, Vec<Node<'t>>>,
    types: HashMap<&'t str, Vec<Node<'t>>>,
    field_calls: Vec<(&'t str, &'t str, &'t str, Node<'t>)>,
    calls: Vec<(&'t str, &'t str, String, Node<'t>)>,
}

fn visible<'t>(nodes: &[Node<'t>], site: Node, variable: bool) -> Option<Node<'t>> {
    nodes
        .iter()
        .copied()
        .filter(|n| {
            let decl = if variable { n.parent() } else { Some(*n) };
            let Some(block) = decl.and_then(|d| d.parent()) else {
                return false;
            };
            // Colon labels share their enclosing switch block. A braced
            // case or arrow body is an ordinary nested block instead.
            let block = if block.kind() == "switch_block_statement_group" {
                let Some(parent) = block.parent() else {
                    return false;
                };
                parent
            } else {
                block
            };
            matches!(block.kind(), "block" | "switch_block")
                && n.end_byte() <= site.start_byte()
                && site.end_byte() <= block.end_byte()
        })
        .max_by_key(|n| n.start_byte())
}

impl<'t> Locals<'t> {
    pub(super) fn observe(&mut self, n: Node<'t>, src: &'t str) {
        let index = match n.kind() {
            "variable_declarator"
                if n.parent()
                    .is_some_and(|p| p.kind() == "local_variable_declaration") =>
            {
                &mut self.variables
            }
            "record_declaration"
            | "class_declaration"
            | "enum_declaration"
            | "interface_declaration" => &mut self.types,
            _ => return,
        };
        if let Some(name) = n.child_by_field_name("name") {
            index.entry(&src[name.byte_range()]).or_default().push(n);
        }
    }

    pub(super) fn call(&mut self, owner: &'t str, member: &'t str, sig: String, n: Node<'t>) {
        self.calls.push((owner, member, sig, n));
    }

    pub(super) fn static_field(
        &mut self,
        obj: Node,
        member: &'t str,
        site: Node<'t>,
        src: &'t str,
    ) {
        if let (Some(head), Some(field)) = (
            obj.child_by_field_name("object")
                .filter(|n| n.kind() == "identifier"),
            obj.child_by_field_name("field")
                .filter(|n| n.kind() == "identifier"),
        ) {
            self.field_calls.push((
                &src[head.byte_range()],
                &src[field.byte_range()],
                member,
                site,
            ));
        }
    }

    pub(super) fn publish(
        self,
        db: &Connection,
        path: &str,
        src: &str,
        package: &str,
        id: &str,
        imports: &Imports<'_>,
        fields: &HashSet<&str>,
        item: Node,
        blocked: &HashSet<&str>,
        receivers: &HashMap<&str, (&str, usize)>,
    ) -> Res<()> {
        for (owner, field, member, site) in self.field_calls {
            if blocked.contains(owner)
                || fields.contains(owner)
                || imports.contains(owner)
                || self.types.contains_key(owner)
            {
                continue;
            }
            let Some(root) = item
                .parent()
                .and_then(|b| b.parent())
                .and_then(|c| c.parent())
            else {
                continue;
            };
            let Some(ty) = unique_type(root, owner, src) else {
                continue;
            };
            if !self_field(ty, src, owner, field) {
                continue;
            }
            let Some(target) = method(ty, src, member, "") else {
                continue;
            };
            if imports::modifier(target, "private") {
                continue;
            }
            let q = if package.is_empty() {
                format!("{owner}::{member}")
            } else {
                format!("{package}::{owner}::{member}")
            };
            if let Some(dst) = java_method(db, path, src, &q, target)? {
                db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,0)")?
                    .execute(params![path, id, dst, site.start_position().row + 1])?;
            }
        }
        let mut caller = None;
        for (owner, member, sig, site) in self.calls {
            let var = self
                .variables
                .get(owner)
                .and_then(|v| visible(v, site, true));
            let receiver = match var {
                Some(var) => variable_type(var, src, receivers),
                None if blocked.contains(owner) || fields.contains(owner) => {
                    declared_member(item, owner, src, blocked.contains(owner))
                        .map(|(outer, inner)| Receiver::Nested(outer, inner))
                }
                None => None,
            };
            let (target, q) = match receiver {
                None => continue,
                Some(Receiver::Nested(outer, inner)) => {
                    if imports.contains(outer)
                        || fields.contains(outer)
                        || self.types.contains_key(outer)
                    {
                        continue;
                    }
                    let Some(root) = item
                        .parent()
                        .and_then(|p| p.parent())
                        .and_then(|p| p.parent())
                    else {
                        continue;
                    };
                    let Some(outer_type) = unique_type(root, outer, src) else {
                        continue;
                    };
                    let Some(body) = outer_type.child_by_field_name("body") else {
                        continue;
                    };
                    let Some(inner_type) = unique_type(body, inner, src) else {
                        continue;
                    };
                    let Some(target) = method(inner_type, src, member, &sig) else {
                        continue;
                    };
                    let prefix = if package.is_empty() {
                        String::new()
                    } else {
                        format!("{package}::")
                    };
                    (target, format!("{prefix}{outer}::{inner}::{member}"))
                }
                Some(Receiver::Nominal(var, ty, count)) => {
                    let Some(local) = self.types.get(ty).and_then(|v| visible(v, var, false))
                    else {
                        if !fields.contains(ty) && !imports.contains(ty) {
                            let key = super::instance_key(package, ty, count, member, &sig);
                            record(db, path, id, &key, "pkg_site", site)?;
                        }
                        continue;
                    };
                    // A missing member of a local type must not fall through
                    // to the same spelling in its package.
                    if count != 0 {
                        continue;
                    }
                    let Some(target) = method(local, src, member, &sig) else {
                        continue;
                    };
                    if caller.is_none() {
                        caller = Some(
                            db.prepare_cached("SELECT q FROM symbols WHERE id=?")?
                                .query_row([id], |r| r.get::<_, String>(0))?,
                        );
                    }
                    (
                        target,
                        format!("{}::{ty}::{member}", caller.as_deref().unwrap()),
                    )
                }
            };
            if let Some(dst) = java_method(db, path, src, &q, target)? {
                db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'calls',?,0)")?
                    .execute(params![path, id, dst, site.start_position().row + 1])?;
            }
        }
        Ok(())
    }
}

fn scoped<'a>(decl: Node, src: &'a str) -> Option<(&'a str, &'a str)> {
    let ty = decl.child_by_field_name("type")?;
    if ty.kind() != "scoped_type_identifier" || decl.child_by_field_name("dimensions").is_some() {
        return None;
    }
    let mut cursor = ty.walk();
    let mut parts = ty.named_children(&mut cursor).filter(|n| !n.is_extra());
    let (a, b) = (parts.next()?, parts.next()?);
    if a.kind() != "type_identifier" || b.kind() != "type_identifier" || parts.next().is_some() {
        return None;
    }
    Some((&src[a.byte_range()], &src[b.byte_range()]))
}

fn declared_member<'a>(
    item: Node,
    owner: &str,
    src: &'a str,
    blocked: bool,
) -> Option<(&'a str, &'a str)> {
    let named = |n: Node| {
        n.child_by_field_name("name")
            .is_some_and(|id| &src[id.byte_range()] == owner)
    };
    let params = item.child_by_field_name("parameters")?;
    for p in params.named_children(&mut params.walk()) {
        if p.kind() == "formal_parameter" && named(p) {
            return scoped(p, src);
        }
    }
    if blocked {
        return None;
    }
    let body = item.parent()?;
    for field in body
        .named_children(&mut body.walk())
        .filter(|n| n.kind() == "field_declaration")
    {
        for var in field.children_by_field_name("declarator", &mut field.walk()) {
            if named(var) && var.child_by_field_name("dimensions").is_none() {
                return scoped(field, src);
            }
        }
    }
    None
}

fn unique_type<'t>(root: Node<'t>, name: &str, src: &str) -> Option<Node<'t>> {
    let mut cursor = root.walk();
    let mut matches = root.named_children(&mut cursor).filter(|n| {
        matches!(
            n.kind(),
            "class_declaration"
                | "record_declaration"
                | "enum_declaration"
                | "interface_declaration"
        ) && n
            .child_by_field_name("name")
            .is_some_and(|id| &src[id.byte_range()] == name)
    });
    let candidate = matches.next()?;
    (matches.next().is_none()
        && matches!(candidate.kind(), "class_declaration" | "record_declaration"))
    .then_some(candidate)
}

// Only Type.FIELD.method() with a directly declared static field of
// that very type. The initializer is not evidence of the declared type.
fn self_field(ty: Node, src: &str, owner: &str, field: &str) -> bool {
    let Some(body) = ty.child_by_field_name("body") else {
        return false;
    };
    let mut found = false;
    for decl in body
        .named_children(&mut body.walk())
        .filter(|n| n.kind() == "field_declaration")
    {
        for var in decl.children_by_field_name("declarator", &mut decl.walk()) {
            if !var
                .child_by_field_name("name")
                .is_some_and(|id| &src[id.byte_range()] == field)
            {
                continue;
            }
            if found
                || !imports::modifier(decl, "static")
                || imports::modifier(decl, "private")
                || receiver_type(decl, src, false) != Some(owner)
                || var.child_by_field_name("dimensions").is_some()
            {
                return false;
            }
            found = true;
        }
    }
    found
}

enum Receiver<'a> {
    Nominal(Node<'a>, &'a str, usize),
    Nested(&'a str, &'a str),
}

fn variable_type<'a>(
    var: Node<'a>,
    src: &'a str,
    params: &HashMap<&str, (&'a str, usize)>,
) -> Option<Receiver<'a>> {
    if var.child_by_field_name("dimensions").is_some() {
        return None;
    }
    let mut decl = var.parent()?;
    let ty = decl.child_by_field_name("type")?;
    if &src[ty.byte_range()] == "var" {
        decl = var.child_by_field_name("value")?;
        if decl.kind() != "object_creation_expression"
            || decl
                .named_children(&mut decl.walk())
                .any(|n| n.kind() == "class_body")
        {
            return None;
        }
        let head = decl.child(0)?;
        if head.kind() != "new" {
            // host.new Item() names a member of the host type. Never
            // retry an unresolved qualifier as a package-level Item.
            if head.kind() != "identifier" {
                return None;
            }
            let &(outer, 0) = params.get(&src[head.byte_range()])? else {
                return None;
            };
            return Some(Receiver::Nested(outer, receiver_type(decl, src, false)?));
        }
    }
    if let Some((outer, inner)) = scoped(decl, src) {
        return Some(Receiver::Nested(outer, inner));
    }
    let (name, arity) = receiver_type(decl, src, false)
        .map(|name| (name, 0))
        .or_else(|| parameterized(decl, src))?;
    Some(Receiver::Nominal(var, name, arity))
}

fn method<'t>(owner: Node<'t>, src: &str, member: &str, sig: &str) -> Option<Node<'t>> {
    if !matches!(owner.kind(), "record_declaration" | "class_declaration")
        || owner.child_by_field_name("type_parameters").is_some()
    {
        return None;
    }
    let body = owner.child_by_field_name("body")?;
    let named = |n: Node| {
        n.child_by_field_name("name")
            .is_some_and(|name| &src[name.byte_range()] == member)
    };
    let mut found = None;
    for m in body.named_children(&mut body.walk()) {
        if m.kind() != "method_declaration"
            || !named(m)
            || signature(m.child_by_field_name("parameters")?, src, true).as_deref() != Some(sig)
        {
            continue;
        }
        if found.is_some()
            || imports::modifier(m, "static")
            || m.child_by_field_name("type_parameters").is_some()
        {
            return None;
        }
        found = Some(m);
    }
    if found.is_some() || !sig.is_empty() || owner.kind() != "record_declaration" {
        return found;
    }
    let params = owner.child_by_field_name("parameters")?;
    for p in params.named_children(&mut params.walk()) {
        if let Some(name) = super::component_name(p) {
            if &src[name.byte_range()] == member {
                return Some(name);
            }
        }
    }
    None
}
