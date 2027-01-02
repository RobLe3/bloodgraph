use crate::*;

// Ordinary src/ crates only. Leave custom module paths, macros and wildcard uses unresolved.
fn rust_bindings(db: &Connection, files: &HashSet<&str>) -> Res<()> {
    let mut stmt = db.prepare(
        "SELECT DISTINCT r.path,r.name,r.kind FROM refs r JOIN files f ON f.path=r.path
         WHERE f.lang='rust' AND r.kind IN ('calls','rust_use','implements') AND r.name GLOB 'crate::*'",
    )?;
    let mut rows = stmt.query([])?;
    let mut insert = db.prepare_cached("INSERT INTO bindings VALUES(?,?,?,?)")?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let name: String = row.get(1)?;
        let (full, local) = if row.get::<_, String>(2)? == "rust_use" {
            let Some((full, alias)) = name.split_once(" as ") else {
                continue;
            };
            if !identifier(alias) {
                continue;
            }
            (full, alias)
        } else {
            (name.as_str(), name.as_str())
        };
        let mut parts: Vec<_> = full["crate::".len()..].split("::").collect();
        if !parts.iter().all(|p| identifier(p)) {
            continue;
        }
        let symbol = parts.pop().unwrap();
        let base = Path::new(&path)
            .ancestors()
            .find(|a| a.ends_with("src"))
            .unwrap_or(Path::new(""));
        let stem = base.join(parts.join("/")).to_string_lossy().into_owned();
        let choices = if parts.is_empty() {
            [base.join("lib.rs"), base.join("main.rs")].map(|p| p.to_string_lossy().into_owned())
        } else {
            [format!("{stem}.rs"), format!("{stem}/mod.rs")]
        };
        let mut possible = choices.into_iter().filter(|s| files.contains(s.as_str()));
        let Some(target) = possible.next() else {
            continue;
        };
        if possible.next().is_some() {
            continue;
        }
        insert.execute(params![path, local, target, symbol])?;
    }
    Ok(())
}

pub(super) fn identifier(s: &str) -> bool {
    !s.is_empty() && s.chars().all(|c| c == '_' || c.is_alphanumeric())
}

// Keep the owner's prefix intact. A nested receiver (self.child.send) is
// not the same thing as a call on self, even if both types have a send.
fn owner_calls(db: &Connection, staged_js: bool) -> Res<()> {
    // A JS-only refresh cannot emit implicit Ruby or template receivers.
    // Filter on the reference before SQLite looks up its owner and file.
    let mut stmt = db.prepare(
        "SELECT r.path,r.src,r.name,r.line,a.q,f.lang,r.kind,a.id FROM refs r
         LEFT JOIN temp.arrow_owner ar ON ar.src=r.src
         JOIN symbols a ON a.id=coalesce(ar.method,r.src) JOIN files f ON f.path=r.path
         WHERE r.kind IN ('calls','callback_calls') AND a.kind='method'
         AND (NOT ?1 OR r.name GLOB 'super.*' OR r.name GLOB 'this.*')
         AND (r.name GLOB 'super.*' OR r.name GLOB 'this.*' OR r.name GLOB 'self.*' OR r.name GLOB 'Self::*' OR f.lang IN ('ruby','cfml','cfscript','razor'))",
    )?;
    let mut rows = stmt.query([staged_js])?;
    let mut insert = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(id),?6,?3,1 FROM symbols
         WHERE path=?1 AND q=?4 AND kind='method' AND
         (?5=0 OR (id IN (SELECT id FROM static_members))=(?7 IN (SELECT id FROM static_members)))
         HAVING count(*)=1",
    )?;
    let mut inherited = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,i.target,?6,?3,1 FROM temp.inherited i
         WHERE i.path=?1 AND i.owner=?4 AND i.name=?5
         AND i.is_static=(?7 IN (SELECT id FROM static_members))
         AND (?8 OR NOT EXISTS (SELECT 1 FROM symbols s
             WHERE s.path=?1 AND s.q=?4||'::'||?5 AND
             (s.kind='property' OR (s.kind='method' AND (s.id IN (SELECT id FROM static_members))=i.is_static))))",
    )?;
    while let Some(row) = rows.next()? {
        let name: String = row.get(2)?;
        let owner: String = row.get(4)?;
        let lang: String = row.get(5)?;
        let Some((prefix, _)) = owner.rsplit_once("::") else {
            continue;
        };
        let method = match lang.as_str() {
            "ruby" => Some(name.strip_prefix("self.").unwrap_or(&name)),
            "cfml" | "cfscript" | "razor" => Some(name.strip_prefix("this.").unwrap_or(&name)),
            "rust" => name
                .strip_prefix("self.")
                .or_else(|| name.strip_prefix("Self::")),
            "javascript" | "typescript" | "jsx" | "tsx" => name
                .strip_prefix("this.")
                .or_else(|| name.strip_prefix("super.")),
            _ => None,
        };
        let Some(method) = method.filter(|s| identifier(s)) else {
            continue;
        };
        let js = matches!(lang.as_str(), "typescript" | "tsx" | "javascript" | "jsx");
        let parent = js && name.starts_with("super.");
        let path = row.get_ref(0)?.as_str()?;
        let source = row.get_ref(1)?.as_str()?;
        let line = row.get::<_, i64>(3)?;
        let relation = row.get_ref(6)?.as_str()?;
        let member = row.get_ref(7)?.as_str()?;
        let q = if lang == "ruby" {
            let Some(target) = ruby::lookup(db, path, prefix, method, member)? else {
                continue;
            };
            target
        } else {
            format!("{prefix}::{method}")
        };
        if !parent
            && insert.execute(params![
                path,
                source,
                line,
                q,
                js || lang == "ruby",
                relation,
                member
            ])? > 0
        {
            continue;
        }
        if js {
            inherited.execute(params![
                path, source, line, prefix, method, relation, member, parent
            ])?;
        }
    }
    Ok(())
}

// A single named parameter or this.field can supply the static type. Never
// collapse a nested access to this.method, or guess from a global name.
// Some(None) means the parameter list is understood and doesn't bind
// receiver. None means unknown: never fall back to a class on that path.
enum Annotation {
    Parameter,
    Property,
    Constructor,
}

fn receiver_type(ty: &str) -> bool {
    ty.split('.').all(identifier)
}

// Type arguments cannot change the declaration of a nominal method.
// Validate the whole argument list before erasing it. In particular,
// A<B> & C<D> is not one application of A. Arrays are allowed only
// inside the arguments; an array receiver is not an instance of A.
fn type_arguments(mut args: &str) -> bool {
    let mut depth = 0usize;
    loop {
        let end = args.find(['<', '>', ',', '[', '|']).unwrap_or(args.len());
        if !receiver_type(args[..end].trim()) {
            return false;
        }
        args = &args[end..];
        if let Some(tail) = args.strip_prefix('<') {
            depth += 1;
            args = tail;
            continue;
        }
        loop {
            args = args.trim_start();
            if let Some(tail) = args.strip_prefix("[]") {
                args = tail;
            } else if let Some(tail) = args.strip_prefix('>') {
                if depth == 0 {
                    return false;
                }
                depth -= 1;
                args = tail;
            } else if let Some(tail) = args.strip_prefix([',', '|']) {
                args = tail;
                break;
            } else {
                return depth == 0 && args.is_empty();
            }
        }
    }
}

#[test]
fn nested_type_arguments_require_complete_terms() {
    for valid in [
        "K,V",
        "Map<K, ns.T[]>",
        "A<B<C>>[][], D",
        "K[], T.U",
        "K | V",
        "X<A | B>, C | null",
    ] {
        assert!(type_arguments(valid), "{valid}");
    }
    for invalid in [
        "",
        "A<>",
        "K,",
        "K,,V",
        "K> & B<V",
        "A<B",
        "K>",
        "T[U]",
        "T[]<U>",
        "K[]X",
        "() => K",
        "K || V",
        "K |",
        "K |,V",
        "| K",
        "K<T> | X<Y",
    ] {
        assert!(!type_arguments(invalid), "{invalid}");
    }
}

// A successful call cannot dispatch on null or undefined. Accept one
// remaining nominal owner, never a choice between different implementations.
// Simple generic arguments don't change where a member is declared.
fn nominal_owner(ty: &str) -> Option<&str> {
    // Strip only outer nullish alternatives. A bar inside type arguments
    // separates their alternatives, not competing receiver declarations.
    let mut owner = ty.trim();
    while let Some((head, tail)) = owner.split_once('|') {
        if !matches!(head.trim(), "null" | "undefined") {
            break;
        }
        owner = tail.trim_start();
    }
    while let Some((head, tail)) = owner.rsplit_once('|') {
        if !matches!(tail.trim(), "null" | "undefined") {
            break;
        }
        owner = head.trim_end();
    }
    if matches!(owner, "null" | "undefined") {
        return None;
    }
    let base = if let Some((name, params)) = owner.split_once('<') {
        let params = params.strip_suffix('>')?;
        if !type_arguments(params) {
            return None;
        }
        name.trim_end()
    } else {
        owner
    };
    receiver_type(base).then_some(base)
}

// A single nested zero-argument construction cannot introduce a sibling
// parameter. Do not try to evaluate the expression or parse arbitrary JS.
fn nested_constructor(value: &str) -> Option<&str> {
    let (outer, inner) = value
        .strip_prefix("new ")?
        .strip_suffix(')')?
        .split_once('(')?;
    let inner = inner.trim().strip_prefix("new ")?.strip_suffix("()")?;
    (identifier(outer) && identifier(inner)).then_some(outer)
}

// A default on a different parameter cannot bind the receiver. Accept
// only simple expressions whose boundaries are unambiguous in a signature.
fn unrelated_default(value: &str) -> bool {
    if receiver_type(value)
        || matches!(value, "{}" | "[]" | "() => {}")
        || nested_constructor(value).is_some()
    {
        return true;
    }
    // Accept literal values only after the lexer has skipped their contents.
    // Expressions that concatenate strings are not a single literal.
    for quote in ['\'', '"'] {
        if let Some(body) = value
            .strip_prefix(quote)
            .and_then(|v| v.strip_suffix(quote))
        {
            return !body.contains([quote, '\\']);
        }
    }
    if let Some(fields) = value.strip_prefix('{').and_then(|v| v.strip_suffix('}')) {
        let fields = fields.trim();
        return fields
            .strip_suffix(',')
            .unwrap_or(fields)
            .split(',')
            .all(|field| {
                field.split_once(':').is_some_and(|(key, value)| {
                    identifier(key.trim()) && receiver_type(value.trim())
                })
            });
    }
    if let Some((factory, field)) = value.split_once("().") {
        return receiver_type(factory) && receiver_type(field);
    }
    let expr = value.strip_prefix("new ").unwrap_or(value);
    let Some((function, args)) = expr.strip_suffix(')').and_then(|v| v.split_once('(')) else {
        return false;
    };
    receiver_type(function)
        && (args.is_empty() || args.split(',').all(|arg| receiver_type(arg.trim())))
}

// The kernel serializes interface fields as "Type field" and object
// type literals as "field: Type". Keep the declaring module in both cases.
fn field_type<'a>(sig: &'a str, key: &str) -> Option<&'a str> {
    let (name, ty) = if let Some((name, ty)) = sig.split_once(':') {
        (name.trim(), ty.trim())
    } else {
        let (ty, name) = sig.rsplit_once(' ')?;
        (name, ty)
    };
    (name.strip_suffix('?').unwrap_or(name) == key)
        .then_some(ty)
        .and_then(nominal_owner)
}

enum Receiver<'a> {
    Direct(&'a str),
    Field { host: &'a str, key: &'a str },
}

// Only flat bindings are understood. A rename changes the local name,
// never the key looked up in the declared host. A defaulted binding or
// rest object cannot identify a single declared field.
fn pattern_key<'a>(fields: &'a str, receiver: &str) -> Option<Option<&'a str>> {
    let mut found = None;
    let mut parts = fields.trim().trim_end_matches(',').split(',').peekable();
    while let Some(part) = parts.next() {
        let part = part.trim();
        if let Some(rest) = part.strip_prefix("...") {
            if !identifier(rest.trim()) || rest.trim() == receiver || parts.peek().is_some() {
                return None;
            }
            continue;
        }
        let (binding, defaulted) = match part.split_once('=') {
            Some((binding, value)) if identifier(value.trim()) => (binding.trim(), true),
            Some(_) => return None,
            None => (part, false),
        };
        let (key, name) = binding.split_once(':').unwrap_or((binding, binding));
        if !identifier(key.trim()) || !identifier(name.trim()) {
            return None;
        }
        if name.trim() == receiver {
            if defaulted || found.is_some() {
                return None;
            }
            found = Some(key.trim());
        }
    }
    Some(found)
}

fn parameter_type<'a>(sig: &'a str, receiver: &str, usage: Annotation) -> Option<Option<&'a str>> {
    match binding(sig, receiver, usage)? {
        Some(Receiver::Field { .. }) => None,
        Some(Receiver::Direct(ty)) => Some(Some(ty)),
        None => Some(None),
    }
}

fn binding<'a>(sig: &'a str, receiver: &str, usage: Annotation) -> Option<Option<Receiver<'a>>> {
    let args = sig.strip_prefix('(')?;
    let mut stack = Vec::new();
    let mut start = 0;
    let mut bound = None;
    let mut default_at = None;
    let mut pattern_end: Option<usize> = None;
    let mut chars = args.char_indices();
    while let Some((i, c)) = chars.next() {
        match c {
            '(' => stack.push(')'),
            '[' => stack.push(']'),
            '{' => stack.push('}'),
            '<' => stack.push('>'),
            ',' | ')' if stack.is_empty() => {
                // Defaults must have unambiguous boundaries. Only use
                // explicit annotations, not the initializer, for dispatch.
                let end = if let Some(at) = default_at.take() {
                    let value = args[at + 1..i].trim();
                    if !unrelated_default(value) {
                        return None;
                    }
                    at
                } else {
                    i
                };
                let param = args[start..end].trim();
                if !param.is_empty() {
                    if let Some(pattern) = param.strip_prefix('{') {
                        let end_of_fields = pattern_end
                            .take()?
                            .checked_sub(args[start..end].find('{')? + start + 1)?;
                        let (fields, suffix) = pattern.split_at_checked(end_of_fields)?;
                        let suffix = suffix.strip_prefix('}')?;
                        // Nested bindings cannot identify one field of a
                        // nominal host. They can rule out a shadow if no
                        // token in a simple, balanced pattern names it.
                        let key = if fields.contains('{') {
                            if !fields.chars().all(|c| {
                                c.is_ascii_alphanumeric()
                                    || c.is_whitespace()
                                    || matches!(c, '_' | '$' | ',' | ':' | '{' | '}')
                            }) || fields
                                .split(|c: char| {
                                    !c.is_ascii_alphanumeric() && !matches!(c, '_' | '$')
                                })
                                .any(|part| part == receiver)
                            {
                                return None;
                            }
                            None
                        } else {
                            pattern_key(fields, receiver)?
                        };
                        if let Some(key) = key {
                            if !matches!(usage, Annotation::Parameter)
                                || bound.is_some()
                                || end != i
                            {
                                return None;
                            }
                            let host = nominal_owner(suffix.trim().strip_prefix(':')?)?;
                            if !identifier(host) {
                                return None;
                            }
                            bound = Some(Receiver::Field { host, key });
                        }
                        if c == ')' {
                            return Some(bound);
                        }
                        start = i + 1;
                        continue;
                    }
                    let (key, ty) = param.split_once(':').unwrap_or((param, ""));
                    let mut parts = key.split_whitespace();
                    let key = parts.next_back()?.trim_end_matches('?');
                    let rest = key.strip_prefix("...");
                    let key = rest.unwrap_or(key);
                    let mut property = false;
                    for modifier in parts {
                        if !matches!(
                            modifier,
                            "private" | "public" | "protected" | "readonly" | "override"
                        ) {
                            return None;
                        }
                        property = true;
                    }
                    if !identifier(key) {
                        return None;
                    }
                    if key == receiver {
                        let null_default = end != i
                            && matches!(args[end + 1..i].trim(), "null" | "undefined")
                            && ty.split('|').any(|v| v.trim() == args[end + 1..i].trim());
                        let annotated_default =
                            end != i && matches!(usage, Annotation::Parameter) && {
                                let expr = args[end + 1..i].trim();
                                expr.strip_prefix("this.").is_some_and(identifier)
                                    || nested_constructor(expr) == Some(ty.trim())
                                    || expr
                                        .strip_prefix("new ")
                                        .and_then(|v| v.strip_suffix("()"))
                                        .is_some_and(|class| {
                                            identifier(class) && class == ty.trim()
                                        })
                            };
                        if rest.is_some() || (end != i && !null_default && !annotated_default) {
                            return None;
                        }
                        if matches!(usage, Annotation::Property) && !property {
                            return None;
                        }
                        let ty = match usage {
                            Annotation::Constructor => ty.trim().strip_prefix("typeof ")?.trim(),
                            _ => nominal_owner(ty)?,
                        };
                        if bound.is_some()
                            || !receiver_type(ty)
                            || (matches!(usage, Annotation::Constructor) && !identifier(ty))
                        {
                            return None;
                        }
                        bound = Some(Receiver::Direct(ty));
                    }
                }
                if c == ')' {
                    return Some(bound);
                }
                start = i + 1;
            }
            '=' if args[i..].starts_with("=>") => {}
            '=' if stack == ['}'] && args[start..i].trim_start().starts_with('{') => {}
            '=' if stack.is_empty() && default_at.is_none() => default_at = Some(i),
            '>' if args[..i].ends_with('=') => {}
            ')' | ']' | '}' | '>' => {
                if stack.pop() != Some(c) {
                    return None;
                }
                if c == '}'
                    && stack.is_empty()
                    && pattern_end.is_none()
                    && args[start..i].trim_start().starts_with('{')
                {
                    pattern_end = Some(i);
                }
            }
            // Comments inside a nested type may contain delimiters.
            // Leave their bytes in the annotation so they cannot join names.
            '/' if !stack.is_empty() && args[i..].starts_with("/*") => {
                let end = i + 2 + args[i + 2..].find("*/")? + 2;
                chars.find(|(pos, _)| *pos == end - 1)?;
            }
            // Skip leading comments only. Never splice pieces of
            // an identifier or annotation across a comment.
            '/' if args[i..].starts_with("//") && args[start..i].trim().is_empty() => {
                start = chars.find(|(_, ch)| *ch == '\n')?.0 + 1;
            }
            '/' if args[i..].starts_with("/*") && args[start..i].trim().is_empty() => {
                let end = i + 2 + args[i + 2..].find("*/")? + 2;
                chars.find(|(pos, _)| *pos == end - 1)?;
                start = end;
            }
            // Literal types, e.g. Pick<Props, "key">, can contain commas
            // and delimiters that do not end a parameter.
            '\'' | '"' if default_at.is_some() || args[start..i].contains(':') => loop {
                match chars.next()?.1 {
                    '\\' => {
                        chars.next()?;
                    }
                    '\n' | '\r' => return None,
                    ch if ch == c => break,
                    _ => {}
                }
            },
            '=' | '/' | '\'' | '"' | '`' => return None,
            _ => {}
        }
    }
    None
}

// A namespace in a type position does not introduce a parameter.
// Keep the conservative block if the signature cannot be parsed.
pub(super) fn may_shadow(sig: &str, alias: &str) -> bool {
    sig.split(|c: char| !c.is_alphanumeric() && c != '_' && c != '$')
        .any(|word| word == alias)
        && !matches!(
            parameter_type(sig, alias, Annotation::Parameter),
            Some(None)
        )
}

// A direct new-expression is stronger evidence than a matching name.
// Resolve constructors through runtime imports, never type-only imports.
// Keep only one unambiguous class per variable or field.
fn constructors(db: &Connection) -> Res<()> {
    db.execute_batch(
        "
    CREATE TEMP TABLE IF NOT EXISTS constructions(id TEXT PRIMARY KEY, target TEXT, class TEXT);
    DELETE FROM temp.constructions;
    WITH init AS MATERIALIZED (
        SELECT path,src,name FROM refs WHERE kind='direct_new'
    ), candidates AS (
        SELECT src,path,name FROM init
        UNION ALL
        SELECT i.src,b.target,b.name FROM init i CROSS JOIN bindings b INDEXED BY bind_path
          ON b.path=i.path AND b.alias=i.name
    ) INSERT INTO temp.constructions
      SELECT c.src,min(s.path),min(s.q) FROM candidates c CROSS JOIN symbols s INDEXED BY sym_q
        ON s.path=c.path AND s.q=c.name AND s.kind='class'
      GROUP BY c.src HAVING count(*)=1;",
    )?;
    Ok(())
}

fn receivers(db: &Connection, mut types: modules::QualifiedTypes) -> Res<()> {
    constructors(db)?;
    let mut stmt = db.prepare(
        "SELECT r.path,r.src,r.name,r.line,a.sig,coalesce(o.q,a.q),coalesce(o.kind,a.kind),r.kind,st.id IS NOT NULL FROM refs r
         JOIN files f ON f.path=r.path JOIN symbols a ON a.id=r.src
         LEFT JOIN temp.arrow_owner ar ON ar.src=r.src LEFT JOIN symbols o ON o.id=ar.method
         LEFT JOIN static_members st ON st.id=coalesce(o.id,a.id)
         WHERE f.lang IN ('typescript','tsx') AND r.kind IN ('calls','callback_calls') AND r.name LIKE '%.%'",
    )?;
    let mut rows = stmt.query([])?;
    let mut field = db.prepare_cached(
        "SELECT min(s.sig),min(c.class),min(c.target) FROM symbols s
          LEFT JOIN temp.constructions c ON c.id=s.id
          WHERE s.path=? AND s.q=? AND s.kind='property' HAVING count(*)=1",
    )?;
    // A method's displayed signature cannot distinguish a getter from
    // an ordinary method. Require the accessor token and an explicit
    // return annotation. Skip groups with competing member declarations.
    let getters = db
        .prepare(
            "SELECT r.src,r.name FROM refs r CROSS JOIN symbols s ON s.id=r.src
         WHERE r.kind='getter_result' AND s.kind='method'
           AND NOT EXISTS (SELECT 1 FROM symbols m INDEXED BY sym_q
             WHERE m.path=s.path AND m.q=s.q AND m.id<>s.id)",
        )?
        .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?
        .collect::<Result<std::collections::HashMap<String, String>, _>>()?;
    let mut ctor = db.prepare_cached(
        "WITH bases(file,owner,depth) AS (
           SELECT ?1,?2,0 UNION ALL SELECT base_path,base,depth FROM temp.ancestry WHERE path=?1 AND owner=?2
         ) SELECT b.file,s.sig,s.kind,s.id,s.name FROM bases b CROSS JOIN symbols s INDEXED BY sym_q
           ON s.path=b.file AND s.q IN (b.owner||'::constructor',b.owner||'::'||?3)
           WHERE s.kind IN ('property','method') ORDER BY b.depth,s.kind='method',s.start",
    )?;
    // Constructors require a value, not just a type-only alias. An already
    // resolved field uses its defining module and never rebinds the name.
    let mut constructed = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?4,?5 UNION SELECT target,name FROM bindings WHERE ?8 AND path=?4 AND alias=?5
         ), owners AS MATERIALIZED (
           SELECT s.path,s.q FROM candidates b CROSS JOIN symbols s INDEXED BY sym_q
            ON s.path=b.path AND s.q=b.name AND s.kind='class'
         ), targets(id) AS (
           SELECT m.id FROM owners o CROSS JOIN symbols m INDEXED BY sym_q
            ON m.path=o.path AND m.q=o.q||'::'||?6 AND m.kind='method'
           WHERE NOT EXISTS (SELECT 1 FROM static_members WHERE id=m.id)
           UNION ALL
           SELECT i.target FROM owners o CROSS JOIN temp.inherited i
            ON i.path=o.path AND i.owner=o.q AND i.name=?6 AND i.is_static=0
           WHERE NOT EXISTS (SELECT 1 FROM symbols x WHERE x.path=o.path AND x.q=o.q||'::'||?6)
         ) INSERT INTO edges SELECT ?1,?2,min(id),?7,?3,1 FROM targets
           HAVING count(*)=1 AND (SELECT count(*) FROM owners)=1",
    )?;
    // A structural field is declared in the host's module. Its type
    // must resolve in that module too, not the caller's import scope.
    // The host and the property's type can live in different modules.
    // Index the sparse syntax witnesses once, not once per chain.
    db.execute_batch(
        "CREATE TEMP TABLE IF NOT EXISTS instance_fields(src TEXT,field TEXT,ty TEXT);
         CREATE INDEX IF NOT EXISTS temp.fields_by_owner ON instance_fields(src,field);
         DELETE FROM temp.instance_fields;
         INSERT INTO temp.instance_fields
           SELECT src,substr(name,1,instr(name,' ')-1) AS field,substr(name,instr(name,' ')+1) AS ty
           FROM refs WHERE kind='instance_field';",
    )?;
    let mut chain = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?1,?2 UNION SELECT target,name FROM temp.type_bindings WHERE path=?1 AND alias=?2
         ), owners AS MATERIALIZED (
           SELECT t.id,t.q,t.path,t.kind FROM candidates b CROSS JOIN symbols t INDEXED BY sym_q
           ON t.path=b.path AND t.q=b.name AND t.kind IN ('type_alias','interface','class')
         ) SELECT min(o.path),min(f.ty) FROM owners o CROSS JOIN temp.instance_fields f
           ON f.src=o.id AND f.field=?3 WHERE o.kind='class' AND (SELECT count(*) FROM owners)=1
           HAVING count(*)=1",
    )?;
    let mut structural = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?1,?2 UNION SELECT target,name FROM temp.type_bindings WHERE path=?1 AND alias=?2
         ), owners AS MATERIALIZED (
           SELECT t.q,t.path FROM candidates b CROSS JOIN symbols t INDEXED BY sym_q
           ON t.path=b.path AND t.q=b.name AND t.kind IN ('type_alias','interface')
         ) SELECT min(o.path),min(p.sig) FROM owners o CROSS JOIN symbols p INDEXED BY sym_q
           ON p.path=o.path AND p.q=o.q||'::'||?3 AND p.kind='property'
           WHERE (SELECT count(*) FROM owners)=1 HAVING count(*)=1",
    )?;
    // A type projection Owner["member"] is not a runtime import.
    // Follow the field's own constructor, using value bindings only there.
    let mut projected = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?1,?2 UNION SELECT target,name FROM temp.type_bindings WHERE path=?1 AND alias=?2
         ), owners AS MATERIALIZED (
           SELECT t.q,t.path,t.kind FROM candidates b CROSS JOIN symbols t INDEXED BY sym_q
           ON t.path=b.path AND t.q=b.name AND t.kind IN ('type_alias','interface','class')
         ) SELECT min(c.target),min(c.class) FROM owners o CROSS JOIN symbols p INDEXED BY sym_q
           ON p.path=o.path AND p.q=o.q||'::'||?3
           LEFT JOIN temp.constructions c ON c.id=p.id AND p.kind='property'
           WHERE o.kind='class' AND (SELECT count(*) FROM owners)=1
           HAVING count(*)=1 AND count(c.id)=1",
    )?;
    let mut direct = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?3,?1 UNION SELECT target,name FROM temp.type_bindings WHERE NOT ?4 AND path=?3 AND alias=?1
         ), owners AS MATERIALIZED (
           SELECT t.q,t.path FROM candidates b CROSS JOIN symbols t INDEXED BY sym_q ON t.path=b.path AND t.q=b.name
           WHERE t.kind IN ('class','interface') AND (NOT ?4 OR t.exported=1)
         ) SELECT min(m.id)
           FROM owners o CROSS JOIN symbols m INDEXED BY sym_q ON m.path=o.path AND m.q=o.q||'::'||?2 AND m.kind='method'
           WHERE (SELECT count(*) FROM owners)=1 AND NOT EXISTS (SELECT 1 FROM static_members WHERE id=m.id)
           HAVING count(*)=1",
    )?;
    let mut inherited = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?3,?1 UNION SELECT target,name FROM temp.type_bindings WHERE NOT ?4 AND path=?3 AND alias=?1
         ), owners AS MATERIALIZED (
           SELECT t.q,t.path FROM candidates b CROSS JOIN symbols t INDEXED BY sym_q ON t.path=b.path AND t.q=b.name
           WHERE t.kind IN ('class','interface') AND (NOT ?4 OR t.exported=1)
         ) SELECT i.target FROM owners o
           CROSS JOIN temp.inherited i ON i.path=o.path AND i.owner=o.q AND i.name=?2 AND i.is_static=0
           WHERE (SELECT count(*) FROM owners)=1
           AND NOT EXISTS (SELECT 1 FROM symbols x WHERE x.path=o.path AND x.q=o.q||'::'||?2)",
    )?;
    // A type, member, declaring module and export rule determine the
    // target for this transaction only. Keep the *site* out of the cache.
    use rusqlite::OptionalExtension;
    let mut destinations = std::collections::HashMap::new();
    let mut write = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,?)")?;
    // An imported singleton may own a constructed service. Match
    // both actual initializers before following a method on that field.
    let mut singleton=db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(m.id),?7,?3,1
         FROM bindings b CROSS JOIN symbols holder INDEXED BY sym_q
          ON holder.path=b.target AND holder.q=b.name AND holder.kind='constant' AND holder.exported=1
         CROSS JOIN temp.constructions owner ON owner.id=holder.id
         CROSS JOIN symbols prop INDEXED BY sym_q
          ON prop.path=owner.target AND prop.q=owner.class||'::'||?5 AND prop.kind='property'
         CROSS JOIN temp.constructions field ON field.id=prop.id
         CROSS JOIN symbols m INDEXED BY sym_q
          ON m.path=field.target AND m.q=field.class||'::'||?6 AND m.kind='method'
         WHERE b.path=?1 AND b.alias=?4
          AND NOT EXISTS (SELECT 1 FROM static_members WHERE id=m.id)
          AND NOT EXISTS (SELECT 1 FROM symbols x WHERE x.path=?1 AND x.name=?4
                          AND x.kind IN ('variable','constant','function','class'))
         HAVING count(*)=1",
    )?;
    // Accept a nullable service fallback only if both alternatives reach
    // the same method declaration. An override or unresolved parent blocks it.
    let mut fallback = db.prepare_cached(
        "WITH
        preferred AS MATERIALIZED (
           SELECT r.name FROM symbols s INDEXED BY sym_q JOIN refs r ON r.src=s.id AND r.path=s.path
            WHERE s.path=?1 AND s.q=?4 AND s.kind IN ('constant','variable') AND r.kind='nullable_type'
        ),
        alternatives(path,name) AS (
           SELECT ?1,name FROM preferred UNION
           SELECT b.target,b.name FROM preferred p JOIN temp.type_bindings b ON b.path=?1 AND b.alias=p.name
        ),
        child AS MATERIALIZED (
           SELECT s.id,s.path,s.q FROM alternatives a CROSS JOIN symbols s INDEXED BY sym_q
            ON s.path=a.path AND s.q=a.name AND s.kind='class'
        ),
        parent(path,name) AS (
           SELECT c.path,r.name FROM child c JOIN refs r ON r.path=c.path AND r.src=c.id AND r.kind='extends'
        ),
        bases(path,name) AS (
           SELECT path,name FROM parent UNION
           SELECT b.target,b.name FROM parent p JOIN bindings b ON b.path=p.path AND b.alias=p.name
        ),
        fallback AS MATERIALIZED (
           SELECT f.target,f.class FROM symbols s INDEXED BY sym_q JOIN temp.constructions f ON f.id=s.id
            WHERE s.path=?1 AND s.q=?5 AND s.kind='constant'
        )
        INSERT INTO edges SELECT ?1,?2,min(m.id),?7,?3,1
          FROM fallback f CROSS JOIN child c CROSS JOIN symbols m INDEXED BY sym_q
          ON m.path=f.target AND m.q=f.class||'::'||?6 AND m.kind='method'
          WHERE (SELECT count(*) FROM preferred)=1 AND (SELECT count(*) FROM child)=1
            AND (SELECT count(*) FROM fallback)=1
            AND NOT EXISTS (SELECT 1 FROM static_members WHERE id=m.id)
            AND ((c.path=f.target AND c.q=f.class) OR (
                (SELECT count(*) FROM parent)=1
                AND EXISTS (SELECT 1 FROM bases WHERE path=f.target AND name=f.class)
                AND NOT EXISTS (SELECT 1 FROM symbols x WHERE x.path=c.path AND x.q=c.q||'::'||?6)
            ))
          HAVING count(*)=1",
    )?;
    // Most dotted calls have no local construction or static member
    // anywhere in the graph. Use only necessary conditions as filters;
    // a name hit must still pass the original module and ambiguity checks.
    let mut constructed_names = HashSet::<String>::new();
    let mut has_exported_instance = false;
    {
        let mut constants = db.prepare(
            "SELECT s.q, s.exported IS 1 FROM temp.constructions c CROSS JOIN symbols s ON s.id=c.id
             WHERE s.kind='constant'",
        )?;
        let mut rows = constants.query([])?;
        while let Some(row) = rows.next()? {
            constructed_names.insert(row.get(0)?);
            has_exported_instance |= row.get::<_, bool>(1)?;
        }
    }
    let mut imports = std::collections::HashMap::<
        String,
        std::collections::HashMap<String, (String, String)>,
    >::new();
    // Follow only exported, directly constructed constants through value
    // bindings. The class lives in the defining module, not the caller.
    // The join requires an exported constant in this transaction's
    // constructions. If none exists, do not visit any import bindings.
    // Local constants above remain eligible even without an export.
    if has_exported_instance {
        let mut imported = db.prepare(
        "SELECT b.path,b.alias,min(c.target),min(c.class)
         FROM bindings b CROSS JOIN symbols s INDEXED BY sym_q
          ON s.path=b.target AND s.q=b.name AND s.kind='constant' AND s.exported=1
         CROSS JOIN temp.constructions c ON c.id=s.id
         WHERE NOT EXISTS (SELECT 1 FROM symbols x INDEXED BY sym_q
           WHERE x.path=b.path AND x.q=b.alias AND x.kind IN ('constant','variable','function','class'))
         AND (SELECT count(*) FROM bindings t WHERE t.path=b.path AND t.alias=b.alias)=1
         GROUP BY b.path,b.alias HAVING count(*)=1"
    )?;
        let mut imported_rows = imported.query([])?;
        while let Some(row) = imported_rows.next()? {
            imports
                .entry(row.get(0)?)
                .or_default()
                .insert(row.get(1)?, (row.get(2)?, row.get(3)?));
        }
    }
    let mut static_names = HashSet::new();
    let mut statics =
        db.prepare("SELECT s.q FROM static_members m CROSS JOIN symbols s ON s.id=m.id")?;
    let mut names = statics.query([])?;
    while let Some(row) = names.next()? {
        if let Some((_, name)) = row.get_ref(0)?.as_str()?.rsplit_once("::") {
            static_names.insert(name.to_owned());
        }
    }
    let mut constant = db.prepare_cached(
        "SELECT min(c.target),min(c.class) FROM symbols s INDEXED BY sym_q
          JOIN temp.constructions c ON c.id=s.id
          WHERE s.path=? AND s.q=? AND s.kind='constant' HAVING count(*)=1",
    )?;
    let mut static_call = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?1,?4 UNION SELECT target,name FROM bindings WHERE path=?1 AND alias=?4
         ) INSERT INTO edges SELECT ?1,?2,min(m.id),?6,?3,1
           FROM candidates b CROSS JOIN symbols m INDEXED BY sym_q
           ON m.path=b.path AND m.q=b.name||'::'||?5
           CROSS JOIN static_members st ON st.id=m.id
           WHERE EXISTS (SELECT 1 FROM symbols t WHERE t.path=b.path AND t.q=b.name AND t.kind='class')
           AND NOT EXISTS (SELECT 1 FROM symbols x WHERE x.path=?1 AND x.name=?4 AND x.kind IN ('variable','constant','function'))
           HAVING count(*)=1",
    )?;
    while let Some(row) = rows.next()? {
        let name = row.get_ref(2)?.as_str()?;
        let Some((receiver, method)) = name.rsplit_once('.') else {
            continue;
        };
        if !identifier(method) {
            continue;
        }
        let path = row.get_ref(0)?.as_str()?;
        let sig = row.get_ref(4)?.as_str()?;
        let property: String;
        let module: String;
        let mut scope = path;
        if let Some((left, right)) = receiver
            .strip_prefix("<fallback ")
            .and_then(|v| v.strip_suffix('>'))
            .and_then(|v| v.split_once(' '))
        {
            if [left, right].iter().all(|v| {
                identifier(v) && matches!(parameter_type(sig, v, Annotation::Parameter), Some(None))
            }) {
                fallback.execute(params![
                    path,
                    row.get_ref(1)?.as_str()?,
                    row.get::<_, i64>(3)?,
                    left,
                    right,
                    method,
                    row.get_ref(7)?.as_str()?
                ])?;
            }
            continue;
        }
        let mut instance = |target: &str, class: &str, imports: bool| -> Res<()> {
            constructed.execute(params![
                path,
                row.get_ref(1)?.as_str()?,
                row.get::<_, i64>(3)?,
                target,
                class,
                method,
                row.get_ref(7)?.as_str()?,
                imports
            ])?;
            Ok(())
        };
        // A captured initializer was checked in its own lexical scope.
        // Look up a runtime class there, never in the callee's parameters.
        if let Some(class) = receiver
            .strip_prefix("<captured new ")
            .and_then(|v| v.strip_suffix('>'))
            .filter(|v| identifier(v))
        {
            instance(path, class, true)?;
            continue;
        }
        let ty = if let Some((outer, inner)) = receiver
            .strip_prefix("this.")
            .and_then(|v| v.split_once('.'))
        {
            // Each class must own exactly one declared instance field.
            // Resolve aliases in the declaring module at each step.
            if !identifier(outer)
                || !identifier(inner)
                || row.get_ref(6)?.as_str()? != "method"
                || row.get::<_, bool>(8)?
            {
                continue;
            }
            let Some((owner, _)) = row.get_ref(5)?.as_str()?.rsplit_once("::") else {
                continue;
            };
            let mut first = chain.query(params![path, owner, outer])?;
            let Some(hit) = first.next()? else { continue };
            let file: String = hit.get(0)?;
            let annotation: String = hit.get(1)?;
            let Some(host) = nominal_owner(&annotation).filter(|v| identifier(v)) else {
                continue;
            };
            drop(first);
            let mut next = chain.query(params![file, host, inner])?;
            let Some(hit) = next.next()? else { continue };
            module = hit.get(0)?;
            property = hit.get(1)?;
            scope = &module;
            let Some(ty) = nominal_owner(&property) else {
                continue;
            };
            ty
        } else if let Some((annotation, key)) = receiver
            .strip_prefix("<host ")
            .and_then(|v| v.rsplit_once(">."))
        {
            let Some(host) = nominal_owner(annotation).filter(|v| identifier(v)) else {
                continue;
            };
            if !identifier(key) {
                continue;
            }
            let mut props = chain.query(params![path, host, key])?;
            if let Some(hit) = props.next()? {
                module = hit.get(0)?;
                property = hit.get(1)?;
                scope = &module;
                let Some(ty) = nominal_owner(&property) else {
                    continue;
                };
                ty
            } else {
                let mut props = structural.query(params![path, host, key])?;
                let Some(hit) = props.next()? else { continue };
                module = hit.get(0)?;
                property = hit.get(1)?;
                scope = &module;
                let Some(ty) = field_type(&property, key) else {
                    continue;
                };
                ty
            }
        } else if let Some(owner) = receiver
            .strip_prefix("<scoped ")
            .and_then(|v| v.strip_suffix('>'))
        {
            // Already anchored to a local namespace by the annotation AST.
            // A qualified symbol key cannot be a source import alias.
            if !owner
                .split_once("::")
                .is_some_and(|(ns, name)| identifier(ns) && identifier(name))
            {
                continue;
            }
            owner
        } else if let Some(annotation) = receiver
            .strip_prefix("<declared ")
            .or_else(|| receiver.strip_prefix("<asserted "))
            .or_else(|| receiver.strip_prefix("<inline "))
            .and_then(|r| r.strip_suffix('>'))
        {
            let Some(ty) = nominal_owner(annotation) else {
                continue;
            };
            ty
        } else if let Some(class) = receiver
            .strip_prefix("new ")
            .and_then(|v| v.strip_suffix("()"))
            .filter(|v| identifier(v))
        {
            match parameter_type(sig, class, Annotation::Constructor) {
                Some(None) => {
                    instance(path, class, true)?;
                    continue;
                }
                Some(Some(injected)) => injected,
                None => continue,
            }
        } else if let Some(key) = receiver.strip_prefix("this.").or_else(|| {
            receiver
                .strip_prefix("<field ")
                .and_then(|v| v.strip_suffix('>'))
        }) {
            if !identifier(key) || row.get_ref(6)?.as_str()? != "method" || row.get::<_, bool>(8)? {
                continue;
            }
            let q = row.get_ref(5)?.as_str()?;
            let Some((owner, _)) = q.rsplit_once("::") else {
                continue;
            };
            let mut props = field.query(params![path, format!("{owner}::{key}")])?;
            if let Some(hit) = props.next()? {
                if let Some(class) = hit.get::<_, Option<String>>(1)? {
                    instance(&hit.get::<_, String>(2)?, &class, false)?;
                    continue;
                }
                property = hit.get(0)?;
                let Some(ty) = field_type(&property, key) else {
                    continue;
                };
                ty
            } else {
                let mut methods = ctor.query(params![path, owner, key])?;
                let mut found = None;
                while let Some(hit) = methods.next()? {
                    let sig = hit.get_ref(1)?.as_str()?;
                    if hit.get_ref(2)?.as_str()? == "property" {
                        if let Some(ty) = field_type(sig, key) {
                            found = Some((hit.get::<_, String>(0)?, ty.to_owned()));
                        }
                        break;
                    }
                    if hit.get_ref(4)?.as_str()? != "constructor" {
                        // Never fall through a nearer method to a base getter.
                        if let Some(ty) = getters
                            .get(hit.get_ref(3)?.as_str()?)
                            .and_then(|v| nominal_owner(v))
                        {
                            found = Some((hit.get::<_, String>(0)?, ty.to_owned()));
                        }
                        break;
                    }
                    if let Some(Some(ty)) = parameter_type(sig, key, Annotation::Property) {
                        found = Some((hit.get::<_, String>(0)?, ty.to_owned()));
                        break;
                    }
                    // Ordinary constructor parameters do not shadow a field.
                    if sig.split(',').any(|p| {
                        p.split(':').next().is_some_and(|k| {
                            k.split_whitespace().any(|w| {
                                matches!(
                                    w.trim_start_matches('('),
                                    "private" | "public" | "protected" | "readonly"
                                )
                            }) && k
                                .split_whitespace()
                                .last()
                                .is_some_and(|w| w.trim_end_matches('?') == key)
                        })
                    }) {
                        break;
                    }
                }
                let Some((file, ty)) = found else { continue };
                module = file;
                scope = &module;
                property = ty;
                &property
            }
        } else {
            let selected = if let Some((base, key)) = receiver.split_once('.') {
                if !identifier(base) || !identifier(key) {
                    continue;
                }
                let binding = binding(sig, base, Annotation::Parameter);
                if let Some(Some(Receiver::Field { host, key: outer })) = binding {
                    // Resolve each segment from its own declaration, not
                    // from a same-spelled type in the consumer's module.
                    let mut props = structural.query(params![path, host, outer])?;
                    let Some(hit) = props.next()? else { continue };
                    let file: String = hit.get(0)?;
                    let first: String = hit.get(1)?;
                    let Some(inner) = field_type(&first, outer).filter(|v| identifier(v)) else {
                        continue;
                    };
                    drop(props);
                    let mut props = structural.query(params![file, inner, key])?;
                    let Some(hit) = props.next()? else { continue };
                    let signature = hit.get_ref(1)?.as_str()?;
                    let Some((name, ty)) = signature.split_once(':') else {
                        continue;
                    };
                    if name.trim() != key {
                        continue;
                    }
                    let Some((owner, index)) = ty.trim().split_once('[') else {
                        continue;
                    };
                    let Some(index) = index.strip_suffix(']').map(str::trim) else {
                        continue;
                    };
                    let Some(member) = ['\'', '"']
                        .into_iter()
                        .find_map(|q| index.strip_prefix(q)?.strip_suffix(q))
                    else {
                        continue;
                    };
                    if !identifier(owner) || !identifier(member) {
                        continue;
                    }
                    let mut result =
                        projected.query(params![hit.get_ref(0)?.as_str()?, owner, member])?;
                    if let Some(target) = result.next()? {
                        instance(
                            target.get_ref(0)?.as_str()?,
                            target.get_ref(1)?.as_str()?,
                            false,
                        )?;
                    }
                    continue;
                }
                let Some(Some(Receiver::Direct(host))) = binding else {
                    if !sig
                        .split(|c: char| !c.is_alphanumeric() && c != '_' && c != '$')
                        .any(|word| word == base)
                    {
                        singleton.execute(params![
                            path,
                            row.get_ref(1)?.as_str()?,
                            row.get::<_, i64>(3)?,
                            base,
                            key,
                            method,
                            row.get_ref(7)?.as_str()?
                        ])?;
                    }
                    continue;
                };
                Some(Some(Receiver::Field { host, key }))
            } else {
                if receiver == "this" || !identifier(receiver) {
                    continue;
                }
                binding(sig, receiver, Annotation::Parameter)
            };
            match selected {
                Some(Some(Receiver::Direct(ty))) => ty,
                Some(Some(Receiver::Field { host, key })) => {
                    let mut props = structural.query(params![path, host, key])?;
                    let Some(hit) = props.next()? else { continue };
                    module = hit.get(0)?;
                    scope = &module;
                    property = hit.get(1)?;
                    let Some(ty) = field_type(&property, key) else {
                        continue;
                    };
                    ty
                }
                Some(None) => {
                    if let Some((module, class)) =
                        imports.get(path).and_then(|values| values.get(receiver))
                    {
                        instance(module, class, false)?;
                        continue;
                    }
                    if constructed_names.contains(receiver) {
                        let mut holders = constant.query(params![path, receiver])?;
                        if let Some(holder) = holders.next()? {
                            instance(
                                &holder.get::<_, String>(0)?,
                                &holder.get::<_, String>(1)?,
                                false,
                            )?;
                            continue;
                        }
                    }
                    if !static_names.contains(method) {
                        continue;
                    }
                    static_call.execute(params![
                        path,
                        row.get_ref(1)?.as_str()?,
                        row.get::<_, i64>(3)?,
                        receiver,
                        method,
                        row.get_ref(7)?.as_str()?
                    ])?;
                    continue;
                }
                None => continue,
            }
        };
        let qualified = ty.contains('.');
        let (scope, ty) = if qualified {
            let Some((file, name)) = types.lookup(scope, ty) else {
                continue;
            };
            (file.as_str(), name.as_str())
        } else {
            (scope, ty)
        };
        let source = row.get_ref(1)?.as_str()?;
        let line = row.get::<_, i64>(3)?;
        let relation = row.get_ref(7)?.as_str()?;
        if destinations.len() >= 1024 {
            destinations.clear();
        }
        let key = (
            scope.to_owned(),
            ty.to_owned(),
            method.to_owned(),
            qualified,
        );
        let target = match destinations.entry(key) {
            std::collections::hash_map::Entry::Occupied(e) => e.into_mut(),
            std::collections::hash_map::Entry::Vacant(e) => {
                let args = params![ty, method, scope, qualified];
                let hit: Option<String> = direct.query_row(args, |r| r.get(0)).optional()?;
                e.insert(match hit {
                    Some(_) => hit,
                    None => inherited.query_row(args, |r| r.get(0)).optional()?,
                })
            }
        };
        if let Some(dst) = target.as_deref() {
            // 0 extracted, 1 resolved, 2 framework, 3 resolved through
            // a projected inline parameter. Preserve the actual call kind.
            let provenance = if receiver.starts_with("<inline ") {
                3
            } else {
                1
            };
            write.execute(params![path, source, dst, relation, line, provenance])?;
        }
    }
    Ok(())
}

// A factory name alone is not evidence. Require one already-resolved
// direct call at the initializer, and a named concrete return type in the
// factory's own module. Do not follow untyped or competing union results.
fn factory_calls(db: &Connection, staged: bool) -> Res<()> {
    let mut stmt = db.prepare_cached(
        "SELECT r.path,r.src,r.name,r.line,r.kind,s.sig FROM refs r JOIN symbols s ON s.id=r.src
         WHERE r.kind IN ('calls','callback_calls') AND r.name GLOB '<factory *'",
    )?;
    let mut rows = stmt.query([])?;
    // The staged pass does not copy clean lexical rows. Look them up only
    // for the initializer in question. Keep duplicate calls: ambiguity must
    // still block inference, even if both edges have the same destination.
    let inputs = if staged {
        "SELECT dst,derived,kind FROM temp.edges WHERE src=?1 AND line=?2 AND kind IN ('calls','callback_calls')
           UNION ALL
         SELECT dst,derived,kind FROM main.edges WHERE src=?1 AND line=?2 AND derived=4
             AND kind IN ('calls','callback_calls') AND path NOT IN temp.lexical_dirty"
    } else {
        "SELECT dst,derived,kind FROM edges WHERE src=?1 AND line=?2 AND kind IN ('calls','callback_calls')"
    };
    let mut result = db.prepare_cached(&format!(
        "WITH candidates AS ({inputs})
         SELECT min(t.path),min(t.id),min(t.name),min(t.sig),count(*)
           FROM candidates e CROSS JOIN symbols t ON t.id=e.dst
           HAVING count(*)>1 OR (count(*)=1 AND min(t.kind) IN ('method','function'))"
    ))?;
    let mut local = db.prepare_cached(&format!(
        "WITH candidates AS ({inputs})
         SELECT min(t.path),min(t.id),min(t.name),min(t.sig)
           FROM candidates e CROSS JOIN symbols t ON t.id=e.dst
           WHERE e.derived=4 AND e.kind='calls'
           HAVING count(*)=1 AND min(t.kind)='function' AND min(t.path)=?3 AND min(t.q)=?4"
    ))?;
    // Signatures already retain the annotation. Only the exceptions
    // need separate records: generic bindings are absent from signatures.
    let mut generic = db.prepare_cached("SELECT src FROM refs WHERE kind='generic_result'")?;
    let excluded = generic
        .query_map([], |r| r.get::<_, String>(0))?
        .collect::<Result<HashSet<_>, _>>()?;
    let mut raw = db.prepare_cached(
        "SELECT name,kind FROM refs WHERE path=? AND src=? AND line=? AND kind IN ('calls','callback_calls')",
    )?;
    let mut member = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?1,?2 UNION SELECT target,name FROM temp.type_bindings WHERE path=?1 AND alias=?2
         ), owners AS MATERIALIZED (
           SELECT t.q,t.path FROM candidates b CROSS JOIN symbols t INDEXED BY sym_q
           ON t.path=b.path AND t.q=b.name AND t.kind='class'
         ) SELECT min(m.id) FROM owners o CROSS JOIN symbols m INDEXED BY sym_q
           ON m.path=o.path AND m.q=o.q||'::'||?3 AND m.kind='method'
           WHERE (SELECT count(*) FROM owners)=1
             AND NOT EXISTS (SELECT 1 FROM static_members WHERE id=m.id)
           HAVING count(*)=1",
    )?;
    let mut step_result = db.prepare_cached(
        "SELECT s.path,s.sig FROM symbols s WHERE s.id=? AND s.kind='method'
         AND NOT EXISTS (SELECT 1 FROM refs r INDEXED BY refs_path
           WHERE r.path=s.path AND r.src=s.id AND r.kind='getter_result')",
    )?;
    let mut payload = db.prepare_cached(
        "SELECT min(r.name) FROM refs r INDEXED BY refs_path
         WHERE r.path=?1 AND r.src=?2 AND r.kind='async_payload'
           AND NOT EXISTS (SELECT 1 FROM symbols WHERE path=?1 AND q='Promise')
           AND NOT EXISTS (SELECT 1 FROM temp.type_bindings WHERE path=?1 AND alias='Promise')
         HAVING count(*)=1",
    )?;
    // Await recursively assimilates thenables. Do not equate an
    // inherited or potentially thenable class with its awaited result.
    let mut plain_class = db.prepare_cached(
        "SELECT count(*)=1 FROM symbols m JOIN symbols t ON t.path=m.path AND t.kind='class'
         WHERE m.id=?1 AND m.q=t.q||'::'||m.name
           AND NOT EXISTS (SELECT 1 FROM refs r WHERE r.path=t.path AND r.src=t.id AND r.kind='extends')
           AND NOT EXISTS (SELECT 1 FROM symbols s WHERE s.path=t.path AND s.q=t.q||'::then')",
    )?;
    // Both possible values must have the same nominal type in the same
    // declaration module. Never borrow a field from a sibling or base class.
    let mut alternative = db.prepare_cached(
        "SELECT min(f.ty) FROM symbols caller CROSS JOIN symbols factory
          CROSS JOIN symbols host INDEXED BY sym_q
          CROSS JOIN temp.instance_fields f
          WHERE caller.id=?1 AND factory.id=?2 AND caller.path=factory.path
            AND host.path=caller.path AND host.kind='class' AND host.q=substr(caller.q,1,length(caller.q)-length(caller.name)-2)
            AND caller.q=host.q||'::'||caller.name AND factory.q=host.q||'::'||factory.name
            AND caller.kind='method' AND factory.kind='method'
            AND NOT EXISTS (SELECT 1 FROM static_members WHERE id IN (caller.id,factory.id))
            AND f.src=host.id AND f.field=?3 HAVING count(*)=1",
    )?;
    // Resolve the property type in the result owner's declaration module.
    // Only instance fields qualify, never a same-named constructor argument.
    let mut picked_field = db.prepare_cached(
        "WITH candidates(path,name) AS (
           SELECT ?1,?2 UNION SELECT target,name FROM temp.type_bindings WHERE path=?1 AND alias=?2
         ), owners AS MATERIALIZED (
           SELECT t.id,t.path,t.kind FROM candidates b CROSS JOIN symbols t INDEXED BY sym_q
           ON t.path=b.path AND t.q=b.name AND t.kind IN ('interface','class','type_alias')
         ) SELECT min(o.path),min(f.ty) FROM owners o CROSS JOIN temp.instance_fields f
           ON f.src=o.id AND f.field=?3 WHERE o.kind IN ('interface','class') AND (SELECT count(*) FROM owners)=1
           AND EXISTS (SELECT 1 FROM symbols caller CROSS JOIN symbols factory
             WHERE caller.id=?4 AND factory.id=?5 AND caller.path=?1
               AND caller.kind='method' AND factory.kind='method'
               AND substr(caller.q,1,length(caller.q)-length(caller.name))=
                   substr(factory.q,1,length(factory.q)-length(factory.name))
               AND NOT EXISTS (SELECT 1 FROM static_members WHERE id IN (caller.id,factory.id)))
           HAVING count(*)=1",
    )?;
    let mut intermediate = HashSet::new();
    // Stage results so an edge emitted here cannot become its own proof
    // or change another initializer's ambiguity in traversal order.
    let mut found = Vec::new();
    while let Some(row) = rows.next()? {
        let marker = row.get_ref(2)?.as_str()?;
        let Some((spec, method)) = marker
            .strip_prefix("<factory ")
            .and_then(|s| s.split_once(">."))
        else {
            continue;
        };
        let Some((line, name)) = spec.split_once(' ') else {
            continue;
        };
        let Ok(line) = line.parse::<usize>() else {
            continue;
        };
        let source = row.get_ref(1)?.as_str()?;
        let (origin, name) = match name.strip_prefix("capture ") {
            Some(pair) => {
                let Some((origin, name)) = pair.split_once(' ') else {
                    continue;
                };
                (origin, name)
            }
            None => (source, name),
        };
        let picked = name.strip_prefix("pick ").and_then(|v| v.split_once(' '));
        let name = picked.map_or(name, |(_, call)| call);
        let guarded = name
            .strip_prefix("guarded ")
            .and_then(|v| v.split_once(' '));
        let name = guarded.map_or(name, |(_, call)| call);
        let awaited = name.strip_prefix("await ");
        let name = awaited.unwrap_or(name);
        let chain = name.split_once("().");
        if awaited.is_some() && chain.is_some() {
            continue;
        }
        let (name, step) = match chain {
            Some((head, step)) if identifier(head) && identifier(step) && head != step => {
                (head, Some(step))
            }
            Some(_) => continue,
            None => (name, None),
        };
        let root = name.split('.').next().unwrap_or("");
        // Captured factory names were checked against the outer
        // parameters in the walker, not the inner caller's signature.
        if !identifier(method) || (origin == source && may_shadow(row.get_ref(5)?.as_str()?, root))
        {
            continue;
        }
        let mut hits = result.query(params![origin, line])?;
        let Some(hit) = hits.next()? else { continue };
        // A separate this.method() on the initializer line cannot be
        // the local free function call. Require distinct raw spellings,
        // exactly one direct lexical edge and a local declaration. Never
        // select by terminal name among imported aliases or callbacks.
        let mut local_hits;
        let hit = if hit.get::<_, usize>(4)? > 1 {
            if origin != source || !identifier(name) || step.is_some() {
                continue;
            }
            let path = row.get_ref(0)?.as_str()?;
            let mut calls = raw.query(params![path, origin, line])?;
            let mut exact = 0;
            let mut siblings = 0;
            while let Some(call) = calls.next()? {
                let callee = call.get_ref(0)?.as_str()?;
                if call.get_ref(1)?.as_str()? != "calls" {
                    exact = 0;
                    break;
                }
                if callee == name {
                    exact += 1;
                } else if callee
                    .strip_prefix("this.")
                    .is_some_and(|m| m != name && identifier(m))
                {
                    siblings += 1;
                } else {
                    exact = 0;
                    break;
                }
            }
            if exact != 1 || siblings == 0 {
                continue;
            }
            local_hits = local.query(params![origin, line, path, name])?;
            let Some(target) = local_hits.next()? else {
                continue;
            };
            target
        } else {
            hit
        };
        let terminal = hit.get_ref(2)?.as_str()?;
        if name.rsplit('.').next() != Some(terminal) {
            continue;
        }
        if excluded.contains(hit.get_ref(1)?.as_str()?) {
            continue;
        }
        let resolved;
        let ty = if awaited.is_some() {
            use rusqlite::OptionalExtension;
            let Some(value) = payload
                .query_row(
                    params![hit.get_ref(0)?.as_str()?, hit.get_ref(1)?.as_str()?],
                    |r| r.get::<_, String>(0),
                )
                .optional()?
            else {
                continue;
            };
            resolved = value;
            resolved.as_str()
        } else {
            let Some((_, ty)) = hit.get_ref(3)?.as_str()?.rsplit_once("):") else {
                continue;
            };
            match ty.trim().split_once('|') {
                Some((head, tail)) if matches!(tail.trim(), "null" | "undefined") => head.trim(),
                _ => ty.trim(),
            }
        };
        if !identifier(ty) {
            continue;
        }
        if let Some((key, _)) = guarded {
            use rusqlite::OptionalExtension;
            let other = alternative
                .query_row(params![source, hit.get_ref(1)?.as_str()?, key], |r| {
                    r.get::<_, String>(0)
                })
                .optional()?;
            if !identifier(key) || other.as_deref().and_then(nominal_owner) != Some(ty) {
                continue;
            }
        }
        let mut module = hit.get_ref(0)?.as_str()?;
        let mut ty = ty;
        let field;
        if let Some((key, _)) = picked {
            use rusqlite::OptionalExtension;
            let Some(found) = picked_field
                .query_row(
                    params![module, ty, key, origin, hit.get_ref(1)?.as_str()?],
                    |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?)),
                )
                .optional()?
            else {
                continue;
            };
            field = found;
            let Some(owner) = nominal_owner(&field.1).filter(|v| identifier(v)) else {
                continue;
            };
            module = &field.0;
            ty = owner;
        }
        let mut targets = member.query(params![module, ty, step.unwrap_or(method)])?;
        let Some(target) = targets.next()? else {
            continue;
        };
        let first = target.get::<_, String>(0)?;
        drop(targets);
        if awaited.is_some() && !plain_class.query_row([&first], |r| r.get::<_, bool>(0))? {
            continue;
        }
        // An edge alone cannot distinguish repeated or unresolved calls on
        // the initializer line. Require the raw receiver spelling as well.
        let path = row.get_ref(0)?.as_str()?;
        let mut candidates = raw.query(params![path, origin, line])?;
        let mut matched = false;
        let mut step_kind = None;
        let expected = step.map(|m| format!("{name}().{m}"));
        while let Some(call) = candidates.next()? {
            let raw_name = call.get_ref(0)?.as_str()?;
            if raw_name.rsplit('.').next() == Some(terminal) {
                if matched || raw_name != name {
                    matched = false;
                    break;
                }
                matched = true;
            }
            if Some(raw_name) == expected.as_deref() {
                if step_kind.is_some() {
                    matched = false;
                    break;
                }
                step_kind = Some(call.get::<_, String>(1)?);
            }
        }
        if !matched {
            continue;
        }
        let destination = if step.is_some() {
            let Some(kind) = step_kind else {
                continue;
            };
            // Repeated uses of the same const prove one initializer call.
            // Resolve its result in the method's own module, not the caller's.
            let mut rows = step_result.query([&first])?;
            let Some(decl) = rows.next()? else {
                continue;
            };
            if excluded.contains(&first) {
                continue;
            }
            let Some((_, ret)) = decl.get_ref(1)?.as_str()?.rsplit_once("):") else {
                continue;
            };
            let ret = ret.trim();
            if !identifier(ret) {
                continue;
            }
            if intermediate.insert((source.to_owned(), line, first.clone())) {
                found.push((path.to_owned(), source.to_owned(), first, kind, line));
            }
            let mut targets = member.query(params![decl.get_ref(0)?.as_str()?, ret, method])?;
            let Some(target) = targets.next()? else {
                continue;
            };
            target.get::<_, String>(0)?
        } else {
            first
        };
        found.push((
            path.to_owned(),
            source.to_owned(),
            destination,
            row.get::<_, String>(4)?,
            row.get::<_, usize>(3)?,
        ));
    }
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,1)")?;
    for (path, src, dst, kind, line) in found {
        insert.execute(params![path, src, dst, kind, line])?;
    }
    Ok(())
}

// Prefer namespace-relative references, then absolute paths. Never
// disambiguate by ID or fall through an ambiguous local declaration.
// Effect requirements are contracts, not concrete runtime calls. Only link
// operations inside a matched implementation and its declared interface.
fn blood_contracts(db: &Connection) -> Res<()> {
    db.execute_batch(
        "
        INSERT INTO edges
        WITH scopes AS MATERIALIZED (
            SELECT src,name FROM refs WHERE kind='blood_scope'
        ), requests AS (
            SELECT r.rowid k,r.path,r.src,r.kind,r.line,r.name,
                   CASE WHEN scope.name='' THEN r.name ELSE scope.name||'.'||r.name END local
            FROM refs r JOIN scopes scope ON scope.src=r.src
            WHERE r.kind IN ('calls','needs','fails','default_layer','provides','implements')
        ), candidates AS (
            SELECT r.k,r.path,r.src,r.kind,r.line,s.id,
                   CASE WHEN s.q=r.local THEN 0 ELSE 1 END priority
            FROM requests r
            JOIN symbols owner ON owner.id=r.src
            JOIN symbols s INDEXED BY sym_q ON s.q IN (r.local,r.name)
            JOIN files d ON d.path=s.path AND d.lang='blood'
            WHERE (s.q=r.local OR instr(r.name,'.')>0)
              AND (s.exported=1 OR s.path=r.path
                   OR (s.q=r.local AND instr(r.name,'.')=0)
                   OR (s.kind='function' AND EXISTS (
                      SELECT 1 FROM edges e JOIN symbols p ON p.id=e.src
                      WHERE e.dst=s.id AND e.kind='contains' AND p.kind='service' AND p.exported=1)))
              AND ((r.kind='calls' AND s.kind='function')
                OR (r.kind='needs' AND s.kind='service')
                OR (r.kind='fails' AND s.kind IN ('struct','enum','type_alias'))
                OR (r.kind IN ('provides','default_layer') AND s.kind='layer')
                OR (r.kind='implements' AND ((owner.kind='impl' AND s.kind='trait')
                   OR (owner.kind='layer' AND s.kind='service'))))
        ), ranked AS (
            SELECT *,min(priority) OVER (PARTITION BY k) preferred FROM candidates
        )
        SELECT path,src,min(id),kind,line,1 FROM ranked WHERE priority=preferred
        GROUP BY k HAVING count(*)=1;

        INSERT INTO edges
        SELECT m.path,m.id,min(op.id),'implements',m.start,1
        FROM edges pair
        JOIN edges child ON child.src=pair.src AND child.kind='contains'
        JOIN symbols m ON m.id=child.dst AND m.kind='function'
        JOIN edges member ON member.src=pair.dst AND member.kind='contains'
        JOIN symbols op ON op.id=member.dst AND op.kind='function' AND op.name=m.name
        JOIN files f ON f.path=m.path AND f.lang='blood'
        WHERE pair.kind='implements' AND pair.derived=1
        GROUP BY m.id HAVING count(DISTINCT op.id)=1;
    ",
    )?;
    Ok(())
}

// Only after leaf::eligible has proved nonlexical inputs unchanged.
// Rebind every importer and publish the dirty lexical calls atomically.
pub fn refresh_leaf(db: &Connection, paths: &[String], changed: &HashSet<String>) -> Res<()> {
    lexical_inputs(db, changed)?;
    let all = paths.iter().map(String::as_str).collect();
    modules::bind(db, &all, Some(paths), false)?;
    db.execute_batch(
        "INSERT INTO main.edges SELECT * FROM temp.before_edges WHERE derived IN (1,3);
        DELETE FROM main.edges WHERE derived=4 AND path IN temp.lexical_dirty;",
    )?;
    db.execute_batch(DIRTY_CALLS)?;
    db.execute_batch("DROP TABLE temp.lexical_dirty;")?;
    Ok(())
}

pub fn refresh(
    db: &Connection,
    paths: &[String],
    full: bool,
    changed: &HashSet<String>,
) -> Res<()> {
    // In this subset the only edge inputs are containment (explicitly
    // main.edges in ancestry) and current calls (factory inference).
    // If any non-resolver call could contribute, use the ordinary path.
    if full || paths.len() <= 32 || db.query_row(
        "SELECT EXISTS(SELECT 1 FROM files WHERE lang NOT IN ('typescript','tsx','javascript','jsx'))
          OR EXISTS(SELECT 1 FROM edges WHERE derived NOT IN (1,3,4) AND kind IN ('calls','callback_calls'))",
        [], |r|r.get::<_,bool>(0))? {
        return resolve(db, paths);
    }
    // Connection-local shadow. The caller owns a single write transaction;
    // a failure rolls back both the staging schema and published rows.
    db.execute_batch("CREATE TEMP TABLE edges AS SELECT * FROM main.edges WHERE 0;")?;
    lexical_inputs(db, changed)?;
    derive(db, paths, true)?;
    db.execute_batch("CREATE INDEX temp.staged_path ON edges(path);")?;
    publish(db, paths)?;
    db.execute_batch("DROP TABLE temp.edges; DROP TABLE temp.lexical_dirty;")?;
    Ok(())
}

// A lexical call depends on local declarations and on the exported
// candidates of its bound name. An edit can change the latter (including
// ambiguity) without changing the binding. Check the old bindings before
// modules::bind marks importers with added, removed or retargeted bindings.
fn lexical_inputs(db: &Connection, changed: &HashSet<String>) -> Res<()> {
    db.execute_batch("CREATE TEMP TABLE lexical_dirty(path TEXT PRIMARY KEY) WITHOUT ROWID;")?;
    let mut add = db.prepare("INSERT INTO temp.lexical_dirty VALUES(?)")?;
    for path in changed {
        add.execute([path])?;
    }
    db.execute_batch(
        "CREATE TEMP TABLE affected_alias(path TEXT,alias TEXT,PRIMARY KEY(path,alias)) WITHOUT ROWID;
         INSERT OR IGNORE INTO temp.affected_alias
           SELECT path,alias FROM bindings WHERE target IN temp.lexical_dirty;
         INSERT OR IGNORE INTO temp.lexical_dirty
           SELECT r.path FROM refs r CROSS JOIN temp.affected_alias b
           ON b.path=r.path AND b.alias=r.name WHERE r.kind IN ('calls','callback_calls');
         DROP TABLE temp.affected_alias;",
    )?;
    Ok(())
}

fn publish(db: &Connection, paths: &[String]) -> Res<()> {
    // EXCEPT alone would discard multiplicities. Compare ordered tuples
    // one at a time; stop on the first difference, including an extra row.
    // Publish exactly the evidence classes staged for each path. A changed
    // receiver or factory on a lexical-clean path must not erase its calls.
    let replaced = "path=?1 AND (derived IN (1,3) OR (derived=4 AND ?1 IN temp.lexical_dirty))";
    let mut old = db.prepare(&format!(
        "SELECT src,dst,kind,line,derived FROM main.edges WHERE {replaced} ORDER BY 1,2,3,4,5"
    ))?;
    let mut new = db.prepare(
        "SELECT src,dst,kind,line,derived FROM temp.edges WHERE path=? ORDER BY 1,2,3,4,5",
    )?;
    let mut erase = db.prepare(&format!("DELETE FROM main.edges WHERE {replaced}"))?;
    let mut insert = db.prepare("INSERT INTO main.edges SELECT * FROM temp.edges WHERE path=?")?;
    for path in paths {
        if !same_rows(old.query([path])?, new.query([path])?)? {
            erase.execute([path])?;
            insert.execute([path])?;
        }
    }
    Ok(())
}

pub(super) fn same_rows(mut old: rusqlite::Rows<'_>, mut new: rusqlite::Rows<'_>) -> Res<bool> {
    loop {
        match (old.next()?, new.next()?) {
            (None, None) => return Ok(true),
            (Some(l), Some(r)) => {
                let width = l.as_ref().column_count();
                if width != r.as_ref().column_count() {
                    return Ok(false);
                }
                for i in 0..width {
                    if l.get_ref(i)? != r.get_ref(i)? {
                        return Ok(false);
                    }
                }
            }
            _ => return Ok(false),
        }
    }
}

pub fn resolve(db: &Connection, paths: &[String]) -> Res<()> {
    db.execute_batch("DELETE FROM edges WHERE derived IN (1,3,4);")?;
    derive(db, paths, false)
}

fn derive(db: &Connection, paths: &[String], staged: bool) -> Res<()> {
    // Only the staged JS/TS pass has a single producer of value bindings.
    if !staged {
        db.execute_batch("DELETE FROM bindings;")?;
    }
    let all: HashSet<_> = paths.iter().map(String::as_str).collect();
    // Resolve only the languages in this transaction's complete file set.
    // Re-evaluate after additions and removals, never just from the edit set.
    let present = |lang: &str| {
        db.query_row(
            "SELECT EXISTS(SELECT 1 FROM files WHERE lang=?1)",
            [lang],
            |r| r.get::<_, bool>(0),
        )
    };
    if present("rust")? {
        rust_bindings(db, &all)?;
        rust::relations(db)?;
        rust::children::link(db, &all)?;
    }
    if present("c")? || present("cpp")? {
        c_linkage::link(db)?;
    }
    if present("ruby")? {
        ruby::relative(db)?;
        ruby::scoped_classes(db)?;
    }
    if present("go")? || present("java")? {
        dispatch::packages::link(db)?;
    }
    if present("bash")? {
        extract::scripts::link(db, extract::scripts::Dialect::Bash)?;
    }
    if present("csharp")? || present("vbnet")? {
        dotnet::link(db)?;
    }
    if present("r")? {
        r_env::link(db)?;
    }
    if present("solidity")? {
        solidity::link(db)?;
    }
    if present("erlang")? {
        extract::erlang::link(db)?;
    }
    if present("fsharp")? {
        extract::fsharp::link(db)?;
    }
    if present("haskell")? {
        extract::haskell::link(db)?;
    }
    if present("julia")? {
        extract::julia::link(db)?;
    }
    if present("elixir")? {
        extract::elixir::link(db)?;
    }
    if present("fortran")? {
        extract::fortran::link(db)?;
    }
    if present("zig")? {
        extract::zig::link(db)?;
    }
    if present("clojure")? {
        extract::clojure::link(db)?;
    }
    if present("perl")? {
        extract::scripts::link(db, extract::scripts::Dialect::Perl)?;
    }
    if present("tcl")? {
        extract::scripts::link(db, extract::scripts::Dialect::Tcl)?;
    }
    if present("kotlin")? || present("scala")? {
        dispatch::jvm::link(db)?;
        if present("kotlin")? && (present("scala")? || present("java")?) {
            dispatch::jvm::bridge(db)?;
        }
    }
    if present("lua")? || present("luau")? {
        lua::link(db)?;
    }
    if present("ocaml")? {
        extract::ocaml::link(db)?;
    }
    if present("objc")? {
        objc::link(db)?;
    }
    if present("php")? {
        php::link(db)?;
    }
    if present("python")? {
        python::link(db)?;
    } else {
        db.execute_batch("DROP TABLE IF EXISTS python_coverage")?;
    }
    if present("blood")? {
        blood_contracts(db)?;
    }
    let types = modules::bind(db, &all, staged.then_some(paths), true)?;
    ancestry::prepare(db)?;
    receivers(db, types)?;
    owner_calls(db, staged)?;
    let packages = !staged
        && (all.contains("Package.swift") || paths.iter().any(|p| p.ends_with("/Package.swift")));
    dispatch::swift::link(db, packages)?;
    routes::link(db)?;
    if present("pascal")? {
        pascal::link(db)?;
    }
    if present("dart")? {
        dart::link(db)?;
    }
    if present("javascript")? || present("jsx")? {
        jsdoc::link(db, &all)?;
    }
    // Only link calls with a single matching declaration. Never select by global popularity.
    if staged {
        db.execute_batch(DIRTY_CALLS)?;
    } else {
        db.execute_batch(CALLS)?;
    }
    if present("typescript")? || present("tsx")? {
        if staged {
            db.execute_batch("CREATE INDEX temp.staged_src ON edges(src,line)")?;
        }
        factory_calls(db, staged)?;
    }
    Ok(())
}

// Drive the join from references. Starting from a binding scans every
// reference in an importing file once per binding on large barrels.
// Format 59 assigns the lexical pass its own provenance (4). Receiver
// priority (3) and callback kind retain their previous public meanings.
// Keep original rowids: duplicate references on the same line are
// independent calls, not competing candidates.
macro_rules! lexical_sql {
    ($input:literal) => {
        concat!("WITH lexical_refs AS NOT MATERIALIZED (", $input, "), choices AS (
      SELECT r.rowid k,r.path,r.src,s.id dst,r.line,r.kind relation,
       CASE WHEN local.lang IN ('typescript','tsx','javascript','jsx') THEN length(s.q)-length(s.name) ELSE 0 END depth
       FROM lexical_refs r CROSS JOIN symbols s INDEXED BY sym_path ON s.path=r.path AND s.name=r.name
       JOIN files local ON local.path=r.path AND local.lang!='blood'
       WHERE r.kind IN ('calls','callback_calls') AND s.kind IN ('function','class','variable','constant')
       AND s.id NOT IN (SELECT src FROM refs WHERE kind='member_value' AND src IS NOT NULL)
       -- An unqualified JS/TS call can reach a sibling declared by an
       -- enclosing scope, but not a same-name property under another owner.
       AND (local.lang NOT IN ('typescript','tsx','javascript','jsx') OR s.q=s.name OR
         (substr(s.q,-length(s.name)-2)='::'||s.name AND EXISTS(
             SELECT 1 FROM symbols caller WHERE caller.id=r.src AND caller.path=r.path
             AND substr(caller.q||'::',1,length(s.q)-length(s.name)) =
                 substr(s.q,1,length(s.q)-length(s.name)))))
      UNION ALL
      SELECT r.rowid,r.path,r.src,s.id,r.line,r.kind,0 FROM lexical_refs r CROSS JOIN bindings b INDEXED BY bind_path ON b.path=r.path AND b.alias=r.name
       CROSS JOIN symbols s INDEXED BY sym_path ON s.path=b.target AND s.name=b.name CROSS JOIN files target ON target.path=b.target
       WHERE s.kind!='namespace' AND (s.q=s.name OR target.lang NOT IN ('typescript','tsx','javascript','jsx'))
       AND (s.exported=1 OR (target.lang='rust' AND s.kind='function')) AND r.kind IN ('calls','callback_calls')
    ), lexical AS (
       -- Eligible owner paths are prefixes of the same caller path.
       -- The longest prefix wins, but equal-depth conflicts remain unresolved.
       SELECT *,max(depth) OVER (PARTITION BY k) nearest FROM choices
    ) INSERT INTO edges SELECT path,src,min(dst),relation,line,4 FROM lexical WHERE depth=nearest
      GROUP BY k HAVING count(DISTINCT dst)=1;")

    };
}
const CALLS: &str = lexical_sql!("SELECT rowid,* FROM refs");
const DIRTY_CALLS: &str = lexical_sql!(
    "SELECT r.rowid,r.* FROM temp.lexical_dirty d CROSS JOIN refs r INDEXED BY refs_path ON r.path=d.path"
);

#[test]
fn import_call_lookup_uses_alias_and_path() {
    let db = Connection::open_in_memory().unwrap();
    db.execute_batch(SCHEMA).unwrap();
    let mut plan = db.prepare(&format!("EXPLAIN QUERY PLAN {CALLS}")).unwrap();
    let rows = plan
        .query_map([], |r| r.get::<_, String>(3))
        .unwrap()
        .collect::<Result<Vec<_>, _>>()
        .unwrap();
    assert!(
        rows.iter()
            .any(|r| r.contains("bind_path") && r.contains("alias=?")),
        "{rows:?}"
    );
    assert!(
        !rows
            .iter()
            .any(|r| r.contains("USING INDEX refs_path (path=?)")),
        "{rows:?}"
    );
    lexical_inputs(&db, &HashSet::new()).unwrap();
    let mut dirty = db
        .prepare(&format!("EXPLAIN QUERY PLAN {DIRTY_CALLS}"))
        .unwrap();
    let plan = dirty
        .query_map([], |r| r.get::<_, String>(3))
        .unwrap()
        .collect::<Result<Vec<_>, _>>()
        .unwrap();
    assert_eq!(
        plan.iter()
            .filter(|r| r.contains("sym_path (path=? AND name=?)"))
            .count(),
        2,
        "{plan:?}"
    );
}

#[test]
fn lexical_ties_and_repeated_bindings_are_not_the_same() {
    let db = Connection::open_in_memory().unwrap();
    db.execute_batch(SCHEMA).unwrap();
    db.execute_batch(
        "INSERT INTO files VALUES('a.ts','','typescript',''),('b.ts','','typescript','');
         INSERT INTO symbols(id,path,kind,name,q,exported,end_col) VALUES
           ('caller','a.ts','function','caller','scope::caller',0,1),
           ('global','a.ts','function','run','run',0,1),
           ('local','a.ts','function','run','scope::run',0,1),
           ('remote','b.ts','function','work','work',1,1),
           ('other','b.ts','function','second','second',1,1);
         INSERT INTO refs VALUES
           ('a.ts','caller','run','calls',2),
           ('a.ts','caller','work','callback_calls',3),
           ('a.ts','caller','uncertain','calls',4);
         INSERT INTO bindings VALUES
           ('a.ts','work','b.ts','work'),('a.ts','work','b.ts','work'),
           ('a.ts','uncertain','b.ts','work'),('a.ts','uncertain','b.ts','second');",
    )
    .unwrap();
    db.execute_batch(CALLS).unwrap();
    let result = db
        .prepare("SELECT dst,kind,line FROM edges ORDER BY line")
        .unwrap()
        .query_map([], |r| {
            Ok((
                r.get::<_, String>(0)?,
                r.get::<_, String>(1)?,
                r.get::<_, i64>(2)?,
            ))
        })
        .unwrap()
        .collect::<Result<Vec<_>, _>>()
        .unwrap();
    assert_eq!(
        result,
        vec![
            ("local".into(), "calls".into(), 2),
            ("remote".into(), "callback_calls".into(), 3)
        ]
    );
}

#[test]
fn ambiguous_nearest_scope_hides_unique_global_and_duplicate_sites_survive() -> Res<()> {
    let db = Connection::open_in_memory()?;
    db.execute_batch(SCHEMA)?;
    db.execute_batch(
        "INSERT INTO files VALUES('a.ts','','typescript','');
         INSERT INTO symbols(id,path,kind,name,q,exported,end_col) VALUES
           ('caller','a.ts','function','use','outer::inner::use',0,1),
           ('global','a.ts','function','run','run',0,1),
           ('first','a.ts','function','run','outer::inner::run',0,1),
           ('second','a.ts','function','run','outer::inner::run',0,1),
           ('a','a.ts','function','read','outer::read',0,1),
           ('b','a.ts','function','read','outer::read',0,1),
           ('c','a.ts','function','read','outer::inner::read',0,1);
         INSERT INTO refs VALUES
           ('a.ts','caller','run','calls',2),
           ('a.ts','caller','read','callback_calls',3),
           ('a.ts','caller','read','callback_calls',3);",
    )?;
    db.execute_batch(CALLS)?;
    let count: (i64, i64) = db.query_row(
        "SELECT count(*),sum(dst='c' AND kind='callback_calls' AND line=3) FROM edges",
        [],
        |r| Ok((r.get(0)?, r.get(1)?)),
    )?;
    assert_eq!(count, (2, 2));
    Ok(())
}

#[test]
fn lexical_inputs_follow_calls_and_callbacks_not_unused_aliases() -> Res<()> {
    let db = Connection::open_in_memory()?;
    db.execute_batch(SCHEMA)?;
    db.execute_batch(
        "INSERT INTO bindings VALUES
            ('caller.ts','a','lib.ts','work'),
            ('handler.ts','b','lib.ts','work'),
            ('unused.ts','c','lib.ts','work'),
            ('other.ts','a','other-lib.ts','work');
         INSERT INTO refs VALUES
            ('caller.ts','1','a','calls',1),
            ('handler.ts','2','b','callback_calls',1),
            ('unused.ts','3','a','calls',1),
            ('other.ts','4','a','calls',1);",
    )?;
    lexical_inputs(&db, &HashSet::from(["lib.ts".to_owned()]))?;
    let dirty = db
        .prepare("SELECT path FROM temp.lexical_dirty ORDER BY path")?
        .query_map([], |r| r.get::<_, String>(0))?
        .collect::<Result<Vec<_>, _>>()?;
    assert_eq!(dirty, ["caller.ts", "handler.ts", "lib.ts"]);
    Ok(())
}

#[test]
fn dense_updates_keep_unchanged_paths_and_replace_duplicate_calls() -> Res<()> {
    let mut db = Connection::open_in_memory()?;
    let tx = db.transaction()?;
    tx.execute_batch(SCHEMA)?;
    let paths: Vec<_> = (0..40).map(|i| format!("unit{i}.ts")).collect();
    for path in &paths {
        tx.execute("INSERT INTO files VALUES(?,'','typescript','')", [path])?;
    }
    tx.execute_batch(
        "
        INSERT INTO symbols(id,path,kind,name,q,exported,end_col) VALUES
          ('a','unit0.ts','function','run','run',1,1),
          ('b','unit1.ts','function','work','work',1,1);
        INSERT INTO refs VALUES
          ('unit0.ts','a','run','calls',1),
          ('unit1.ts','b','work','calls',2),
          ('unit1.ts','b','work','calls',2);
        INSERT INTO edges VALUES('unit0.ts','file','a','contains',1,0);",
    )?;
    resolve(&tx, &paths)?;
    tx.execute_batch(
        "
        CREATE TRIGGER protect BEFORE DELETE ON main.edges
          WHEN old.path='unit0.ts' BEGIN SELECT RAISE(ABORT,'unchanged path rewritten'); END;
        DELETE FROM refs WHERE rowid=3;",
    )?;
    let count = || {
        tx.query_row(
            "SELECT count(*) FROM main.edges WHERE path='unit1.ts'",
            [],
            |r| r.get::<_, usize>(0),
        )
    };
    let changed = HashSet::from(["unit1.ts".to_owned()]);
    assert_eq!(count()?, 2);
    refresh(&tx, &paths, false, &changed)?;
    assert_eq!(count()?, 1);
    // Same endpoints, line and kind; only the receiver evidence changed.
    // Keep this on the staged path: the trigger rejects a full rewrite.
    tx.execute("UPDATE edges SET derived=3 WHERE path='unit1.ts'", [])?;
    refresh(&tx, &paths, false, &changed)?;
    assert_eq!(
        tx.query_row("SELECT derived FROM edges WHERE path='unit1.ts'", [], |r| {
            r.get::<_, usize>(0)
        })?,
        4
    );
    tx.execute("UPDATE refs SET line=4 WHERE path='unit1.ts'", [])?;
    refresh(&tx, &paths, false, &changed)?;
    assert_eq!(
        tx.query_row("SELECT line FROM edges WHERE path='unit1.ts'", [], |r| {
            r.get::<_, usize>(0)
        })?,
        4
    );
    tx.execute("DELETE FROM refs WHERE path='unit1.ts'", [])?;
    refresh(&tx, &paths, false, &changed)?;
    assert_eq!(count()?, 0);
    assert_eq!(
        tx.query_row("SELECT count(*) FROM edges", [], |r| r.get::<_, usize>(0))?,
        2
    );
    Ok(())
}
