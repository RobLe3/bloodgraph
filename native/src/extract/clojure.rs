//! Static Clojure forms only. Never invoke a reader, expand a macro or load a lib.
use super::*;
use std::collections::{BTreeMap, BTreeSet};
use tree_sitter::Node;

fn values(n: Node<'_>) -> Vec<Node<'_>> {
    let mut cursor = n.walk();
    n.children_by_field_name("value", &mut cursor).collect()
}

fn symbol<'s>(n: Node<'_>, src: &'s str) -> Option<&'s str> {
    (n.kind() == "sym_lit" && n.child_by_field_name("namespace").is_none())
        .then(|| n.child_by_field_name("name"))
        .flatten()
        .map(|name| &src[name.byte_range()])
}

#[derive(Default)]
struct Imports<'a> {
    aliases: BTreeMap<&'a str, Option<&'a str>>,
    refers: BTreeMap<&'a str, Option<&'a str>>,
}

fn bind<'a>(table: &mut BTreeMap<&'a str, Option<&'a str>>, key: &'a str, lib: &'a str) {
    table
        .entry(key)
        .and_modify(|slot| {
            if *slot != Some(lib) {
                *slot = None;
            }
        })
        .or_insert(Some(lib));
}

impl<'a> Imports<'a> {
    fn require(&mut self, form: Node<'_>, src: &'a str) {
        let clause = values(form);
        let Some((head, libs)) = clause.split_first() else {
            return;
        };
        if &src[head.byte_range()] != ":require" {
            return;
        }
        for item in libs {
            let parts = values(*item);
            let Some((name, options)) = parts.split_first() else {
                continue;
            };
            let Some(lib) = symbol(*name, src) else {
                continue;
            };
            if item.kind() != "vec_lit"
                || options.len() % 2 != 0
                || options
                    .chunks_exact(2)
                    .any(|p| !matches!(&src[p[0].byte_range()], ":as" | ":refer"))
            {
                continue;
            }
            bind(&mut self.aliases, lib, lib);
            for opt in options.chunks_exact(2) {
                if &src[opt[0].byte_range()] == ":as" {
                    if let Some(alias) = symbol(opt[1], src) {
                        bind(&mut self.aliases, alias, lib);
                    }
                } else if opt[1].kind() == "vec_lit" {
                    for value in values(opt[1]) {
                        if let Some(name) = symbol(value, src) {
                            bind(&mut self.refers, name, lib);
                        }
                    }
                }
            }
        }
    }
}

struct Unit<'a> {
    db: &'a Connection,
    src: &'a str,
    path: &'a str,
    ns: &'a str,
    imports: Imports<'a>,
}

impl<'a> Unit<'a> {
    fn body(&self, id: &str, forms: &[Node<'_>]) -> Res<()> {
        let Some((params, body)) = forms.split_first() else {
            return Ok(());
        };
        if params.kind() != "vec_lit" {
            return Ok(());
        }
        let Some(mut hidden) = values(*params)
            .into_iter()
            .map(|n| symbol(n, self.src))
            .collect::<Option<BTreeSet<_>>>()
        else {
            return Ok(());
        };
        // Use explicit scope events so wide forms don't copy the binding set.
        enum Event<'a, 't> {
            Visit(Node<'t>),
            Bind(&'a str),
            Leave(Vec<&'a str>),
        }
        use Event::*;
        let mut stack: Vec<_> = body.iter().rev().copied().map(Visit).collect();
        let mut emit = self
            .db
            .prepare_cached("INSERT INTO refs VALUES(?,?,?,?,?)")?;
        while let Some(event) = stack.pop() {
            let n = match event {
                Visit(n) => n,
                Bind(name) => {
                    hidden.insert(name);
                    continue;
                }
                Leave(names) => {
                    for name in names {
                        hidden.remove(name);
                    }
                    continue;
                }
            };
            if !matches!(n.kind(), "list_lit" | "vec_lit" | "map_lit" | "set_lit") {
                continue;
            }
            let items = values(n);
            if n.kind() != "list_lit" {
                stack.extend(items.into_iter().rev().map(Visit));
                continue;
            }
            let Some((first, args)) = items.split_first() else {
                continue;
            };
            if first.kind() != "sym_lit" {
                continue;
            }
            let word = &self.src[first.byte_range()];
            match word.strip_prefix("clojure.core/").unwrap_or(word) {
                "comment" | "quote" | "var" | "fn" | "fn*" | "letfn" | "defn" | "defmacro"
                | "for" | "doseq" | "binding" | "with-redefs" | "if-let" | "when-let"
                | "if-some" | "when-some" | "->" | "->>" | "as->" | "some->" | "some->>" => {
                    continue
                }
                "let" | "let*" | "loop" => {
                    let Some((bindings, rest)) = args.split_first() else {
                        continue;
                    };
                    if bindings.kind() != "vec_lit" {
                        continue;
                    }
                    let entries = values(*bindings);
                    if entries.len() % 2 != 0 {
                        continue;
                    }
                    let Some(names) = entries
                        .chunks_exact(2)
                        .map(|pair| symbol(pair[0], self.src))
                        .collect::<Option<Vec<_>>>()
                    else {
                        continue;
                    };
                    stack.push(Leave(
                        names
                            .iter()
                            .copied()
                            .filter(|name| !hidden.contains(name))
                            .collect(),
                    ));
                    stack.extend(rest.iter().rev().copied().map(Visit));
                    for (pair, name) in entries.chunks_exact(2).zip(names).rev() {
                        // Initializers see previous locals, not their own new binding.
                        stack.push(Bind(name));
                        stack.push(Visit(pair[1]));
                    }
                    continue;
                }
                _ => {}
            }
            stack.extend(args.iter().rev().copied().map(Visit));
            if hidden.contains(word) || first.child_by_field_name("meta").is_some() {
                continue;
            }
            let (lib, name) = if let Some((prefix, name)) = word.split_once('/') {
                let Some(Some(lib)) = self.imports.aliases.get(prefix) else {
                    continue;
                };
                (*lib, name)
            } else {
                match self.imports.refers.get(word) {
                    Some(None) => continue,
                    Some(Some(lib)) => (*lib, word),
                    None => (self.ns, word),
                }
            };
            let kind = if lib == self.ns {
                "clj_local"
            } else {
                "clj_external"
            };
            emit.execute(params![
                self.path,
                id,
                format!("{lib}/{name}"),
                kind,
                first.start_position().row + 1
            ])?;
        }
        Ok(())
    }
}

fn column(n: Node<'_>, src: &str, end: bool) -> usize {
    let (at, p) = if end {
        (n.end_byte(), n.end_position())
    } else {
        (n.start_byte(), n.start_position())
    };
    src[at - p.column..at].encode_utf16().count()
}

pub(super) fn store(db: &Connection, path: &str, src: &str) -> Res<String> {
    let mut parser = tree_sitter::Parser::new();
    parser.set_language(&tree_sitter_clojure_orchard::LANGUAGE.into())?;
    let tree = parser.parse(src, None).ok_or("Clojure parser stopped")?;
    let root = tree.root_node();
    let file = format!("file:{path}");
    put(
        db,
        false,
        path,
        &file,
        "file",
        path,
        path,
        1,
        root.end_position().row + 1,
        0,
        0,
        "",
        false,
    )?;
    let mut unit = Unit {
        db,
        src,
        path,
        ns: "user",
        imports: Imports::default(),
    };
    let mut cursor = root.walk();
    for n in root.named_children(&mut cursor) {
        if n.kind() != "list_lit" {
            continue;
        }
        let parts = values(n);
        let [head, decl, rest @ ..] = parts.as_slice() else {
            continue;
        };
        let Some(name) = symbol(*decl, src) else {
            continue;
        };
        let keyword = &src[head.byte_range()];
        if keyword == "ns" {
            unit.ns = name;
            unit.imports = Imports::default();
            for clause in rest {
                unit.imports.require(*clause, src);
            }
            continue;
        }
        if !matches!(keyword, "defn" | "defn-") {
            continue;
        }
        let Some(pos) = rest
            .iter()
            .position(|v| matches!(v.kind(), "vec_lit" | "list_lit"))
        else {
            continue;
        };
        let q = format!("{}/{name}", unit.ns);
        let hash = digest(format!("{path}:{}:{q}", n.start_byte()).as_bytes());
        let id = format!("function:{}", &hash[..32]);
        let line = n.start_position().row + 1;
        let public = keyword == "defn"
            && decl.child_by_field_name("meta").is_none()
            && !rest[..pos].iter().any(|v| v.kind() == "map_lit");
        put(
            db,
            false,
            path,
            &id,
            "function",
            name,
            &q,
            line,
            n.end_position().row + 1,
            column(n, src, false),
            column(n, src, true),
            &src[n.start_byte()..decl.end_byte()],
            public,
        )?;
        db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
            .execute(params![path, file, id, line])?;
        if root.has_error() {
            continue;
        }
        if rest[pos].kind() == "vec_lit" {
            unit.body(&id, &rest[pos..])?;
        } else {
            for arity in &rest[pos..] {
                if arity.kind() == "list_lit" {
                    unit.body(&id, &values(*arity))?;
                }
            }
        }
    }
    Ok(if root.has_error() {
        "Clojure syntax tree contains errors; partial results".into()
    } else {
        String::new()
    })
}

pub(crate) fn link(db: &Connection) -> Res<()> {
    // External loads require a matching namespace and a unique project
    // classpath candidate, even if a competing file failed to parse.
    db.execute_batch("WITH sites AS (
        SELECT r.rowid site,r.*,
          replace(replace(substr(r.name,1,instr(r.name,'/')-1),'.','/'),'-','_')||'.clj' AS rel
        FROM refs r WHERE kind IN ('clj_local','clj_external')
    )
    INSERT INTO edges
    SELECT r.path,r.src,s.id,'calls',r.line,1 FROM sites r
    JOIN symbols s ON s.q=r.name AND s.kind='function'
    JOIN files f ON f.path=s.path AND f.lang='clojure' AND f.error=''
    WHERE (r.kind='clj_local' AND r.path=s.path OR
        r.kind='clj_external' AND s.exported=1 AND s.path IN (r.rel,'src/'||r.rel)
        AND NOT EXISTS (SELECT 1 FROM files x WHERE x.path IN (r.rel,'src/'||r.rel) AND x.path<>s.path))
    AND NOT EXISTS (SELECT 1 FROM symbols d WHERE d.q=s.q AND d.path=s.path AND d.id<>s.id);")?;
    Ok(())
}
