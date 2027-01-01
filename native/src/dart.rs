// Library lookup is distinct from lexical resolution. Only explicit relative
// directives connect units; identical names elsewhere never create a route.
use crate::*;
use std::collections::HashMap;

struct Route {
    target: Option<String>,
    prefix: String,
    filters: Vec<String>,
}

impl Route {
    fn exposes(&self, name: &str) -> bool {
        self.filters.iter().all(|filter| {
            if let Some(show) = filter.strip_prefix('+') {
                show.split(',').any(|s| s == name)
            } else if let Some(hide) = filter.strip_prefix('-') {
                !hide.split(',').any(|s| s == name)
            } else {
                false
            }
        })
    }
}

enum Request {
    Type,
    Function(usize),
    Receiver(String, usize),
}

#[derive(Default)]
struct Unit {
    imports: Vec<Route>,
    exports: Vec<Route>,
    names: HashSet<String>,
    functions: HashMap<String, (String, usize)>,
    methods: HashMap<String, Option<(String, usize)>>,
    types: HashMap<String, Option<String>>,
}

fn relative(from: &str, uri: &str) -> Option<String> {
    if uri.starts_with('/') || uri.contains(':') || !uri.ends_with(".dart") {
        return None;
    }
    let mut parts: Vec<_> = from.split('/').collect();
    parts.pop();
    for token in uri.split('/') {
        match token {
            "." => {}
            "" => return None,
            ".." => {
                parts.pop()?;
            }
            _ => parts.push(token),
        }
    }
    Some(parts.join("/"))
}

fn lookup<'a>(
    units: &'a HashMap<String, Unit>,
    from: &str,
    call: &str,
    request: &Request,
) -> Option<&'a str> {
    let caller = units.get(from)?;
    let (prefix, name) = call.split_once('.').unwrap_or(("-", call));
    if name.starts_with('_')
        || caller
            .names
            .contains(if prefix == "-" { name } else { prefix })
    {
        return None;
    }
    let mut pending = Vec::new();
    for route in &caller.imports {
        if route.prefix == prefix && route.exposes(name) {
            pending.push(route.target.as_ref()?);
        }
    }
    let mut seen = HashSet::new();
    let mut answer = None;
    // The exported namespace is transitive, the imported namespace is not.
    // Revisiting a library through another export path is not a second result.
    while let Some(path) = pending.pop() {
        if !seen.insert(path) {
            continue;
        }
        let lib = units.get(path)?;
        if lib.names.contains(name) {
            if answer.is_some() {
                return None;
            }
            answer = Some(match request {
                Request::Function(arity) => {
                    let (id, params) = lib.functions.get(name)?;
                    if params != arity {
                        return None;
                    }
                    id.as_str()
                }
                Request::Type => lib.types.get(name)?.as_deref()?,
                Request::Receiver(member, arity) => {
                    // Resolve the visible class first. Do not select a
                    // namesake from another library based on its arity.
                    lib.types.get(name)?.as_ref()?;
                    let (id, params) = lib.methods.get(&format!("{name}.{member}"))?.as_ref()?;
                    if params != arity {
                        return None;
                    }
                    id.as_str()
                }
            });
        } else {
            for route in &lib.exports {
                if route.exposes(name) {
                    pending.push(route.target.as_ref()?);
                }
            }
        }
    }
    answer
}

pub(super) fn link(db: &Connection) -> Res<()> {
    let mut units: HashMap<String, Unit> = HashMap::new();
    let mut sites = Vec::new();
    let mut stmt = db.prepare(
        "SELECT r.path,r.src,r.name,r.line FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang='dart' AND r.kind='dart_library' AND coalesce(f.error,'')=''"
    )?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let source = row.get_ref(1)?.as_str()?;
        let mut fields = row.get_ref(2)?.as_str()?.split(' ');
        let kind = fields.next().ok_or("missing Dart tag")?;
        let lib = units.entry(path.to_owned()).or_default();
        if kind == "unit" {
            continue;
        }
        let name = fields.next().ok_or("missing Dart name")?;
        let value = fields.next().ok_or("missing Dart value")?;
        match kind {
            "import" | "export" => {
                let route = Route {
                    target: relative(path, name),
                    prefix: value.to_owned(),
                    filters: fields.map(str::to_owned).collect(),
                };
                if kind == "export" {
                    lib.exports.push(route);
                } else {
                    lib.imports.push(route);
                }
            }
            "fn" => {
                lib.functions
                    .insert(name.to_owned(), (source.to_owned(), value.parse()?));
            }
            "type" => {
                lib.types.insert(name.to_owned(), None);
            }
            "method" => {
                let target = (source.to_owned(), value.parse()?);
                lib.methods
                    .entry(name.to_owned())
                    .and_modify(|m| *m = None)
                    .or_insert(Some(target));
            }
            "call" | "alias" | "receiver" => sites.push((
                path.to_owned(),
                source.to_owned(),
                name.to_owned(),
                match kind {
                    "receiver" => Request::Receiver(
                        value.to_owned(),
                        fields.next().ok_or("missing Dart arity")?.parse()?,
                    ),
                    "call" => Request::Function(value.parse()?),
                    _ => Request::Type,
                },
                row.get::<_, u32>(3)?,
            )),
            _ => return Err("invalid Dart reference".into()),
        }
    }
    if sites.is_empty() {
        return Ok(());
    }
    let mut stmt = db.prepare(
        "SELECT s.path,s.name,s.kind,s.id FROM files f CROSS JOIN symbols s INDEXED BY sym_path ON s.path=f.path
         WHERE f.lang='dart' AND s.kind NOT IN ('file','import') AND s.q=s.name"
    )?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        if let Some(unit) = units.get_mut(row.get_ref(0)?.as_str()?) {
            let name = row.get_ref(1)?.as_str()?;
            if !unit.names.insert(name.to_owned()) {
                unit.functions.remove(name);
                unit.types.remove(name);
            } else if matches!(row.get_ref(2)?.as_str()?, "class" | "enum") {
                if let Some(id) = unit.types.get_mut(name) {
                    *id = Some(row.get(3)?);
                }
            }
        }
    }
    let mut insert = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,1)")?;
    for (path, src, name, request, line) in sites {
        if let Some(target) = lookup(&units, &path, &name, &request) {
            let relation = if !matches!(request, Request::Type) {
                "calls"
            } else {
                "references"
            };
            insert.execute(params![path, src, target, relation, line])?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dart_routes_never_escape_the_manifest() {
        let path = "src/main.dart";
        assert_eq!(relative(path, ".././api.dart").as_deref(), Some("api.dart"));
        for uri in [
            "../../api.dart",
            "/api.dart",
            "package:api/api.dart",
            "dart:core",
            "lib//api.dart",
        ] {
            assert_eq!(relative(path, uri), None);
        }
    }

    #[test]
    fn dart_filters_intersect_and_reject_unknown_forms() {
        let mut route = Route {
            target: None,
            prefix: "-".into(),
            filters: vec!["+one,two".into(), "-two".into()],
        };
        assert!(route.exposes("one"));
        assert!(!route.exposes("two"));
        assert!(!route.exposes("three"));
        route.filters.push("".into());
        assert!(!route.exposes("one"));
    }
}
