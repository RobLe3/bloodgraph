// Named imports and re-exports. No filesystem probing outside the indexed manifest.
use crate::*;
use std::collections::{BTreeMap, HashMap};
use std::sync::Arc;

pub(crate) fn target<'a>(files: &HashSet<&'a str>, parent: &str, module: &str) -> Option<&'a str> {
    let mut path = Path::new(parent).parent()?.to_path_buf();
    for part in Path::new(module).components() {
        match part {
            Component::Normal(n) => path.push(n),
            Component::ParentDir => {
                if !path.pop() {
                    return None;
                }
            }
            Component::CurDir => (),
            _ => return None,
        }
    }
    let base = path.to_str()?;
    // An emitted JS specifier may refer to a TS input.
    for (ending, source) in [
        (".js", ".ts"),
        (".js", ".tsx"),
        (".jsx", ".tsx"),
        (".mjs", ".mts"),
        (".cjs", ".cts"),
    ] {
        if let Some(stem) = base.strip_suffix(ending) {
            if let Some(p) = files.get(format!("{stem}{source}").as_str()) {
                return Some(p);
            }
        }
    }
    for suffix in [
        "", ".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs",
    ] {
        if let Some(p) = files.get(format!("{base}{suffix}").as_str()) {
            return Some(p);
        }
    }
    let sep = if base.is_empty() { "" } else { "/" };
    ["ts", "tsx", "js", "jsx"].into_iter().find_map(|ext| {
        files
            .get(format!("{base}{sep}index.{ext}").as_str())
            .copied()
    })
}

type Symbol = (String, String);

#[derive(Clone, Default)]
struct PublicNames {
    // Direct declarations are frozen before the type/value split.
    direct: Arc<HashSet<String>>,
    named: HashMap<String, Vec<Symbol>>,
    stars: Vec<String>,
    index: Option<Box<StarIndex>>,
    defaults: HashSet<Symbol>,
}

#[derive(Clone, Default)]
struct Exports {
    files: HashMap<String, PublicNames>,
}

#[derive(Clone, Default)]
struct StarIndex {
    recursive: Vec<usize>,
    leaves: Vec<(u64, usize)>,
}

// This key only narrows the search. Even on a collision, unique() still
// checks the original name before following or accepting any declaration.
fn member_key(member: &str) -> u64 {
    use std::hash::{DefaultHasher, Hash, Hasher};
    let mut hasher = DefaultHasher::new();
    member.hash(&mut hasher);
    hasher.finish()
}

impl StarIndex {
    fn candidates(&self, member: &str) -> &[(u64, usize)] {
        let key = member_key(member);
        let start = self.leaves.partition_point(|&(h, _)| h < key);
        let rest = &self.leaves[start..];
        &rest[..rest.partition_point(|&(h, _)| h == key)]
    }
}

impl PublicNames {
    fn declare(&mut self, name: String) {
        Arc::make_mut(&mut self.direct).insert(name);
    }

    fn star_sources(&self, member: &str) -> impl Iterator<Item = &String> {
        let (all, recursive, leaves) = match &self.index {
            None => (self.stars.as_slice(), &[][..], &[][..]),
            Some(index) => (
                &[][..],
                index.recursive.as_slice(),
                index.candidates(member),
            ),
        };
        all.iter()
            .chain(recursive.iter().map(|&i| &self.stars[i]))
            .chain(leaves.iter().map(|&(_, i)| &self.stars[i]))
    }
}

impl Exports {
    // Freeze each graph only after named aliases and star edges are complete.
    // Prune leaves that cannot supply a name; never prune recursive branches.
    // Cap duplicated keys across overlapping barrels at the original graph size.
    fn index_stars(&mut self) {
        let mut budget: usize = self
            .files
            .values()
            .map(|n| n.direct.len() + n.named.len())
            .sum();
        let mut barrels: Vec<_> = self
            .files
            .iter()
            .filter(|(_, n)| n.stars.len() >= 8)
            .map(|(path, n)| (std::cmp::Reverse(n.stars.len()), path.clone()))
            .collect();
        barrels.sort_unstable();
        for (_, path) in barrels {
            let mut index = StarIndex::default();
            for (i, source) in self.files[&path].stars.iter().enumerate() {
                let Some(child) = self.files.get(source) else {
                    continue;
                };
                let cost = child.direct.len() + child.named.len();
                if !child.stars.is_empty() || cost > budget {
                    index.recursive.push(i);
                    continue;
                }
                budget -= cost;
                for name in child.direct.iter().chain(child.named.keys()) {
                    index.leaves.push((member_key(name), i));
                }
            }
            index.leaves.sort_unstable();
            index.leaves.dedup();
            self.files.get_mut(&path).unwrap().index = Some(Box::new(index));
        }
    }

    fn reexport(&mut self, (path, name): Symbol, remote: Symbol) {
        self.files
            .entry(path)
            .or_default()
            .named
            .entry(name)
            .or_default()
            .push(remote);
    }

    // Borrow both strings along star chains. Only a unique terminal needs
    // owned strings. Multiple paths to the same terminal are not ambiguous.
    fn unique(&self, path: &str, name: &str) -> Option<Symbol> {
        let mut found = None;
        let mut seen = HashSet::new();
        let mut todo = vec![(path, name)];
        while let Some((file, member)) = todo.pop() {
            if !seen.insert((file, member)) {
                continue;
            }
            let target = if member == "*" {
                (file, member)
            } else {
                let Some(names) = self.files.get(file) else {
                    continue;
                };
                if member == "default" && !names.defaults.is_empty() {
                    if names.defaults.len() != 1 {
                        return None;
                    }
                    let (p, n) = names.defaults.iter().next()?;
                    (p.as_str(), n.as_str())
                } else if names.direct.contains(member) {
                    (file, member)
                } else {
                    if let Some(next) = names.named.get(member) {
                        todo.extend(next.iter().map(|(p, n)| (p.as_str(), n.as_str())));
                    } else if member != "default" {
                        todo.extend(names.star_sources(member).map(|p| (p.as_str(), member)));
                    }
                    continue;
                }
            };
            if found.is_some_and(|prior| prior != target) {
                return None;
            }
            found = Some(target);
        }
        found.map(|(p, n)| (p.to_owned(), n.to_owned()))
    }
}

enum Space {
    Module(String),
    Namespace { file: String, name: String },
}
type Spaces = HashMap<Symbol, Vec<Space>>;

// Follow only explicitly published namespaces. A public object or class
// with similarly named members is not itself a namespace.
fn member_target(
    root: &Space,
    tail: &str,
    exports: &Exports,
    public: &HashSet<Symbol>,
) -> Option<Symbol> {
    let (mut file, mut scope) = match root {
        Space::Module(file) => (file.clone(), None),
        Space::Namespace { file, name } => (file.clone(), Some(name.clone())),
    };
    let mut parts = tail.split('.').peekable();
    while let Some(member) = parts.next() {
        if !resolve::identifier(member) {
            return None;
        }
        let symbol = if let Some(owner) = scope.take() {
            (file, format!("{owner}::{member}"))
        } else {
            exports.unique(&file, member)?
        };
        if parts.peek().is_none() {
            return (symbol.1 != "*").then_some(symbol);
        }
        if symbol.1 != "*" {
            if !public.contains(&symbol) {
                return None;
            }
            scope = Some(symbol.1);
        }
        file = symbol.0;
    }
    None
}

// Resolve only observed direct namespace calls. Neither arbitrary dotted
// receivers nor type-only imports should turn into namespace bindings.
fn namespace_calls(
    db: &Connection,
    exports: &Exports,
    mut spaces: Spaces,
    public: &HashSet<Symbol>,
) -> Res<()> {
    // Bind only named runtime imports or declarations in this file.
    // Repeated or competing namespace definitions stay unresolved.
    let mut declared = db.prepare(
        "WITH declared AS MATERIALIZED (
           SELECT s.path,s.name,s.q,s.exported,s.q=s.name AS top_level FROM symbols s JOIN files f ON f.path=s.path
           WHERE s.kind='namespace' AND f.lang IN ('typescript','tsx')
           UNION ALL
           SELECT s.path,s.name,r.name,s.exported,1 FROM refs r JOIN symbols s ON s.id=r.src
           WHERE r.kind='namespace_value'
         )
         SELECT path,name,path,q FROM declared
         UNION ALL SELECT b.path,b.alias,n.path,n.q FROM bindings b JOIN declared n
         ON b.target=n.path AND b.name=n.name AND n.exported=1 AND n.top_level",
    )?;
    let mut declarations = declared.query([])?;
    while let Some(r) = declarations.next()? {
        spaces
            .entry((r.get(0)?, r.get(1)?))
            .or_default()
            .push(Space::Namespace {
                file: r.get(2)?,
                name: r.get(3)?,
            });
    }
    // Scan references once per importing file. A generated barrel can
    // have dozens of namespace imports, often with few real calls.
    // Visit files in a stable order: insertion order changes the page
    // splits of all three edge indexes. Aliases are lookup-only.
    let mut by_file: BTreeMap<String, HashMap<String, Space>> = BTreeMap::new();
    for ((path, alias), mut destinations) in spaces {
        if destinations.len() == 1 {
            by_file
                .entry(path)
                .or_default()
                .insert(alias, destinations.pop().unwrap());
        }
    }
    let mut calls=db.prepare_cached(
        "SELECT name,src,line,kind FROM refs INDEXED BY refs_path WHERE path=? AND src IS NOT NULL AND kind IN ('calls','callback_calls','namespace_pattern_call') AND instr(name,'.')>0 ORDER BY rowid"
    )?;
    let mut owners = db.prepare_cached("SELECT sig,q FROM symbols WHERE id=?")?;
    let mut insert = db.prepare_cached("INSERT INTO edges SELECT ?1,?2,min(id),?6,?3,1 FROM symbols WHERE path=?4 AND q=?5 AND exported=1 AND kind IN ('function','variable','constant') HAVING count(*)=1 AND (?7=0 OR min(kind)='function')")?;
    let mut static_call = db.prepare_cached(
        "INSERT INTO edges SELECT ?1,?2,min(m.id),?6,?3,1
         FROM symbols c CROSS JOIN symbols m INDEXED BY sym_q
          ON m.path=c.path AND m.q=c.q||'::'||?7 AND m.kind='method'
         JOIN static_members st ON st.id=m.id
         WHERE c.path=?4 AND c.q=?5 AND c.kind='class' AND c.exported=1
           AND (SELECT count(*) FROM symbols x WHERE x.path=?4 AND x.q=?5 AND x.kind='class')=1
         HAVING count(*)=1",
    )?;
    for (path, aliases) in by_file {
        let mut resolved = HashMap::new();
        let mut emitted = HashSet::new();
        let mut rows = calls.query([&path])?;
        while let Some(row) = rows.next()? {
            let name = row.get_ref(0)?.as_str()?;
            let Some((alias, member)) = name.split_once('.') else {
                continue;
            };
            let Some(remote) = aliases.get(alias) else {
                continue;
            };
            let kind = row.get_ref(3)?.as_str()?;
            let picked = kind == "namespace_pattern_call";
            if picked && !matches!(remote, Space::Module(_)) {
                continue;
            }
            let source = row.get_ref(1)?.as_str()?;
            let mut caller_info = owners.query([source])?;
            let Some(owner) = caller_info.next()? else {
                continue;
            };
            if !picked && resolve::may_shadow(owner.get_ref(0)?.as_str()?, alias) {
                continue;
            }
            if let Space::Namespace {
                name: qualified, ..
            } = remote
            {
                // A nested namespace can be named directly from its
                // enclosing scope but is not a file-level declaration.
                if let Some((parent, _)) = qualified.rsplit_once("::") {
                    let caller = owner.get_ref(1)?.as_str()?;
                    if caller != parent
                        && !caller
                            .strip_prefix(parent)
                            .is_some_and(|tail| tail.starts_with("::"))
                    {
                        continue;
                    }
                }
            }
            let line = row.get::<_, i64>(2)?;
            let kind = if picked { "calls" } else { kind };
            if !emitted.insert((source.to_owned(), name.to_owned(), line, kind.to_owned())) {
                continue;
            }
            // A class reached through an exported namespace is not a
            // namespace itself. Only a declared static method is callable.
            let (symbol, method) = resolved.entry(name.to_owned()).or_insert_with(|| {
                if let Some(target) = member_target(remote, member, exports, public) {
                    return (Some(target), None);
                }
                if let Some((base, method)) = member.rsplit_once('.') {
                    if resolve::identifier(method) {
                        return (
                            member_target(remote, base, exports, public),
                            Some(method.to_owned()),
                        );
                    }
                }
                (None, None)
            });
            if let Some((file, symbol)) = symbol.as_ref() {
                if let Some(method) = method.as_ref() {
                    static_call.execute(params![path, source, line, file, symbol, kind, method])?;
                } else {
                    insert.execute(params![path, source, line, file, symbol, kind, picked])?;
                }
            }
        }
    }
    Ok(())
}

// Type namespace imports can supply a method receiver, never a runtime
// value. Resolve only chains of exported module objects, not arbitrary
// object properties. This cache lives for one binding transaction.
pub struct QualifiedTypes {
    roots: Spaces,
    public: HashSet<Symbol>,
    exports: Exports,
    cache: HashMap<Symbol, Option<Symbol>>,
}

impl QualifiedTypes {
    pub fn lookup(&mut self, path: &str, ty: &str) -> Option<&Symbol> {
        self.cache
            .entry((path.to_owned(), ty.to_owned()))
            .or_insert_with(|| {
                let (alias, tail) = ty.split_once('.')?;
                let [root] = self
                    .roots
                    .get(&(path.to_owned(), alias.to_owned()))?
                    .as_slice()
                else {
                    return None;
                };
                member_target(root, tail, &self.exports, &self.public)
            })
            .as_ref()
    }
}

// Compare one importer at a time, retaining duplicates. Even an unedited
// importer can lose its final target. forget() already removed deleted paths.
fn publish_bindings(
    db: &Connection,
    path: &str,
    current: &mut Vec<(String, String, String)>,
) -> Res<()> {
    let mut previous =
        db.prepare_cached("SELECT alias,target,name FROM bindings WHERE path=? ORDER BY rowid")?;
    let mut rows = previous.query([path])?;
    let mut same = true;
    for (alias, target, name) in current.iter() {
        let Some(row) = rows.next()? else {
            same = false;
            break;
        };
        if row.get_ref(0)?.as_str()? != alias
            || row.get_ref(1)?.as_str()? != target
            || row.get_ref(2)?.as_str()? != name
        {
            same = false;
            break;
        }
    }
    if !same || rows.next()?.is_some() {
        drop(rows);
        // Any value-binding change can create or remove a lexical candidate,
        // even when a re-exporting file rather than the importer was edited.
        db.prepare_cached("INSERT OR IGNORE INTO temp.lexical_dirty VALUES(?)")?
            .execute([path])?;
        db.prepare_cached("DELETE FROM bindings WHERE path=?")?
            .execute([path])?;
        let mut insert = db.prepare_cached("INSERT INTO bindings VALUES(?,?,?,?)")?;
        for (alias, target, name) in current.iter() {
            insert.execute(params![path, alias, target, name])?;
        }
    }
    current.clear();
    Ok(())
}

pub fn bind(
    db: &Connection,
    files: &HashSet<&str>,
    staged: Option<&[String]>,
    resolve_namespaces: bool,
) -> Res<QualifiedTypes> {
    let mut exports = Exports::default();
    // A public object member can carry the exported flag without being a
    // module export. Such a member must not compete with a real export in
    // a star barrel, or become callable through the module namespace.
    let mut declarations = db.prepare(
        "SELECT s.path,s.name FROM symbols s JOIN files f ON f.path=s.path
         WHERE s.exported=1 AND (s.q=s.name OR f.lang NOT IN ('typescript','tsx','javascript','jsx'))",
    )?;
    for item in declarations.query_map([], |r| Ok((r.get(0)?, r.get(1)?)))? {
        let (path, name): Symbol = item?;
        exports.files.entry(path).or_default().declare(name);
    }
    let mut defaults = db.prepare(
        "SELECT path,name,kind='default_identifier' FROM refs WHERE kind IN ('default_declaration','default_identifier')",
    )?;
    for item in defaults.query_map([], |r| Ok(((r.get(0)?, r.get(1)?), r.get(2)?)))? {
        let (decl, separate): (Symbol, bool) = item?;
        // A separate identifier can name an already public declaration.
        // Leave expressions and non-public locals unresolved.
        let Some(names) = exports.files.get_mut(&decl.0) else {
            continue;
        };
        let known = if separate {
            names.direct.contains(&decl.1)
        } else {
            Arc::make_mut(&mut names.direct).remove(&decl.1)
        };
        if known {
            names.defaults.insert(decl);
        }
    }
    // Type-only exports may supply receiver annotations, but they must
    // never turn into runtime calls. Keep the two namespaces separate.
    let mut types = exports.clone();
    // "class A ...; export default A" supplies a default type without
    // publishing a named export. Never follow an arbitrary expression.
    let mut local_defaults = db.prepare(
        "SELECT r.path,r.name FROM refs r CROSS JOIN symbols s INDEXED BY sym_q
         ON s.path=r.path AND s.q=r.name
         WHERE r.kind='default_identifier' AND s.name=s.q
         GROUP BY r.path,r.name HAVING count(*)=1 AND min(s.kind)='class' AND min(s.exported)=0",
    )?;
    for decl in local_defaults.query_map([], |row| Ok((row.get(0)?, row.get(1)?)))? {
        let decl: Symbol = decl?;
        types
            .files
            .entry(decl.0.clone())
            .or_default()
            .defaults
            .insert(decl);
    }
    let mut imports = Vec::new();
    let mut spaces = Spaces::new();
    let mut type_spaces = Spaces::new();
    let entries = workspace::stored(db)?;
    let mut stmt = db.prepare(if entries.is_empty() {
        "SELECT path,name,sig FROM symbols WHERE kind='import' AND name LIKE '.%' ORDER BY path,start,col"
    } else {
        "SELECT path,name,sig FROM symbols WHERE kind='import' AND (name LIKE '.%' OR (name LIKE '@%' AND path NOT GLOB '*.d.ts' AND (path GLOB '*.ts' OR path GLOB '*.tsx'))) ORDER BY path,start,col"
    })?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let module: String = row.get(1)?;
        let sig: String = row.get(2)?;
        let dest = if module.starts_with('@') {
            entries
                .iter()
                .find(|(root, name, _)| name == &module && Path::new(&path).starts_with(root))
                .map(|(_, _, target)| target.as_str())
        } else {
            target(files, &path, &module)
        };
        let Some(dest) = dest else {
            continue;
        };
        let sig = sig.trim_start();
        let mut words = sig.split_whitespace();
        let reexport = match words.next() {
            Some("export") => true,
            Some("import") => false,
            _ if sig.starts_with("import{") => false,
            _ if sig.starts_with("export{") => true,
            _ => continue,
        };
        let next = words.next();
        let type_only = next.is_some_and(|s| s == "type" || s.starts_with("type{"));
        let next = if type_only { words.next() } else { next };
        if !reexport {
            if let Some(alias) = next
                .map(|v| v.trim_end_matches(','))
                .filter(|v| super::resolve::identifier(v))
            {
                if next.is_some_and(|v| v.ends_with(',')) || words.clone().next() == Some("from") {
                    imports.push((
                        (path.clone(), alias.to_owned()),
                        (dest.to_owned(), "default".to_owned()),
                        type_only,
                    ));
                }
            }
        }
        if next == Some("*") && words.clone().next() == Some("as") {
            words.next();
            if let Some(alias) = words.next().filter(|s| super::resolve::identifier(s)) {
                if words.next() == Some("from") {
                    let key = (path, alias.to_owned());
                    if reexport {
                        let remote = (dest.to_owned(), "*".into());
                        types.reexport(key.clone(), remote.clone());
                        if !type_only {
                            exports.reexport(key, remote);
                        }
                    } else {
                        type_spaces
                            .entry(key.clone())
                            .or_default()
                            .push(Space::Module(dest.to_owned()));
                        if !type_only {
                            spaces
                                .entry(key)
                                .or_default()
                                .push(Space::Module(dest.to_owned()));
                        }
                    }
                }
            }
            continue;
        }
        if reexport && next == Some("*") && words.next() == Some("from") {
            types
                .files
                .entry(path.clone())
                .or_default()
                .stars
                .push(dest.to_owned());
            if !type_only {
                exports
                    .files
                    .entry(path)
                    .or_default()
                    .stars
                    .push(dest.to_owned());
            }
            continue;
        }
        let Some((_, tail)) = sig.split_once('{') else {
            continue;
        };
        let Some((names, _)) = tail.split_once('}') else {
            continue;
        };
        for binding in names.split(',') {
            let parts: Vec<_> = binding.split_whitespace().collect();
            let (parts, type_only) = match parts.as_slice() {
                ["type", name, ..] if *name != "as" => (&parts[1..], true),
                rest => (rest, type_only),
            };
            let (name, alias) = match parts {
                [a] => (*a, *a),
                [a, "as", b] => (*a, *b),
                _ => continue,
            };
            let key = (path.clone(), alias.to_owned());
            let remote = (dest.to_owned(), name.to_owned());
            if reexport {
                types.reexport(key.clone(), remote.clone());
                if !type_only {
                    exports.reexport(key, remote)
                }
            } else {
                imports.push((key, remote, type_only))
            }
        }
    }
    if !spaces.is_empty() || !imports.is_empty() {
        // import {x as local} from './impl'; export {local as api}
        // is an explicit re-export, not a local declaration or star.
        // Collect the sparse requests before adding any namespace picks.
        let mut requests = HashMap::<Symbol, Vec<String>>::new();
        let mut published = db.prepare_cached(
            "SELECT path,name,kind FROM refs WHERE kind IN ('local_export','namespace_pick')",
        )?;
        let mut local = published.query([])?;
        while let Some(row) = local.next()? {
            let path: String = row.get(0)?;
            let pair: String = row.get(1)?;
            let Some((name, alias)) = pair.split_once(' ') else {
                continue;
            };
            let pick = row.get::<_, String>(2)? == "namespace_pick";
            let (module, exposed, member) = if pick {
                let Some((module, member)) = alias.split_once('.') else {
                    continue;
                };
                if !resolve::identifier(member) {
                    continue;
                }
                (module, name, member)
            } else {
                requests
                    .entry((path.clone(), name.into()))
                    .or_default()
                    .push(alias.into());
                (name, alias, "*")
            };
            if let Some([Space::Module(file)]) = spaces
                .get(&(path.clone(), module.into()))
                .map(Vec::as_slice)
            {
                let key = (path, exposed.to_owned());
                let target = (file.clone(), member.to_owned());
                if pick {
                    imports.push((key.clone(), target.clone(), false));
                }
                types.reexport(key.clone(), target.clone());
                exports.reexport(key, target);
            }
        }
        if !requests.is_empty() {
            for (key, remote, type_only) in &imports {
                if let Some(names) = requests.get(key) {
                    for alias in names {
                        let exposed = (key.0.clone(), alias.clone());
                        types.reexport(exposed.clone(), remote.clone());
                        if !type_only {
                            exports.reexport(exposed, remote.clone());
                        }
                    }
                }
            }
        }
    }
    db.execute_batch("CREATE TEMP TABLE IF NOT EXISTS type_bindings(path TEXT,alias TEXT,target TEXT,name TEXT);
      CREATE INDEX IF NOT EXISTS temp.type_path ON type_bindings(path,alias); DELETE FROM temp.type_bindings;")?;
    let mut value = db.prepare_cached("INSERT INTO bindings VALUES(?,?,?,?)")?;
    let mut annotation = db.prepare_cached("INSERT INTO temp.type_bindings VALUES(?,?,?,?)")?;
    // Cache only completed lookups, including ambiguous results. Values
    // and annotations have distinct export graphs. Discard both after
    // this transaction; a later sync must re-evaluate the whole chain.
    // Only the ordinary pass consumes annotation targets and namespace
    // calls. A proven leaf refresh retains those edges (ADR 087); it still
    // needs every value import, including re-exports and namespace picks.
    let public = if resolve_namespaces {
        types.index_stars();
        db.prepare_cached(
            "SELECT path,q FROM symbols WHERE kind='namespace' AND exported=1 GROUP BY path,q HAVING count(*)=1"
        )?.query_map([],|r|Ok((r.get(0)?,r.get(1)?)))?.collect::<Result<HashSet<Symbol>,_>>()?
    } else {
        HashSet::new()
    };
    exports.index_stars();
    let mut type_cache = HashMap::new();
    let mut value_cache = HashMap::new();
    let mut batch = Vec::new();
    let mut remaining = staged.unwrap_or_default().iter().peekable();
    if staged.is_some() {
        // Namespace picks may follow the path-ordered import stream.
        // Keep the original order within a path.
        imports.sort_by(|((a, _), ..), ((b, _), ..)| a.cmp(b));
    }
    for ((path, alias), remote, type_only) in imports {
        if staged.is_some() {
            while let Some(previous) = remaining.next_if(|p| **p < path) {
                publish_bindings(db, previous, &mut batch)?;
            }
            if remaining.peek().copied() != Some(&path) {
                return Err("untracked importer in binding batch".into());
            }
        }
        for (space, insert, cache, roots, is_type) in [
            (
                &types,
                &mut annotation,
                &mut type_cache,
                &mut type_spaces,
                true,
            ),
            (&exports, &mut value, &mut value_cache, &mut spaces, false),
        ] {
            if (is_type && !resolve_namespaces) || (!is_type && type_only) {
                continue;
            }
            let unique = cache
                .entry(remote.clone())
                .or_insert_with(|| space.unique(&remote.0, &remote.1));
            if let Some(target @ (dest, name)) = unique.as_ref() {
                if name == "*" {
                    roots
                        .entry((path.clone(), alias.clone()))
                        .or_default()
                        .push(Space::Module(dest.clone()));
                } else {
                    if !is_type && staged.is_some() {
                        batch.push((alias.clone(), dest.clone(), name.clone()));
                    } else {
                        insert.execute(params![path, alias, dest, name])?;
                    }
                    // Type aliases can lead to public namespaces, but
                    // must not introduce a runtime value binding.
                    if is_type && public.contains(target) {
                        roots
                            .entry((path.clone(), alias.clone()))
                            .or_default()
                            .push(Space::Namespace {
                                file: dest.clone(),
                                name: name.clone(),
                            });
                    }
                }
            }
        }
    }
    drop((type_cache, value_cache, value));
    for path in remaining {
        publish_bindings(db, path, &mut batch)?;
    }
    if resolve_namespaces {
        namespace_calls(db, &exports, spaces, &public)?;
    }
    Ok(QualifiedTypes {
        roots: type_spaces,
        public,
        exports: types,
        cache: HashMap::new(),
    })
}

// A comment-only import or CommonJS require need not have an import
// symbol. Both edit shortcuts need the same dependency closure.
pub const DEPENDENCIES: &str =
    "SELECT path,name FROM symbols WHERE kind='import' AND name LIKE '.%'
     UNION SELECT path,json_extract(name,'$[0]') FROM refs
       WHERE kind='js_target' AND json_extract(name,'$[0]')!=''";

// For standalone declaration-only files there are no new outgoing edges
// to resolve. Before skipping the global pass, prove no surviving import
// or re-export can select an edited file in EITHER manifest. This includes
// initially unresolved imports, extension priority and directory indexes.
pub fn isolated(
    db: &Connection,
    old: &HashMap<String, String>,
    paths: &[String],
    changed: &HashSet<String>,
) -> Res<bool> {
    for p in changed {
        if !matches!(
            language(p),
            Some("typescript" | "tsx" | "javascript" | "jsx")
        ) {
            return Ok(false);
        }
        let outgoing:bool=db.query_row("SELECT EXISTS(SELECT 1 FROM refs WHERE path=?1 AND kind IN ('calls','callback_calls')) OR EXISTS(SELECT 1 FROM symbols WHERE path=?1 AND kind='import')",[p],|r|r.get(0))?;
        if outgoing {
            return Ok(false);
        }
    }
    let before = old.keys().map(String::as_str).collect::<HashSet<_>>();
    let after = paths.iter().map(String::as_str).collect::<HashSet<_>>();
    let mut imports = db.prepare_cached(DEPENDENCIES)?;
    let mut rows = imports.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let name: String = row.get(1)?;
        for manifest in [&before, &after] {
            if target(manifest, &path, &name).is_some_and(|p| changed.contains(p)) {
                return Ok(false);
            }
        }
    }
    Ok(true)
}

// Export a compact, stable file graph in one read transaction. No source
// execution, host package lookup or path traversal outside the manifest.
pub fn file_graph(db: &Connection) -> Res<Value> {
    let mut stmt = db.prepare("SELECT path FROM files ORDER BY path LIMIT 100001")?;
    let labels = stmt
        .query_map([], |r| r.get::<_, String>(0))?
        .collect::<Result<Vec<_>, _>>()?;
    if labels.len() > 100000 {
        return Err("file graph node limit exceeded".into());
    }
    let files: HashSet<_> = labels.iter().map(String::as_str).collect();
    let ids: HashMap<_, _> = labels
        .iter()
        .enumerate()
        .map(|(i, k)| (k.as_str(), i))
        .collect();
    let mut links = std::collections::BTreeSet::new();
    let mut stmt=db.prepare("SELECT path,name,0 FROM symbols WHERE kind='import' AND name LIKE '.%'
        UNION ALL SELECT path,target,1 FROM bindings
        UNION ALL SELECT a.path,b.path,1 FROM edges e JOIN symbols a ON a.id=e.src JOIN symbols b ON b.id=e.dst WHERE e.kind='imports'")?;
    let mut rows = stmt.query([])?;
    while let Some(row) = rows.next()? {
        let path: String = row.get(0)?;
        let dest: String = row.get(1)?;
        let resolved = if row.get::<_, bool>(2)? {
            Some(dest.as_str())
        } else {
            target(&files, &path, &dest)
        };
        if let Some(to) = resolved {
            if path != to {
                links.insert([
                    *ids.get(path.as_str()).ok_or("missing import source")?,
                    *ids.get(to).ok_or("missing import target")?,
                ]);
                if links.len() > 500000 {
                    return Err("file graph edge limit exceeded".into());
                }
            }
        }
    }
    Ok(json!({"labels":labels,"links":links}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn wide_barrel_skips_unrelated_leaves_without_losing_aliases_or_cycles() {
        let mut graph = Exports::default();
        for n in 0..64 {
            let path = format!("leaf{n}");
            graph
                .files
                .entry("root".into())
                .or_default()
                .stars
                .push(path.clone());
            let leaf = graph.files.entry(path).or_default();
            leaf.declare(format!("key{n}"));
            leaf.declare("ambiguous".into());
            leaf.declare("default".into());
        }
        graph.files.get_mut("leaf0").unwrap().stars = vec!["root".into(), "nested".into()];
        graph
            .files
            .entry("nested".into())
            .or_default()
            .declare("deep".into());
        for source in ["leaf1", "leaf2"] {
            graph.reexport(
                (source.into(), "same".into()),
                ("leaf5".into(), "key5".into()),
            );
        }
        graph.reexport(
            ("root".into(), "key8".into()),
            ("leaf5".into(), "key5".into()),
        );
        let mut indexed = graph.clone();
        indexed.index_stars();
        let roots = &indexed.files["root"];
        assert_eq!(roots.star_sources("key6").count(), 2);
        assert_eq!(roots.star_sources("absent").count(), 1);
        // Force a candidate-key collision: leaf3 does not export key6.
        let index = indexed
            .files
            .get_mut("root")
            .unwrap()
            .index
            .as_mut()
            .unwrap();
        index.leaves.push((member_key("key6"), 3));
        index.leaves.sort_unstable();
        for key in [
            "same",
            "key8",
            "key6",
            "deep",
            "absent",
            "default",
            "ambiguous",
            "*",
        ] {
            assert_eq!(
                graph.unique("root", key),
                indexed.unique("root", key),
                "{key}"
            );
        }
        assert_eq!(
            indexed.unique("root", "same"),
            Some(("leaf5".into(), "key5".into()))
        );
        assert_eq!(indexed.unique("root", "ambiguous"), None);
    }
}
