// SQLite and kernel adapter. Query policy and presentation belong to the Blood client.
mod ancestry;
mod bridge;
mod c_linkage;
mod component;
mod context;
mod dart;
mod delphi;
mod pascal;
mod dispatch;
mod dotnet;
mod evidence;
mod extract;
mod jsdoc;
mod leaf;
mod listing;
mod lua;
mod modules;
mod namespace_alias;
mod next;
mod node;
mod objc;
mod php;
mod python;
mod r_env;
mod resolve;
mod routes;
mod ruby;
mod rust;
mod snapshot;
mod solidity;
mod workspace;
use rusqlite::{params, Connection, OpenFlags};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::HashSet,
    fs,
    path::{Component, Path},
};
type Res<T> = Result<T, Box<dyn std::error::Error>>;
const INDEX_VERSION: i32 = 148;
const FIRST_OWNED_INDEX: i32 = 59;
const SCHEMA: &str = concat!(
    include_str!("schema.sql"),
    include_str!("indexes.sql"),
    include_str!("search.sql")
);
const LIMIT: u64 = 4 * 1024 * 1024;
fn language(p: &str) -> Option<&'static str> {
    match p.rsplit_once('.')?.1 {
        "ts" | "mts" | "cts" => Some("typescript"),
        "tsx" => Some("tsx"),
        "js" | "cjs" | "mjs" => Some("javascript"),
        "jsx" => Some("jsx"),
        "py" => Some("python"),
        "ml" | "mli" => Some("ocaml"),
        "sh" | "bash" => Some("bash"),
        "f90" | "f95" | "f03" | "f08" | "f18" | "F90" | "F95" | "F03" | "F08" | "F18" => Some("fortran"),
        "ex" | "exs" => Some("elixir"),
        "fs" => Some("fsharp"),
        "hs" => Some("haskell"),
        "jl" => Some("julia"),
        "zig" => Some("zig"),
        "clj" => Some("clojure"),
        "pm" | "pl" => Some("perl"),
        "tcl" => Some("tcl"),
        "go" => Some("go"),
        "java" => Some("java"),
        "ets" => Some("arkts"),
        "cs" => Some("csharp"),
        "cshtml" | "razor" => Some("razor"),
        "php" => Some("php"),
        "c" | "h" => Some("c"),
        "cpp" | "hpp" | "cc" | "cuh" | "cu" | "metal" => Some("cpp"),
        "m" | "mm" => Some("objc"),
        "swift" => Some("swift"),
        "kt" | "kts" => Some("kotlin"),
        "scala" | "sc" => Some("scala"),
        "dart" => Some("dart"),
        "svelte" => Some("svelte"),
        "vue" => Some("vue"),
        "astro" => Some("astro"),
        "liquid" => Some("liquid"),
        "pas" | "dpr" | "dpk" | "lpr" | "dfm" | "fmx" => Some("pascal"),
        "lua" => Some("lua"),
        "luau" => Some("luau"),
        "R" | "r" => Some("r"),
        "cfc" | "cfm" => Some("cfml"),
        "cfs" => Some("cfscript"),
        "cbl" | "cob" | "cpy" | "CPY" => Some("cobol"),
        "vb" => Some("vbnet"),
        "erl" | "hrl" | "escript" | "app" => Some("erlang"),
        "src" if p.ends_with(".app.src") => Some("erlang"),
        "sol" => Some("solidity"),
        "tf" | "tfvars" | "tofu" => Some("terraform"),
        "nix" => Some("nix"),
        "rb" => Some("ruby"),
        "rs" => Some("rust"),
        "blood" if !["package.blood", "workspace.blood"].contains(&p.rsplit('/').next()?) => {
            Some("blood")
        }
        _ => None,
    }
}
fn detected(p: &str, text: &str) -> Option<&'static str> {
    if !p.ends_with(".h") {
        return language(p);
    }
    // Disambiguate common header constructs without using comments or
    // quoted strings as evidence. Plain declarations default to C.
    use regex::Regex;
    use std::sync::LazyLock;
    static COMMENTS: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r#"(?s:/\*.*?\*/)|//[^\n]*|"(?:[^"\\]|\\.)*""#).unwrap());
    static CPP: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"\b(namespace\s*\w*\s*\{|class\s+(?:[A-Z_]+\s+)?\w+\s*(?:final\s*)?[:{]|template\s*<|struct\s+\w+\s*:\s*\w|virtual\s+\w|using\s+(?:namespace\b|\w+\s*=)|(?:private|protected|public)\s*:)").unwrap()
    });
    static OBJC: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"@(interface|implementation|protocol|synthesize)\b").unwrap());
    let prefix = text.chars().take(8192).collect::<String>();
    let sample = COMMENTS.replace_all(&prefix, " ");
    Some(if CPP.is_match(&sample) {
        "cpp"
    } else if OBJC.is_match(&sample) {
        "objc"
    } else {
        "c"
    })
}
fn digest(data: &[u8]) -> String {
    format!("{:x}", Sha256::digest(data))
}
fn read_source(root: &Path, path: &str, buf: &mut String) -> Res<()> {
    use std::io::Read;
    let p = Path::new(path);
    if p.components().any(|c| !matches!(c, Component::Normal(_)))
        || p.canonicalize()? != root.join(p)
    {
        return Err("invalid or oversized source".into());
    }
    let meta = p.metadata()?;
    if !meta.is_file() || meta.len() > LIMIT {
        return Err("invalid or oversized source".into());
    }
    // A concurrent replacement can outgrow the metadata we just checked.
    buf.clear();
    buf.reserve(meta.len() as usize);
    if fs::File::open(p)?.take(LIMIT + 1).read_to_string(buf)? as u64 > LIMIT {
        return Err("invalid or oversized source".into());
    }
    Ok(())
}

fn source(path: &str) -> Res<String> {
    let mut buf = String::new();
    read_source(&std::env::current_dir()?, path, &mut buf)?;
    Ok(buf)
}
fn discover() -> Res<(Vec<String>, HashSet<String>, workspace::Entries)> {
    let mut metadata = HashSet::new();
    let mut frameworks = HashSet::new();
    let mut paths = Vec::new();
    let walker = ignore::WalkBuilder::new(".")
        .require_git(false)
        .git_global(false)
        .parents(false)
        .filter_entry(|e| {
            // A linked worktree has a .git file, a nested repository a directory.
            if e.depth() > 0
                && e.file_type().is_some_and(|t| t.is_dir())
                && e.path().join(".git").exists()
            {
                return false;
            }
            !matches!(
                e.file_name().to_str(),
                Some(
                    "target"
                        | "node_modules"
                        | "dist"
                        | "vendor-cache"
                        | ".bloodgraph"
                        | ".codegraph"
                        | ".git"
                        | ".build"
                )
            )
        })
        .build();
    for entry in walker {
        let e = entry?;
        if !e.file_type().is_some_and(|t| t.is_file()) {
            continue;
        }
        let p = e
            .path()
            .strip_prefix(".")?
            .to_str()
            .ok_or("non-UTF8 path")?;
        if workspace::metadata(p) {
            metadata.insert(p.to_owned());
        }
        if next::activates(p) {
            frameworks.insert(p.rsplit_once('/').map_or("", |(dir, _)| dir).to_owned());
        }
        if language(p).is_some() {
            paths.push(p.to_owned());
        }
    }
    paths.sort();
    let entries = workspace::derive(&paths, &metadata)?;
    Ok((paths, frameworks, entries))
}
// Single ordered writer. A lane can get ahead by at most eight small
// results (1 MiB of payload). For larger results wait until the writer
// takes ownership before parsing more. Drop both channels on rollback.
fn load(
    paths: &[String],
    full: bool,
    mut visit: impl FnMut(&String, extract::Parsed) -> Res<()>,
) -> Res<()> {
    let count = if full && paths.len() >= 32 {
        std::thread::available_parallelism()
            .map_or(1, usize::from)
            .saturating_sub(1)
            .min(3)
    } else {
        0
    };
    if count == 0 {
        for p in paths {
            visit(p, extract::Parsed::read(p)?)?;
        }
        return Ok(());
    }
    std::thread::scope(|scope| {
        let mut receivers = Vec::new();
        for offset in 0..count {
            let (send, recv) = std::sync::mpsc::sync_channel(8);
            let (resume, wait) = std::sync::mpsc::sync_channel(0);
            std::thread::Builder::new()
                .stack_size(8 * 1024 * 1024)
                .spawn_scoped(scope, move || {
                    for p in paths.iter().skip(offset).step_by(count) {
                        let parsed = extract::Parsed::read(p).map(|file| file.prepare(p));
                        let large = parsed.as_ref().map_or(true, |r| r.retained() > 128 * 1024);
                        if send.send((parsed, large)).is_err() || (large && wait.recv().is_err()) {
                            break;
                        }
                    }
                })?;
            receivers.push((recv, resume));
        }
        for (i, p) in paths.iter().enumerate() {
            let (recv, resume) = &receivers[i % count];
            let (parsed, large) = recv.recv()?;
            if large {
                resume.send(())?;
            }
            visit(p, parsed?)?;
        }
        Ok(())
    })
}

fn index(tx: rusqlite::Transaction<'_>, full: bool, automatic: bool) -> Res<Value> {
    // Defer secondary indexes and FTS only for an empty database. Rebuilds,
    // imports and updates retain their triggers and existing reader snapshots.
    let fresh = full
        && !tx.query_row("SELECT EXISTS(SELECT 1 FROM sqlite_schema)", [], |r| {
            r.get::<_, bool>(0)
        })?;
    if fresh {
        tx.execute_batch("PRAGMA cache_size=-32768;")?;
        tx.execute_batch(include_str!("schema.sql"))?;
    } else {
        tx.execute_batch(SCHEMA)?;
    }
    if !tx.query_row(
        "SELECT EXISTS(SELECT 1 FROM pragma_table_info('symbols') WHERE name='end_col')",
        [],
        |row| row.get::<_, bool>(0),
    )? {
        tx.execute_batch("ALTER TABLE symbols ADD COLUMN end_col INTEGER NOT NULL DEFAULT 0")?;
    }
    if tx.pragma_query_value(None, "user_version", |r| r.get::<_, i32>(0))? != INDEX_VERSION {
        record_project(&tx)?;
    }
    tx.pragma_update(None, "user_version", INDEX_VERSION)?;
    let old: std::collections::HashMap<String, String> = tx
        .prepare("SELECT path,hash FROM files")?
        .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?
        .collect::<Result<_, _>>()?;
    let imported: bool = tx.query_row(
        "SELECT EXISTS(SELECT 1 FROM sqlite_schema WHERE name='imported_snapshot')",
        [],
        |row| row.get(0),
    )?;
    if automatic && imported {
        return Err("snapshot is stale; run sync explicitly".into());
    }
    let full = full || imported;
    if imported {
        tx.execute_batch("DROP TABLE imported_snapshot;")?;
    }
    let (paths, roots, entries) = discover()?;
    let remap = workspace::stored(&tx)? != entries;
    if remap {
        workspace::replace(&tx, &entries)?;
    }
    let mut changed = HashSet::new();
    let mut snapshot = false;
    load(&paths, full, |p, mut parsed| {
        let lang = parsed.lang;
        let hash = std::mem::take(&mut parsed.hash);
        if !full && !hash.is_empty() && old.get(p) == Some(&hash) {
            return Ok(());
        }
        changed.insert(p.clone());
        let reuse = !full
            && old.contains_key(p)
            && matches!(lang, "typescript" | "tsx" | "javascript" | "jsx");
        if reuse
            && changed.len() == 1
            && paths.len() > 32
            && paths.len() == old.len()
            && !remap
            && entries.is_empty()
            && roots.is_empty()
            && matches!(lang, "typescript" | "tsx")
        {
            snapshot = leaf::snapshot(&tx, p)?;
        }
        if !fresh {
            forget(&tx, p, reuse)?;
        }
        tx.execute_batch("SAVEPOINT unit")?;
        let error = match parsed.store(&tx, p, reuse) {
            Ok(diagnostic) => diagnostic,
            Err(e) => {
                tx.execute_batch("ROLLBACK TO unit")?;
                if e.is::<rusqlite::Error>() {
                    return Err(e);
                }
                if reuse {
                    // A failed parse must not retain declarations from the old file.
                    tx.execute("DELETE FROM symbols WHERE path=?", [p])?;
                }
                e.to_string()
            }
        };
        tx.execute_batch("RELEASE unit")?;
        tx.execute(
            "INSERT INTO files VALUES(?,?,?,?)",
            params![p, hash, lang, error],
        )?;
        Ok(())
    })?;
    if fresh {
        // Typed dispatch needs sym_q and refs_path while parsing.
        // Build the remaining lookup indexes before global resolution.
        tx.execute_batch(include_str!("indexes.sql"))?;
        tx.execute_batch(include_str!("search.sql"))?;
        tx.execute_batch("INSERT INTO terms(terms) VALUES('rebuild');")?;
    }
    for p in old.keys() {
        if paths.binary_search(p).is_err() {
            forget(&tx, p, false)?;
            changed.insert(p.clone());
        }
    }
    // Workspace imports are not part of the relative-component closure.
    if full
        || remap
        || (!entries.is_empty() && !changed.is_empty())
        || (!changed.is_empty()
            && !modules::isolated(&tx, &old, &paths, &changed)?
            && !component::refresh(&tx, &old, &paths, &changed)?)
    {
        let lexical_only =
            snapshot && changed.len() == 1 && leaf::eligible(&tx, changed.iter().next().unwrap())?;
        if lexical_only {
            resolve::refresh_leaf(&tx, &paths, &changed)?;
        } else {
            resolve::refresh(&tx, &paths, full, &changed)?
        }
    }
    if snapshot {
        tx.execute_batch("DROP TABLE temp.before_symbols; DROP TABLE temp.before_edges;
         DROP TABLE temp.before_refs; DROP TABLE temp.before_static_members; DROP TABLE IF EXISTS temp.leaf_ids;")?;
    }
    let previous = next::stored(&tx)?;
    if roots != previous || (!roots.is_empty() && (full || remap || !changed.is_empty())) {
        next::refresh(
            &tx,
            &paths,
            &roots,
            full || remap || roots != previous,
            &changed,
        )?;
    }
    let mut report = status(&tx)?;
    if automatic && report["incomplete"] != 0 {
        return Err("cannot automatically commit incomplete index".into());
    }
    report["changed"] = json!(changed.len());
    tx.commit()?;
    Ok(report)
}
fn forget(db: &Connection, p: &str, retain_symbols: bool) -> Res<()> {
    for table in [
        "edges",
        "refs",
        "static_members",
        "symbols",
        "files",
        "bindings",
    ] {
        if retain_symbols && table == "symbols" {
            continue;
        }
        db.prepare_cached(&format!("DELETE FROM {table} WHERE path=?"))?
            .execute([p])?;
    }
    Ok(())
}
fn status(db: &Connection) -> Res<Value> {
    let n = |s: &str| db.query_row(s, [], |r| r.get::<_, i64>(0));
    let mut result = json!({
        "files":n("SELECT count(*) FROM files")?,
        "symbols":n("SELECT count(*) FROM symbols")?,
        "calls":n("SELECT count(*) FROM edges WHERE kind IN ('calls','callback_calls')")?,
        "incomplete":n("SELECT count(*) FROM files WHERE error<>''")?
    });
    if n("SELECT EXISTS(SELECT 1 FROM files WHERE lang='python')")? != 0 {
        result["callCoverage"] = json!({
            "exhaustive": false,
            "warning": "Python calls may be unresolved. An empty caller list does not prove non-use."
        });
    }
    if n("SELECT count(*) FROM sqlite_schema WHERE name='imported_snapshot'")? != 0 {
        result["origin"] = json!("codegraph");
        result["next_sync"] = json!("full rebuild");
    } else if let Some(coverage) = result.get_mut("callCoverage") {
        coverage["unresolvedPythonImportCalls"] =
            json!(n("SELECT unresolved FROM python_coverage WHERE slot=1")?);
    }
    Ok(result)
}
// Explicit CLI scan only. Use the same eligibility, metadata and byte
// checks as sync, never infer deletions from an unreadable directory.
fn pending_status(db: &Connection) -> Res<Value> {
    use rusqlite::OptionalExtension;
    let mut report = status(db)?;
    let (paths, roots, entries) = discover()?;
    let root = std::env::current_dir()?;
    let mut buf = String::new();
    let mut added = 0usize;
    let mut modified = 0usize;
    let mut lookup = db.prepare("SELECT hash FROM files WHERE path=?")?;
    for path in &paths {
        read_source(&root, path, &mut buf)
            .map_err(|e| format!("cannot verify source {path:?}: {e}"))?;
        let old: Option<String> = lookup.query_row([path], |row| row.get(0)).optional()?;
        match old {
            None => added += 1,
            Some(hash) if hash != digest(buf.as_bytes()) => modified += 1,
            _ => {}
        }
    }
    let previous: usize = db.query_row("SELECT count(*) FROM files", [], |r| r.get(0))?;
    report["pendingChanges"] = json!({
        "added": added, "modified": modified, "removed": previous - (paths.len() - added)
    });
    report["resolutionChanged"] =
        json!(workspace::stored(db)? != entries || next::stored(db)? != roots);
    Ok(report)
}

// The only name index has NOCASE collation. Use it to find candidates
// and keep the binary equality check: scan and Scan are different names.
const EXACT: &str = "((s.name=?1 COLLATE NOCASE AND s.name=?1) OR s.id=?1 OR s.q=?1)";

#[test]
fn exact_anchor_uses_indexes() {
    let db = Connection::open_in_memory().unwrap();
    db.execute_batch(SCHEMA).unwrap();
    let mut stmt = db
        .prepare(&format!(
            "EXPLAIN QUERY PLAN SELECT s.id FROM symbols s WHERE {EXACT}"
        ))
        .unwrap();
    let steps = stmt
        .query_map(["scan"], |r| r.get::<_, String>(3))
        .unwrap()
        .collect::<Result<Vec<_>, _>>()
        .unwrap();
    assert!(steps.iter().any(|s| s.contains("sym_name")), "{steps:?}");
    assert!(!steps.iter().any(|s| s.starts_with("SCAN ")), "{steps:?}");
}

struct Selection<'a> {
    path: &'a str,
    line: u32,
    code: bool,
    direct: bool,
    kind: &'a str,
    depth: u32,
    limit: u32,
    offset: u32,
}
impl Default for Selection<'_> {
    fn default() -> Self {
        Self {
            path: "",
            line: 0,
            code: true,
            direct: false,
            kind: "",
            depth: 3,
            limit: 100,
            offset: 0,
        }
    }
}
fn rows(db: &Connection, op: &str, q: &str, verified: &mut node::Verified) -> Res<Value> {
    let opts = Selection {
        limit: if matches!(op, "query" | "explore") {
            64
        } else {
            100
        },
        ..Default::default()
    };
    rows_filtered(db, op, q, opts, verified)
}
fn rows_filtered(
    db: &Connection,
    op: &str,
    q: &str,
    opts: Selection<'_>,
    verified: &mut node::Verified,
) -> Res<Value> {
    let projection = "SELECT s.id,s.kind,s.name,s.q,s.path,s.start,s.end,s.col,s.end_col,
        (SELECT count(DISTINCT e.src) FROM edges e WHERE e.dst=s.id AND e.kind IN ('calls','callback_calls') AND e.src<>s.id) AS fan_in,
        count(*) OVER (),
        CASE WHEN s.kind='method' THEN EXISTS(
          SELECT 1 FROM edges c JOIN symbols owner ON c.src=owner.id
          WHERE c.dst=s.id AND c.kind='contains' AND owner.kind='interface'
        ) ELSE 0 END AS interface_member";
    let filter = "s.kind NOT IN ('file','import','export','module')";
    let query=match op{
        "handlers"|"navigates"=>{
            let relationship=if op=="handlers" {"s.kind='route' AND e.kind IN ('calls','references')"}else{"e.kind='navigates'"};
            format!("{projection} FROM symbols s WHERE s.id IN (
                SELECT e.dst FROM edges e JOIN symbols s ON e.src=s.id
                WHERE {relationship} AND {EXACT})
                ORDER BY s.path,s.start,s.col,s.id LIMIT 100")
        },
        "providers"|"fails"=>{
            let kinds=if op=="providers" {"'provides','default_layer'"} else {"'fails'"};
            format!("{projection} FROM symbols s WHERE s.id IN (
                SELECT e.dst FROM edges e JOIN symbols s ON e.src=s.id
                WHERE e.kind IN ({kinds}) AND {EXACT})
                ORDER BY s.path,s.start,s.col,s.id LIMIT 100")
        },
        "implementations"|"needs"=>{
            let (a,b,kind)=if op=="needs"{("src","dst","needs")}else{("dst","src","implements")};
            format!("{projection} FROM symbols s WHERE s.id IN (
                SELECT e.{b} FROM edges e JOIN symbols s ON e.{a}=s.id
                WHERE e.kind='{kind}' AND {EXACT})
                ORDER BY s.path,s.start,s.col,s.id LIMIT 100")
        },
        "callers"|"callees"=>{
            let (a,b)=if op=="callees"{("src","dst")}else{("dst","src")};
            let edge=if opts.direct {"e.kind='calls'"} else {"e.kind IN ('calls','callback_calls')"};
            // Exclude only the current symbol's self-edge. A wrapper
            // can delegate to another definition with the same name.
            // Within a relationship tier, page external neighbors before
            // links inside the seed set so those links don't evict callers.
            // The same predicate works on either alias. Test it against
            // the selected endpoint instead of building a second ID set.
            let selected = format!("{EXACT} AND (?2='' OR s.path=?2) AND (?5=0 OR s.start=?5)");
            format!("WITH neighbors AS (
                SELECT e.{b} id,min(e.kind='callback_calls') via,
                       min(2*(e.kind='callback_calls')+(e.derived=3)) priority
                FROM symbols s JOIN edges e ON e.{a}=s.id AND {edge}
                WHERE {selected} AND e.{b}<>s.id GROUP BY e.{b})
              {projection},r.via FROM symbols s JOIN neighbors r ON r.id=s.id
              ORDER BY r.via,({selected}),r.priority,s.path,s.start,s.col,s.id LIMIT ?3 OFFSET ?4")
        },
        "impact"=>{
            let depth=opts.depth;
            format!("WITH RECURSIVE reach(id,d,via) AS (SELECT s.id,0,0 FROM symbols s WHERE {EXACT} AND (?2='' OR s.path=?2) UNION SELECT e.src,r.d+1,max(r.via,e.kind='callback_calls') FROM reach r JOIN edges e ON e.dst=r.id AND e.kind IN ('calls','callback_calls') WHERE r.d<{depth})
              {projection},r.via FROM symbols s JOIN (SELECT id,min(via) via FROM reach GROUP BY id HAVING min(d)>0) r ON r.id=s.id ORDER BY s.path,s.start,s.col,s.id LIMIT ?3 OFFSET ?4")
        },
        "node"=>format!("{projection} FROM symbols s WHERE {EXACT} AND (?2='' OR s.path=?2) AND (?3=0 OR ?3 BETWEEN s.start AND s.end) ORDER BY s.path,s.start,s.col,s.id LIMIT 50"),
        "query"|"explore"=>format!("{projection} FROM symbols s WHERE {filter} AND (?3='' OR s.kind=?3) AND (s.name=?1 COLLATE NOCASE OR s.q=?1 OR s.rowid IN (SELECT rowid FROM terms WHERE terms MATCH ?2)) ORDER BY (s.name=?1 OR s.q=?1) DESC,s.name=?1 COLLATE NOCASE DESC,interface_member,s.kind='variable',fan_in DESC,s.kind='property',s.q=?1 DESC,s.path,s.start,s.col,s.id LIMIT ?4"),
        _=>return Err("unknown operation".into())
    };
    let mut stmt = db.prepare_cached(&query)?;
    stmt.raw_bind_parameter(1, q)?;
    if op == "node" {
        stmt.raw_bind_parameter(2, opts.path)?;
        stmt.raw_bind_parameter(3, opts.line)?;
    } else if matches!(op, "callers" | "callees" | "impact") {
        stmt.raw_bind_parameter(2, opts.path)?;
        stmt.raw_bind_parameter(3, opts.limit)?;
        stmt.raw_bind_parameter(4, opts.offset)?;
        if op != "impact" {
            stmt.raw_bind_parameter(5, opts.line)?;
        }
    } else if matches!(op, "query" | "explore") {
        stmt.raw_bind_parameter(3, opts.kind)?;
        stmt.raw_bind_parameter(4, opts.limit)?;
        let tokens: Vec<_> = q
            .split(|c: char| !c.is_alphanumeric() && c != '_')
            .filter(|s| !s.is_empty())
            .take(16)
            .map(|s| format!("\"{s}\"*"))
            .collect();
        // A root route ("/") has no FTS tokens. Preserve exact-name hits.
        stmt.raw_bind_parameter(
            2,
            if tokens.is_empty() {
                String::from("\"\"")
            } else {
                tokens.join(" OR ")
            },
        )?;
    }
    let mut out = vec![];
    let mut rows = stmt.raw_query();
    let mut cache = std::collections::HashMap::new();
    while let Some(r) = rows.next()? {
        let path: String = r.get(4)?;
        let start: usize = r.get(5)?;
        let end: usize = r.get(6)?;
        let mut body = String::new();
        let mut body_column: usize = r.get(7)?;
        if op == "explore" || (op == "node" && opts.code) {
            if !cache.contains_key(&path) {
                cache.insert(path.clone(), verified.read(db, &path)?);
            }
            let include_export = matches!(
                language(&path),
                Some("typescript" | "javascript" | "tsx" | "jsx")
            ) && matches!(
                r.get::<_, String>(1)?.as_str(),
                "function" | "class" | "interface" | "enum" | "type_alias"
            );
            (body, body_column) = evidence::slice(
                &cache[&path],
                start,
                r.get(7)?,
                end,
                r.get(8)?,
                r.get::<_, String>(1)? == "file",
                if include_export {
                    Some(r.get_ref(2)?.as_str()?)
                } else {
                    None
                },
            )?;
        }
        let via = matches!(op, "callers" | "callees" | "impact") && r.get::<_, bool>(12)?;
        let string = |i| r.get::<_, String>(i);
        out.push(json!({"via_callback":via,"id":string(0)?,"kind":string(1)?,"name":string(2)?,"qualified":string(3)?,"path":path,"first":start,"last":end,"column":r.get::<_,usize>(7)?,"body":body,"body_column":body_column,"interface_member":r.get::<_,bool>(11)?,"callers":r.get::<_,usize>(9)?,"matched":r.get::<_,usize>(10)?}));
    }
    Ok(Value::Array(out))
}
// Keep a local provenance check, not an absolute path or a global registry.
// A moved database is not a trusted import. Roots can be renamed on Unix.
fn project_identity() -> Res<String> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let root = fs::metadata(".")?;
        Ok(digest(
            format!("unix:{}:{}", root.dev(), root.ino()).as_bytes(),
        ))
    }
    #[cfg(not(unix))]
    {
        let root = std::env::current_dir()?;
        let path = root.to_str().ok_or("non-UTF8 workspace")?;
        Ok(digest(
            format!("path:{}", path.replace('\\', "/")).as_bytes(),
        ))
    }
}

fn record_project(db: &Connection) -> Res<()> {
    db.execute(
        "INSERT INTO project_identity(slot,owner) VALUES(1,?) ON CONFLICT(slot) DO NOTHING",
        [project_identity()?],
    )?;
    check_project(db)
}

fn check_project(db: &Connection) -> Res<()> {
    use rusqlite::OptionalExtension;
    let owner: String = db
        .prepare_cached("SELECT owner FROM project_identity WHERE slot=1")?
        .query_row([], |r| r.get(0))
        .optional()?
        .ok_or("missing workspace owner; restore the original index or use a clean copy")?;
    if owner != project_identity()? {
        return Err("workspace mismatch; restore the original index or use a clean copy".into());
    }
    Ok(())
}

fn open(write: bool, create: bool) -> Res<(Connection, i32)> {
    let dir = Path::new(".bloodgraph");
    if create && !dir.exists() {
        fs::create_dir(dir)?
    }
    if dir.is_symlink() || !dir.is_dir() {
        return Err("missing or unsafe index; run index".into());
    }
    let path = dir.join("index.sqlite");
    for name in [
        "index.sqlite",
        "index.sqlite-wal",
        "index.sqlite-shm",
        "index.sqlite-journal",
    ] {
        if dir.join(name).is_symlink() {
            return Err("refusing linked index".into());
        }
    }
    let db = if create {
        Connection::open(path)?
    } else if write {
        Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_WRITE)?
    } else {
        Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_ONLY)?
    };
    let version = schema_version(&db, write)?;
    Ok((db, version))
}

fn schema_version(db: &Connection, write: bool) -> Res<i32> {
    let version: i32 = db
        .prepare_cached("PRAGMA user_version")?
        .query_row([], |r| r.get(0))?;
    if !write && (1..INDEX_VERSION).contains(&version) {
        return Err("outdated extractor; run sync".into());
    }
    if version != INDEX_VERSION && !(write && (0..INDEX_VERSION).contains(&version)) {
        return Err("unsupported index version".into());
    }
    // Owned formats must prove identity before any DDL or owner insertion,
    // including explicit upgrades and a writer that waited for its lock.
    if version >= FIRST_OWNED_INDEX {
        check_project(db)?;
    }
    Ok(version)
}

fn read(
    conn: &mut Connection,
    op: &str,
    q: &str,
    target: &str,
    verified: &mut node::Verified,
) -> Res<Value> {
    // Drop the read transaction even when the query fails. A subsequent
    // request on this connection must see the latest committed sync.
    let db = conn.transaction()?;
    schema_version(&db, false)?;
    read_snapshot(&db, op, q, target, verified)
}

fn read_snapshot(
    db: &Connection,
    op: &str,
    q: &str,
    target: &str,
    verified: &mut node::Verified,
) -> Res<Value> {
    match op {
        "context" => context::fetch(db, q, verified),
        "compat_node" => node::select(db, q, verified),
        "compat_graph" => node::graph(db, q),
        "compat_files" => listing::select(db, q),
        "status" => status(db),
        "status_changes" => pending_status(db),
        "path" => snapshot::snapshot(db, q, target),
        "file_graph" => modules::file_graph(db),
        "files" => {
            let mut stmt =
                db.prepare("SELECT path,lang,error FROM files ORDER BY path LIMIT 1000")?;
            let result=stmt.query_map([],|r| Ok(json!({"path":r.get::<_,String>(0)?,"language":r.get::<_,String>(1)?,"error":r.get::<_,String>(2)?})))?.collect::<Result<Vec<_>,_>>()?;
            Ok(Value::Array(result))
        }
        _ => rows(db, op, q, verified),
    }
}

// Full content checks catch moves, deletions and edits even when an editor
// preserves mtime and size. This is intentionally separate from warm reads.
fn current(db: &Connection) -> Res<bool> {
    let mut stmt = db.prepare_cached("SELECT path,hash,error FROM files ORDER BY path")?;
    let mut rows = stmt.query([])?;
    let (paths, roots, entries) = discover()?;
    if workspace::stored(db)? != entries || next::stored(db)? != roots {
        return Ok(false);
    }
    // Reuse storage, not evidence. Verify every byte on each pass.
    let root = std::env::current_dir()?;
    let mut buf = String::new();
    for path in paths {
        let Some(row) = rows.next()? else {
            return Ok(false);
        };
        if row.get_ref(0)?.as_str()? != path || !row.get_ref(2)?.as_str()?.is_empty() {
            return Ok(false);
        }
        read_source(&root, &path, &mut buf)?;
        if row.get_ref(1)?.as_str()? != digest(buf.as_bytes()) {
            return Ok(false);
        }
    }
    Ok(rows.next()?.is_none() && std::env::current_dir()? == root)
}

fn checked_read<T>(
    mut current: impl FnMut() -> Res<bool>,
    evaluate: impl FnOnce() -> Res<T>,
) -> Res<Option<T>> {
    if !current()? {
        return Ok(None);
    }
    let value = evaluate()?;
    // The first pass may already have visited a file by the time an
    // editor replaces it. Check the same transaction again after the
    // query. Never send an answer known to have lost its source version.
    if !current()? {
        return Err("workspace changed during read; retry".into());
    }
    Ok(Some(value))
}

#[test]
fn edit_during_answer_discards_the_candidate() {
    use std::cell::Cell;
    let generation = Cell::new(1);
    let check = || Ok(generation.get() == 1);
    assert_eq!(checked_read(check, || Ok(7)).unwrap(), Some(7));
    let answer = checked_read(check, || {
        generation.set(2);
        Ok(7)
    });
    assert!(answer.is_err());
    assert_eq!(
        checked_read(check, || -> Res<usize> { panic!("must not read") }).unwrap(),
        None
    );
}

fn fresh_read(op: &str, q: &str, verified: &mut node::Verified) -> Res<Value> {
    let (mut reader, _) = open(false, false)?;
    let mut committed = false;
    for attempt in 0..2 {
        let tx = reader.transaction()?;
        schema_version(&tx, false)?;
        let observed: i64 = tx.query_row("PRAGMA data_version", [], |row| row.get(0))?;
        if let Some(value) =
            checked_read(|| current(&tx), || read_snapshot(&tx, op, q, "", verified))?
        {
            drop(tx);
            if committed {
                // Yield to any other snapshot. A busy result means cleanup
                // is deferred, not that the source checks can be skipped.
                reader.busy_timeout(std::time::Duration::ZERO)?;
                let _: i32 =
                    reader.query_row("PRAGMA main.wal_checkpoint(TRUNCATE)", [], |r| r.get(0))?;
            }
            return Ok(value);
        }
        if attempt > 0 {
            return Err("workspace changed or index incomplete; retry after sync".into());
        }
        drop(tx);
        let (mut writer, version) = open(true, false)?;
        if version != INDEX_VERSION {
            return Err("index version changed; run sync".into());
        }
        // A peer commit makes it possible to retry the read, even if a
        // second writer already holds the WAL lock. Never use data_version
        // as proof of freshness: the next pass still checks every hash.
        let changed = || -> rusqlite::Result<bool> {
            reader.query_row("PRAGMA data_version", [], |r| {
                Ok(r.get::<_, i64>(0)? != observed)
            })
        };
        use std::time::{Duration, Instant};
        let budget = Duration::from_secs(5);
        let start = Instant::now();
        // Let SQLite back off inside each wait rather than rebuilding the
        // transaction and reading the WAL on every lock retry.
        let window = Duration::from_millis(75);
        committed = loop {
            writer.busy_timeout(window.min(budget.saturating_sub(start.elapsed())))?;
            match writer.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate) {
                Ok(lock) => {
                    lock.busy_timeout(budget)?;
                    schema_version(&lock, false)?;
                    if changed()? {
                        break false;
                    }
                    index(lock, false, true)?;
                    break true;
                }
                Err(e) if e.sqlite_error_code() == Some(rusqlite::ErrorCode::DatabaseBusy) => {
                    if start.elapsed() >= budget {
                        return Err(e.into());
                    }
                    if changed()? {
                        break false;
                    }
                }
                Err(e) => return Err(e.into()),
            }
        };
        // A stale request already opened this handle. Keep it through
        // the final verified read so the last client to close can perform
        // SQLite's normal WAL cleanup. No writer transaction is held.
        writer.busy_timeout(budget)?;
        reader = writer;
    }
    Err("could not verify workspace".into())
}

fn session(fresh: bool) -> Res<()> {
    use std::io::{self, BufRead, Read, Write};
    if let Some(expected) = std::env::args_os().nth(2) {
        if std::env::current_dir()?.as_os_str() != expected {
            return Err("worker root does not match the requested project".into());
        }
    }
    let mut input = io::stdin().lock();
    let mut output = io::stdout().lock();
    let mut db = None;
    let mut verified = node::Verified::default();
    let mut line = Vec::new();
    loop {
        line.clear();
        if input.by_ref().take(32768).read_until(b'\n', &mut line)? == 0 {
            return Ok(());
        }
        if !line.ends_with(b"\n") {
            return Err("invalid worker frame".into());
        }
        let result = (|| -> Res<Value> {
            let [op, q]: [String; 2] = serde_json::from_slice(&line)?;
            if !matches!(
                op.as_str(),
                "status"
                    | "files"
                    | "query"
                    | "compat_files"
                    | "compat_graph"
                    | "compat_node"
                    | "node"
                    | "explore"
                    | "callers"
                    | "callees"
                    | "impact"
                    | "file_count"
                    | "implementations"
                    | "handlers"
                    | "navigates"
                    | "needs"
                    | "providers"
                    | "fails"
            ) || q.len()
                > if op.starts_with("compat_") {
                    16384
                } else {
                    4096
                }
            {
                return Err("unsupported session request".into());
            }
            if fresh && op != "file_count" {
                return fresh_read(&op, &q, &mut verified);
            }
            if db.is_none() {
                db = Some(open(false, false)?.0);
            }
            let conn = db.as_mut().ok_or("missing connection")?;
            if op == "file_count" {
                let count: i64 = conn.query_row("SELECT count(*) FROM files", [], |r| r.get(0))?;
                return Ok(json!(count));
            }
            read(conn, &op, &q, "", &mut verified)
        })();
        let reply = result.unwrap_or_else(|e| json!({"error":e.to_string()}));
        let encoded = serde_json::to_string(&reply)?;
        if encoded.len() > 8 * 1024 * 1024 {
            writeln!(output, "{}", json!({"error":"response too large"}))?;
        } else {
            writeln!(output, "{encoded}")?;
        }
        output.flush()?;
    }
}

fn run() -> Res<Value> {
    let args: Vec<_> = std::env::args().collect();
    let op = args.get(1).ok_or("missing operation")?.as_str();
    if op == "import-codegraph" {
        return bridge::import(Path::new(args.get(2).ok_or("missing detached snapshot")?));
    }
    let write = matches!(op, "index" | "sync");
    let (mut db, _) = open(write, write)?;
    if write {
        db.execute_batch("PRAGMA journal_mode=WAL;")?;
        // Wait only on acquisition. Never restart index() after a partial write.
        if op == "sync" {
            db.busy_timeout(std::time::Duration::from_secs(1))?;
        }
        let lock = db.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        // A concurrent writer may have upgraded the schema after open().
        let version = schema_version(&lock, true)?;
        return index(lock, op == "index" || version != INDEX_VERSION, false);
    }
    let arg = |i: usize| args.get(i).map(String::as_str).unwrap_or_default();
    if op == "path" && args.len() != 4 {
        return Err("expected source and target".into());
    }
    if !matches!(op, "files" | "status" | "file_graph") && args.len() < 3 {
        return Err("missing query".into());
    }
    read(&mut db, op, arg(2), arg(3), &mut node::Verified::default())
}
fn main() {
    let mode = std::env::args().nth(1);
    if matches!(mode.as_deref(), Some("--session" | "--fresh-session")) {
        if let Err(e) = session(mode.as_deref() == Some("--fresh-session")) {
            eprintln!("{e}");
            std::process::exit(1);
        }
        return;
    }
    match run() {
        Ok(v) => println!("{v}"),
        Err(e) => {
            eprintln!("{e}");
            std::process::exit(1)
        }
    }
}
