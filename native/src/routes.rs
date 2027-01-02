// Language-specific bindings over the current manifest. No filesystem
// search, package loading or execution of the project being indexed.
use crate::*;

pub fn link(db: &Connection) -> Res<()> {
    // Only explicit header references within a single lexical owner.
    // In colon-style declarations the target distinguishes a base class
    // from an interface. No member copying or runtime dispatch is implied.
    db.execute_batch(
        "WITH candidates AS (
           SELECT r.rowid AS site,r.path,r.src,r.line,t.id AS dst,
             CASE WHEN r.kind='extends' AND a.kind='class' AND t.kind='interface'
                  AND f.lang IN ('kotlin','csharp','swift') THEN 'implements'
                  ELSE r.kind END AS relation
           FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
           JOIN symbols a ON a.id=r.src AND a.path=r.path
           CROSS JOIN symbols t INDEXED BY sym_path ON t.path=r.path AND t.name=r.name
           WHERE f.lang IN ('java','kotlin','swift','csharp','pascal','scala','dart','rust','arkts')
             AND r.kind IN ('extends','implements') AND a.id!=t.id AND a.q!=t.q
             AND substr(a.q,1,length(a.q)-length(a.name))=substr(t.q,1,length(t.q)-length(t.name))
             AND (a.kind='class' AND t.kind IN ('class','interface')
               OR a.kind='interface' AND t.kind='interface' AND r.kind='extends'
               OR f.lang='rust' AND a.kind='trait' AND t.kind='trait' AND r.kind='extends'
               OR f.lang='scala' AND a.kind IN ('class','module') AND t.kind='trait' AND r.kind='extends')
             AND (f.lang!='pascal' OR (
               (SELECT count(*) FROM symbols s WHERE s.path=r.path AND s.name=t.name COLLATE NOCASE)=1
               AND NOT EXISTS (SELECT 1 FROM refs z INDEXED BY refs_path
                 WHERE z.path=t.path AND z.src=t.id AND z.kind='pascal_type'
                   AND (z.name GLOB 'forward *' OR z.name GLOB 'record *'))))
         )
         INSERT INTO edges
         SELECT path,src,min(dst),relation,line,1 FROM candidates
         GROUP BY site HAVING count(*)=1;"
    )?;
    // A reference to a function value is not a call. Require an exact
    // declaration path, and recheck competing overloads on every sync.
    db.execute_batch(
        "INSERT INTO edges
         SELECT r.path,r.src,min(t.id),
                CASE WHEN r.kind='swift_init' THEN 'instantiates' ELSE 'references' END,r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src AND a.path=r.path
         CROSS JOIN symbols t INDEXED BY sym_path ON t.path=r.path AND t.name=r.name
         WHERE f.lang='swift' AND r.kind IN ('swift_value','swift_type','swift_local','swift_alias','swift_init','swift_nested','swift_field')
           AND (r.kind='swift_value' AND t.kind='function' AND t.q=t.name
             OR r.kind='swift_local' AND t.kind='function' AND t.q=a.q||'::'||t.name
             OR r.kind='swift_type' AND t.kind IN ('class','enum','struct') AND t.q=t.name
                AND NOT EXISTS (SELECT 1 FROM refs e INDEXED BY refs_path
                  WHERE e.path=t.path AND e.src=t.id AND e.kind='swift_extension')
             OR r.kind='swift_alias' AND t.kind='type_alias' AND t.q=a.q||'::'||t.name
             OR r.kind='swift_init' AND t.kind='struct' AND t.id=a.id
             OR a.kind='method' AND t.q=substr(a.q,1,length(a.q)-length(a.name))||t.name
                AND (r.kind='swift_nested' AND t.kind IN ('type_alias','class','struct','enum')
                  OR r.kind='swift_field' AND t.kind='field'))
           AND NOT (r.kind='swift_type' AND a.kind='method' AND EXISTS (
             SELECT 1 FROM symbols x INDEXED BY sym_q JOIN files z ON z.path=x.path
             WHERE x.q=substr(a.q,1,length(a.q)-length(a.name))||r.name AND z.lang='swift'
               AND NOT EXISTS (SELECT 1 FROM temp.swift_separate WHERE caller=r.path AND peer=x.path)))
           AND NOT EXISTS (SELECT 1 FROM symbols x INDEXED BY sym_q JOIN files z ON z.path=x.path
             WHERE x.q=t.q AND z.lang='swift' AND x.id!=t.id
               AND NOT EXISTS (SELECT 1 FROM temp.swift_separate WHERE caller=r.path AND peer=x.path)
               AND (r.kind!='swift_local' OR x.path=t.path)
               AND NOT (r.kind='swift_type' AND EXISTS (
                 SELECT 1 FROM refs e INDEXED BY refs_path WHERE e.path=x.path
                   AND e.src=x.id AND e.kind='swift_extension')))
         GROUP BY r.rowid HAVING count(*)=1;"
    )?;
    // A competing receiver, method, or shadowed framework attribute
    // invalidates stored-property dispatch when another Swift file changes.
    db.execute_batch(
        "INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'calls',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src AND a.path=r.path AND a.kind='property'
         CROSS JOIN symbols t INDEXED BY sym_q ON t.q=r.name AND t.path=r.path AND t.kind='method'
         JOIN symbols c ON c.q=substr(t.q,1,instr(t.q,'::')-1) AND c.kind='class' AND c.path=r.path
         WHERE f.lang='swift' AND r.kind='swift_stored'
           AND NOT EXISTS (SELECT 1 FROM symbols x INDEXED BY sym_q JOIN files z ON z.path=x.path
             WHERE x.q IN (t.q,c.q,'State','Observable',substr(a.q,1,instr(a.q,'::')+1)||c.name)
               AND z.lang='swift' AND x.id NOT IN (t.id,c.id)
               AND NOT EXISTS (SELECT 1 FROM temp.swift_separate WHERE caller=r.path AND peer=x.path))
         GROUP BY r.rowid HAVING count(*)=1;"
    )?;
    // Limit a bare call to the declaring owner. Overloads require a
    // separate argument-type resolver: never choose by declaration order.
    db.execute_batch(
        "INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'calls',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src
         CROSS JOIN symbols t INDEXED BY sym_path ON t.path=r.path AND t.name=r.name
         WHERE f.lang IN ('java','csharp','scala','solidity','vbnet','python','swift','dart') AND
           (r.kind='owner_call' OR (r.kind='swift_instance' AND f.lang='swift'
             AND NOT EXISTS (SELECT 1 FROM symbols x INDEXED BY sym_q JOIN files z ON z.path=x.path
               WHERE x.q=t.q AND z.lang='swift' AND x.id!=t.id
                 AND NOT EXISTS (SELECT 1 FROM temp.swift_separate WHERE caller=r.path AND peer=x.path))))
           AND a.kind='method' AND t.kind='method'
           AND substr(a.q,1,length(a.q)-length(a.name))=substr(t.q,1,length(t.q)-length(t.name))
           AND substr(a.q,-length(a.name)-2)='::'||a.name
           AND substr(t.q,-length(t.name)-2)='::'||t.name
           AND NOT EXISTS (SELECT 1 FROM symbols x WHERE x.path=r.path AND x.q=t.q AND x.kind!='method')
         GROUP BY r.rowid HAVING count(*)=1;

         INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'calls',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src
         CROSS JOIN symbols t INDEXED BY sym_q
            ON t.q=substr(a.q,1,instr(a.q,'::')+1)||r.name AND t.path=r.path
         WHERE f.lang='erlang' AND r.kind='calls' AND r.name GLOB '*/[0-9]*'
           AND instr(a.q,'::')>0 AND instr(r.name,':')=0
           AND a.kind='function' AND t.kind='function'
         GROUP BY r.rowid HAVING count(*)=1;

         INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'references',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         CROSS JOIN symbols t INDEXED BY sym_path ON t.path=r.name AND t.kind='file'
         WHERE f.lang='liquid' AND r.kind='references'
           AND (r.name GLOB 'snippets/*.liquid' OR r.name GLOB 'sections/*.liquid')
           AND (r.path NOT GLOB '*/*' OR substr(r.path,1,instr(r.path,'/')-1)
               IN ('sections','snippets','templates','layout','blocks'))
         GROUP BY r.rowid HAVING count(*)=1;",
    )?;
    // ArkUI children are instantiations, not calls to a same-named
    // function. Only local decorated structs supply component evidence.
    db.execute_batch(
        "INSERT INTO edges
         SELECT r.path,r.src,min(child.src),'instantiates',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src
         JOIN refs child ON child.path=r.path AND child.kind='ark_component' AND child.name=r.name
         WHERE f.lang='arkts' AND r.kind IN ('calls','callback_calls')
           AND a.kind='method' AND a.name='build'
           AND EXISTS(SELECT 1 FROM refs host WHERE host.path=r.path AND host.kind='ark_component'
             AND host.name||'::build'=a.q)
           AND (SELECT count(*) FROM symbols t WHERE t.path=r.path AND t.q=r.name)=1
         GROUP BY r.rowid HAVING count(*)=1;

         -- A bare parameterless routine on the right of a scalar
         -- function-result assignment supplies a value, not a pointer.
         INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'calls',r.line,1
         FROM files f CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         JOIN symbols a ON a.id=r.src
         CROSS JOIN symbols t INDEXED BY sym_path ON t.path=r.path AND t.name=substr(r.name,instr(r.name,'}.')+2)
         WHERE f.lang='pascal' AND r.kind='references' AND a.kind='function'
           AND a.q=a.name AND t.q=t.name AND t.kind='function'
           AND r.name='{read='||a.name||'}.'||t.name
           AND lower(a.sig)=lower(t.sig)
           AND lower(a.sig) IN (': integer',': boolean',': string',': double',': byte',': int64')
           AND (SELECT count(*) FROM symbols s WHERE s.path=r.path AND s.name=t.name COLLATE NOCASE)=1
         GROUP BY r.rowid HAVING count(*)=1;"
    )?;
    // Terraform loads one directory as a module. Do not equate equal
    // names in adjacent modules or treat tfvars assignments as definitions.
    let mut refs = db.prepare(
        "SELECT r.path,r.src,r.name,r.line,r.kind FROM files f
         CROSS JOIN refs r INDEXED BY refs_path ON r.path=f.path
         WHERE f.lang='terraform' AND (r.kind='tf_suffix' OR (r.kind IN ('references','tf_selection')
           AND (coalesce(f.error,'')='' OR r.name GLOB 'var.*')))
           AND instr(r.name,':')=0",
    )?;
    let mut targets = db.prepare_cached(
        "SELECT s.path,s.id,coalesce(f.error,''),
           CASE WHEN s.kind='namespace' THEN EXISTS (
             SELECT 1 FROM refs r INDEXED BY refs_path WHERE r.path=s.path
               AND r.src=s.id AND r.kind='tf_config' AND r.name=s.q
           ) END
         FROM symbols s INDEXED BY sym_q
         JOIN files f ON f.path=s.path WHERE s.q=? AND f.lang='terraform'
           AND lower(s.path) NOT GLOB '*.tfvars' AND s.kind=?",
    )?;
    let mut add = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'references',?,1)")?;
    let mut rows = refs.query([])?;
    while let Some(row) = rows.next()? {
        let path = row.get_ref(0)?.as_str()?;
        let address = row.get_ref(2)?.as_str()?;
        // Use the entire address. A data source and a managed resource
        // can share both labels. A module output is not a local output.
        let Some((head, tail)) = address.split_once('.') else {
            continue;
        };
        let kind = match head {
            "var" => "variable",
            "local" => "constant",
            "module" => "module",
            "data" if tail.contains('.') => "class",
            "provider" if row.get_ref(4)?.as_str()? == "tf_selection" => "namespace",
            "provider" | "output" | "data" => continue,
            _ => "class",
        };
        let mut hits = targets.query([address, kind])?;
        let mut target = None;
        while let Some(hit) = hits.next()? {
            if Path::new(hit.get_ref(0)?.as_str()?).parent() != Path::new(path).parent() {
                continue;
            }
            let suffix = row.get_ref(4)?.as_str()? == "tf_suffix";
            let excluded = if suffix {
                hit.get_ref(0)?.as_str()? != path
            } else {
                !hit.get_ref(2)?.as_str()?.is_empty()
            };
            if target.is_some()
                || (head == "provider" && !hit.get::<_, bool>(3)?)
                || (head != "var" && excluded)
                || (head != "var" && hit.get_ref(1)?.as_str()? == row.get_ref(1)?.as_str()?)
            {
                target = None;
                break;
            }
            target = Some(hit.get::<_, String>(1)?);
        }
        if let Some(id) = target {
            add.execute(params![
                path,
                row.get_ref(1)?.as_str()?,
                id,
                row.get::<_, i64>(3)?
            ])?;
        }
    }
    Ok(())
}

fn column_parts(line: &str, column: usize) -> Option<(&str, &str)> {
    let mut units = 0;
    for (at, c) in line.char_indices() {
        if units == column {
            return Some(line.split_at(at));
        }
        units += c.len_utf16();
    }
    None
}

// The pinned walker reduces named and qualified construction to a single
// identifier as well. Never bind a shortened spelling to a local class.
pub fn dart_new(line: &str, column: usize, name: &str) -> bool {
    let Some((_, tail)) = column_parts(line, column) else {
        return false;
    };
    resolve::identifier(name)
        && tail
            .strip_prefix("new")
            .filter(|s| s.starts_with(char::is_whitespace))
            .and_then(|s| s.trim_start().strip_prefix(name))
            .is_some_and(|s| s.trim_start().starts_with('('))
}

// Some upstream walkers collapse super.run(), factory().run() and
// run() to the same spelling. Check the original UTF-16 column before
// treating a bare name as a call on the declaring owner.
pub fn owner_site(line: &str, column: usize, name: &str, path: &str) -> bool {
    if matches!(name, "this" | "super") || !resolve::identifier(name) {
        return false;
    }
    let Some((before, after)) = column_parts(line, column) else {
        return false;
    };
    if path.ends_with(".dart") && after.starts_with('(') {
        // The Dart walker attaches a bare call to its argument selector.
        return before.trim_end().strip_suffix(name).is_some_and(|p| {
            !p.trim_end().ends_with('.')
                && !p.ends_with(|c: char| c.is_alphanumeric() || c == '_' || c == '$')
        });
    }
    if path.ends_with(".swift") || path.ends_with(".py") {
        let Some(tail) = after
            .strip_prefix("self.")
            .or_else(|| before.ends_with("self.").then_some(after))
        else {
            return false;
        };
        return tail
            .strip_prefix(name)
            .is_some_and(|s| s.trim_start().starts_with('('));
    }
    if path.ends_with(".vb") && after.starts_with("()") {
        // The recovered array rank starts at the parentheses.
        return before
            .trim()
            .strip_suffix(name)
            .is_some_and(|p| p.trim().eq_ignore_ascii_case("return"));
    }
    let Some(rest) = after
        .strip_prefix("this.")
        .unwrap_or(after)
        .strip_prefix(name)
    else {
        return false;
    };
    !before.trim_end().ends_with('.') && rest.trim_start().starts_with('(')
}

// An unqualified Dart call can name a function parameter or a method
// even when a top-level function has the same spelling. Keep this fact
// in the file-local raw inputs so incremental resolution uses it too.
pub fn dart_scope(db: &Connection, path: &str) -> Res<()> {
    let mut stmt = db.prepare_cached(
        "SELECT r.rowid,r.name,a.kind,a.sig,EXISTS(
          SELECT 1 FROM symbols m INDEXED BY sym_q
          WHERE m.q=substr(a.q,1,length(a.q)-length(a.name))||r.name AND a.kind='method'
          AND m.path=a.path AND m.kind='method')
         FROM refs r JOIN symbols a ON a.id=r.src WHERE r.path=? AND r.kind='dart_bare'",
    )?;
    let mut rows = stmt.query([path])?;
    let mut updates = Vec::new();
    while let Some(row) = rows.next()? {
        let name = row.get_ref(1)?.as_str()?;
        let sig = row.get_ref(3)?.as_str()?;
        let shadow =
            matches!(row.get_ref(2)?.as_str()?, "function" | "method") && dart_parameter(sig, name);
        let kind = if shadow {
            "dart_scoped"
        } else if row.get::<_, bool>(4)? {
            "owner_call"
        } else {
            "calls"
        };
        updates.push((row.get::<_, i64>(0)?, kind));
    }
    let mut update = db.prepare_cached("UPDATE refs SET kind=? WHERE rowid=?")?;
    for (id, kind) in updates {
        update.execute(params![kind, id])?;
    }
    // A second pass of the walker revisits the same new expression
    // under the file or class. Only the executable owner supplies a site.
    // These are file-local facts: replacing this file replaces every edge.
    db.prepare_cached(
        "INSERT INTO edges
         SELECT r.path,r.src,min(t.id),'instantiates',r.line,0
         FROM refs r JOIN symbols a ON a.id=r.src AND a.path=r.path
         JOIN symbols t ON t.path=r.path AND t.q=r.name
         WHERE r.path=? AND r.kind='dart_local_new' AND a.kind IN ('function','method')
           AND r.line BETWEEN a.start AND a.end
         GROUP BY r.rowid HAVING count(*)=1 AND min(t.kind)='class'",
    )?
    .execute([path])?;
    Ok(())
}

// In "Holder h", Holder is a type, not a local. Ignore inner arguments
// in callback types and reject unfamiliar optional/default syntax.
fn dart_parameter(sig: &str, name: &str) -> bool {
    let Some((_, args)) = sig.split_once('(') else {
        return false;
    };
    let mut depth = 0;
    let mut start = 0;
    for (i, c) in args.char_indices() {
        match c {
            '(' | '<' => depth += 1,
            ')' | '>' if depth > 0 => depth -= 1,
            ',' | ')' if depth == 0 => {
                if args[start..i].split_whitespace().next_back() == Some(name) {
                    return true;
                }
                if c == ')' {
                    break;
                }
                start = i + 1;
            }
            '=' | '[' | '{' | '"' | '\'' => return false,
            _ => (),
        }
    }
    false
}

#[test]
fn dart_binders_are_not_types_or_nested_names() {
    assert!(!dart_parameter("int (Holder h, Report r)", "Holder"));
    assert!(!dart_parameter("int (int Function(int f, int x) g)", "f"));
    assert!(dart_parameter("int (int Function(int f, int x) g)", "g"));
}

pub fn components(db: &Connection, path: &str, source: &str) -> Res<()> {
    let lines = source.lines().collect::<Vec<_>>();
    let mut defs = db.prepare_cached(
        "SELECT id,name,start FROM symbols WHERE path=? AND kind='struct' AND q=name",
    )?;
    let mut rows = defs.query([path])?;
    let mut add = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'ark_component',?)")?;
    while let Some(row) = rows.next()? {
        let start = row.get::<_, usize>(2)?;
        if let Some(tail) = lines.get(start.saturating_sub(1)..) {
            if tail
                .iter()
                .map(|l| l.trim())
                .take_while(|l| l.starts_with('@'))
                .any(|l| matches!(l, "@Component" | "@ComponentV2"))
            {
                add.execute(params![
                    path,
                    row.get_ref(0)?.as_str()?,
                    row.get_ref(1)?.as_str()?,
                    start
                ])?;
            }
        }
    }
    Ok(())
}
