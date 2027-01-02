mod bash;
pub(crate) mod erlang;
pub(crate) mod elixir;
pub(crate) mod fortran;
pub(crate) mod fsharp;
pub(crate) mod haskell;
pub(crate) mod julia;
pub(crate) mod zig;
pub(crate) mod clojure;
mod perl;
pub(crate) mod ocaml;
pub(crate) mod scripts;
pub(crate) mod tcl;
use crate::*;
use codegraph_kernel::buffers::*;
use tree_sitter_language::LanguageFn;

fn word(b: &[u8], i: usize) -> Res<u32> {
    Ok(u32::from_le_bytes(
        b.get(i..i + 4).ok_or("short row")?.try_into()?,
    ))
}
fn text<'a>(b: &[u8], i: usize, arena: &'a [u8]) -> Res<&'a str> {
    let at = word(b, i)?;
    if at == u32::MAX {
        return Ok("");
    }
    let start = at as usize;
    Ok(std::str::from_utf8(
        arena
            .get(start..start + word(b, i + 4)? as usize)
            .ok_or("invalid string")?,
    )?)
}
fn put(
    db: &Connection,
    staged: bool,
    path: &str,
    id: &str,
    kind: &str,
    name: &str,
    q: &str,
    start: usize,
    end: usize,
    col: usize,
    end_col: usize,
    sig: &str,
    exported: bool,
) -> Res<()> {
    if id.is_empty() || start == 0 || end < start {
        return Err("invalid symbol".into());
    }
    db.prepare_cached(if staged {
        "INSERT INTO temp.next_symbols VALUES(?,?,?,?,?,?,?,?,?,?,?)"
    } else {
        "INSERT INTO symbols VALUES(?,?,?,?,?,?,?,?,?,?,?)"
    })?
    .execute(params![
        id, path, kind, name, q, start, end, col, sig, exported, end_col
    ])?;
    Ok(())
}
pub struct Parsed {
    data: Result<String, String>,
    pub lang: &'static str,
    pub hash: String,
    kernel: Option<Result<(EmitOut, String), String>>,
}

impl Parsed {
    // Count allocated buffers, not just used bytes. A preparation error
    // also forces handoff before the lane continues.
    pub fn retained(&self) -> usize {
        let input = self.data.as_ref().map_or_else(String::capacity, String::capacity);
        let output = match &self.kernel {
            None => 0,
            Some(Err(_)) => return usize::MAX,
            Some(Ok((b, diagnostics))) => {
                b.arena.capacity() + b.nodes.capacity() + b.edges.capacity()
                    + b.refs.capacity() + b.meta.capacity() + diagnostics.capacity()
            }
        };
        input + output + self.hash.capacity()
    }

    pub fn read(path: &str) -> Result<Self, String> {
        // A failed OS read is not evidence that declarations disappeared.
        // Abort the transaction, including any earlier successful files.
        // Keep invalid text and size-limit diagnostics on the ordinary path.
        let data = match source(path) {
            Err(error)
                if error
                    .downcast_ref::<std::io::Error>()
                    .is_some_and(|e| e.kind() != std::io::ErrorKind::InvalidData) =>
            {
                return Err(format!("cannot read source {path:?}: {error}"));
            }
            result => result.map_err(|error| error.to_string()),
        };
        let lang = detected(path, data.as_deref().unwrap_or_default()).unwrap();
        let hash = data
            .as_ref()
            .map(|s| digest(s.as_bytes()))
            .unwrap_or_default();
        Ok(Self {
            data,
            lang,
            hash,
            kernel: None,
        })
    }

    pub fn prepare(mut self, path: &str) -> Self {
        if let Ok(src) = &self.data {
            if !matches!(self.lang, "blood" | "ocaml" | "tcl" | "perl" | "clojure" | "zig" | "fortran" | "elixir" | "julia" | "haskell" | "fsharp" | "bash") {
                self.kernel = Some(extract(path, src, self.lang));
            }
        }
        self
    }

    pub fn store(self, db: &Connection, path: &str, staged: bool) -> Res<String> {
        let src = self.data?;
        let lang = self.lang;
        if lang == "bash" {
            return bash::store(db, path, &src);
        }
        if lang == "fsharp" {
            return fsharp::store(db, path, &src);
        }
        if lang == "haskell" {
            return haskell::store(db, path, &src);
        }
        if lang == "julia" {
            return julia::store(db, path, &src);
        }
        if lang == "elixir" {
            return elixir::store(db, path, &src);
        }
        if lang == "fortran" {
            return fortran::store(db, path, &src);
        }
        if lang == "zig" {
            return zig::store(db, path, &src);
        }
        if lang == "clojure" {
            return clojure::store(db, path, &src);
        }
        if lang == "perl" {
            return perl::store(db, path, &src);
        }
        if lang == "tcl" {
            return tcl::store(db, path, &src);
        }
        if lang == "ocaml" {
            return ocaml::store(db, path, &src);
        }
        if lang == "blood" {
            return blood(db, path, &src).map(|_| String::new());
        }
        let (out, mut diagnostic) = self.kernel.unwrap_or_else(|| extract(path, &src, lang))?;
        if staged {
            db.execute_batch(
                "CREATE TEMP TABLE IF NOT EXISTS next_symbols AS SELECT * FROM main.symbols WHERE 0;
                CREATE UNIQUE INDEX IF NOT EXISTS temp.next_id ON next_symbols(id);
                DELETE FROM temp.next_symbols;",
            )?;
        }
        if let Some(message) = decode(db, path, &out, staged, &src, lang)? {
            // Recover only the kernel's single empty-tree warning. A
            // different warning, partial tree or decoder error must survive.
            let package = (lang == "pascal"
                && path.ends_with(".dpk")
                && diagnostic.is_empty()
                && out.nodes.len() == 96
                && out.edges.is_empty()
                && out.refs.is_empty()
                && empty_tree_warning(&message))
            .then(|| delphi::package(&src))
            .flatten();
            if let Some(m) = package {
                let key = digest(format!("{path}:module:{}:{}", m.name, m.start).as_bytes());
                let id = format!("module:{}", &key[..32]);
                put(
                    db, false, path, &id, "module", m.name, m.name, m.start, m.end, m.col,
                    m.end_col, "", false,
                )?;
                let count = db.execute(
                    "INSERT INTO edges SELECT path,id,?2,'contains',4294967295,0
                     FROM symbols WHERE path=?1 AND kind='file'",
                    params![path, id],
                )?;
                if count != 1 {
                    return Err("missing Delphi file owner".into());
                }
            } else {
                diagnostic.push_str(&message);
            }
        }
        if staged {
            // Compare every persisted column; the same ID can move, change its
            // signature or lose an export. Keep the rowid and FTS entry only
            // for exact matches. A foreign file's conflicting ID still fails.
            db.prepare_cached("DELETE FROM symbols WHERE path=?1 AND id IN (
                SELECT id FROM (SELECT * FROM symbols WHERE path=?1 EXCEPT SELECT * FROM temp.next_symbols)
            )")?.execute([path])?;
            db.prepare_cached(
                "INSERT INTO symbols SELECT * FROM temp.next_symbols
                EXCEPT SELECT * FROM symbols WHERE path=?",
            )?
            .execute([path])?;
        }
        if diagnostic.is_empty() && lang == "erlang" && path.ends_with(".erl") {
            erlang::capture(db, path, &src)?;
        } else if lang == "arkts" {
            routes::components(db, path, &src)?;
        } else if lang == "dart" {
            routes::dart_scope(db, path)?;
        } else if diagnostic.is_empty() && matches!(lang, "typescript" | "tsx") {
            namespace_alias::capture(db, path, lang, &src)?;
        } else if diagnostic.is_empty() && matches!(lang, "javascript" | "jsx") {
            jsdoc::capture(db, path, &src)?;
        }
        Ok(diagnostic)
    }
}
fn extract(path: &str, src: &str, lang: &str) -> Result<(EmitOut, String), String> {
    // Both the ordered writer and parser threads must use TSX for Flow.
    // Keep the actual language and suffix in the files table.
    let lang = if matches!(lang, "javascript" | "jsx") && codegraph_kernel::has_flow_pragma(src) {
        "tsx"
    } else {
        lang
    };
    let mut diagnostic = String::new();
    let parse = || {
        if lang == "rust" {
            codegraph_kernel::extract_rust(path, src)
        } else if lang == "ruby" {
            codegraph_kernel::extract_ruby(path, src)
        } else if matches!(
            lang,
            "typescript"
                | "tsx"
                | "javascript"
                | "jsx"
                | "csharp"
                | "kotlin"
                | "php"
                | "swift"
                | "vbnet"
                | "cobol"
                | "c"
                | "cpp"
        ) || (lang == "objc" && !path.ends_with(".mm"))
            || (lang == "pascal" && !path.ends_with(".dfm") && !path.ends_with(".fmx"))
        {
            let js = matches!(lang, "typescript" | "tsx" | "javascript" | "jsx");
            codegraph_kernel::extract_as_written(
                path,
                src,
                lang,
                None,
                Some(10000),
                js,
                lang == "cpp",
            )
        } else {
            codegraph_kernel::extract_extra(path, src, lang)
        }
    };
    let out = match parse() {
        Err(why) if why.starts_with("defer: parse tree contains errors") && !src.is_ascii() => {
            diagnostic = "Native Unicode recovery; compare with canonical WASM output".into();
            codegraph_kernel::retry_unicode(lang, parse)
        }
        other => other,
    }?;
    Ok((out, diagnostic))
}

fn empty_tree_warning(message: &str) -> bool {
    let Some(raw) = message.strip_prefix("kernel diagnostics: ") else {
        return false;
    };
    let Ok(items) = serde_json::from_str::<Vec<Value>>(raw) else {
        return false;
    };
    matches!(items.as_slice(), [item] if item["severity"]=="warning"
        && item["code"]=="parse_error" && item["message"].as_str().is_some_and(|s|
            s.contains(": parse produced no symbols (tree has errors)")))
}

fn decode(
    db: &Connection,
    path: &str,
    out: &EmitOut,
    staged: bool,
    source: &str,
    lang: &str,
) -> Res<Option<String>> {
    let m = &out.meta;
    if m.len() != 36
        || m[0] != 3
        || KERNEL_ABI_VERSION != 3
        || word(m, 4)? as usize * 96 != out.nodes.len()
        || word(m, 8)? as usize * 44 != out.edges.len()
        || word(m, 12)? as usize * 40 != out.refs.len()
        || word(m, 16)? as usize != out.arena.len()
    {
        return Err("invalid kernel ABI".into());
    }
    let arena = &out.arena;
    let errors = text(m, 20, arena)?;
    let mut diagnostic =
        (!errors.is_empty() && errors != "[]").then(|| format!("kernel diagnostics: {errors}"));
    let recovered_line = if path.ends_with(".tf")
        && errors.contains("tf_trailing_bracket")
        && serde_json::from_str::<Vec<Value>>(errors).is_ok_and(
            |items| matches!(items.as_slice(), [item] if item["code"] == "tf_trailing_bracket"),
        ) {
        source
            .lines()
            .position(|line| line.contains(']'))
            .map(|n| n as u32 + 1)
    } else {
        None
    };
    let mut ids = Vec::new();
    let python = language(path) == Some("python");
    let r_script = language(path) == Some("r");
    let mut r_definitions = std::collections::HashMap::new();
    let mut py_targets = std::collections::HashMap::new();
    // A .h file may have been classified as C++ from its contents.
    let cpp = lang == "cpp" || path.ends_with(".mm");
    let mut cpp_names = std::collections::HashMap::new();
    let mut cpp_signatures = std::collections::HashMap::new();
    let mut cpp_prototypes = HashSet::new();
    let mut cpp_sites = Vec::new();
    let mut seen = HashSet::new();
    for row in out.nodes.chunks_exact(96) {
        let s = |i| text(row, i, arena);
        // Validate even optional text descriptors not persisted in the graph.
        for offset in [44, 60, 68, 76, 84] {
            s(offset)?;
        }
        let id = s(36)?;
        if s(20)?.is_empty() || row[1] > 4 {
            return Err("invalid symbol header".into());
        }
        // The Dart walker may emit a declaration twice within one file.
        // Match the reference's last row without replacing another file's
        // symbol or leaving an orphaned FTS record.
        if path.ends_with(".dart") && !seen.insert(id) {
            db.execute(
                "DELETE FROM static_members WHERE id=? AND path=?",
                params![id, path],
            )?;
            db.execute(
                "DELETE FROM symbols WHERE id=? AND path=?",
                params![id, path],
            )?;
        }
        put(
            db,
            staged,
            path,
            id,
            NODE_KINDS.get(row[0] as usize).ok_or("bad kind")?,
            s(20)?,
            s(28)?,
            word(row, 4)? as usize,
            word(row, 8)? as usize,
            word(row, 12)? as usize,
            word(row, 16)? as usize,
            s(52)?,
            row[2] & 3 == 3,
        )?;
        // ABI 3: flag pair 2 is isStatic (presence bit, then value).
        if (row[2] & 0x30) == 0x30 && NODE_KINDS[row[0] as usize] == "method" {
            db.prepare_cached("INSERT INTO static_members VALUES(?,?)")?
                .execute(params![id, path])?;
        }
        // A fresh build has no sym_path yet. Keep only the file's borrowed
        // declaration keys, never scan the growing symbols table per value.
        if python {
            let kind = NODE_KINDS[row[0] as usize];
            if matches!(kind, "class" | "method" | "function") {
                py_targets
                    .entry((kind, word(row, 4)?, s(20)?))
                    .and_modify(|v| *v = None)
                    .or_insert(Some(id));
            }
        }
        if cpp {
            let kind = NODE_KINDS[row[0] as usize];
            if matches!(kind, "function" | "method") && s(28)?.contains("::") {
                cpp_names
                    .entry(s(28)?)
                    .and_modify(|v| *v = None)
                    .or_insert(Some((id, kind, (word(row, 4)?, word(row, 12)?))));
            }
        }
        if r_script && NODE_KINDS[row[0] as usize] == "function" && s(20)? == s(28)? {
            r_definitions
                .entry(s(20)?)
                .or_insert((word(row, 8)?, word(row, 16)? as usize));
        }
        ids.push(id);
    }
    let ident = |r: &[u8], i, j| -> Res<&str> {
        let k = word(r, i)?;
        if k == u32::MAX {
            let id = text(r, j, arena)?;
            if id.is_empty() {
                return Err("missing external ID".into());
            }
            Ok(id)
        } else {
            Ok(*ids.get(k as usize).ok_or("bad id")?)
        }
    };
    let mut edges = db.prepare_cached("INSERT INTO edges VALUES(?,?,?,?,?,0)")?;
    for r in out.edges.chunks_exact(44) {
        text(r, 20, arena)?;
        if r[9] > 3 {
            return Err("invalid edge provenance".into());
        }
        edges.execute(params![
            path,
            ident(r, 0, 28)?,
            ident(r, 4, 36)?,
            EDGE_KINDS.get(r[8] as usize).ok_or("bad edge")?,
            word(r, 12)?
        ])?;
    }
    let mut refs = db.prepare_cached("INSERT INTO refs VALUES(?,?,?,?,?)")?;
    let lines = matches!(
        language(path),
        Some(
            "dart"
                | "python"
                | "swift"
                | "ruby"
                | "java"
                | "csharp"
                | "scala"
                | "vbnet"
                | "solidity"
        )
    )
    .then(|| source.lines().collect::<Vec<_>>());
    let mut dart_new = std::collections::BTreeMap::new();
    let mut type_sites = Vec::new();
    let mut rust_sites = Vec::new();
    let rust_file = language(path) == Some("rust");
    let terraform = language(path) == Some("terraform");
    let typed = language(path)
        .filter(|lang| matches!(*lang, "go" | "java" | "dart") && diagnostic.is_none());
    for r in out.refs.chunks_exact(40) {
        text(r, 24, arena)?;
        if r[5] & !REF_FLAG_FILE_PATH != 0
            || r[6] as usize >= REF_LANGUAGE_IDS.len() + REF_LANG_IDS_FROM as usize
        {
            return Err("invalid reference flags".into());
        }
        // These private rows are local proof, not additional user-facing
        // references. Use the remapped document IDs, never a split row index.
        if cpp && (161..=163).contains(&r[4]) {
            let name = text(r, 16, arena)?;
            match r[4] {
                161 => {
                    cpp_prototypes.insert(name);
                }
                162 => {
                    cpp_signatures.insert(ident(r, 0, 32)?, name);
                }
                _ => cpp_sites.push((ident(r, 0, 32)?, name, (word(r, 8)?, word(r, 12)?))),
            }
            continue;
        }
        let kind = if r[4] == 165 && language(path) == Some("swift") {
            "swift_tuple_call"
        } else if (166..=167).contains(&r[4]) && language(path) == Some("swift") {
            ["swift_static_member", "swift_static_call"][(r[4] - 166) as usize]
        } else if (168..=169).contains(&r[4]) && language(path) == Some("r") {
            ["r_provider", "r_env_call"][(r[4] - 168) as usize]
        } else if (170..=172).contains(&r[4]) && language(path) == Some("solidity") {
            ["sol_import", "sol_member", "sol_call"][(r[4] - 170) as usize]
        } else if (173..=174).contains(&r[4]) && matches!(language(path), Some("csharp" | "vbnet")) {
            ["net_member", "net_call"][(r[4] - 173) as usize]
        } else if (175..=179).contains(&r[4])
            && matches!(language(path), Some("kotlin" | "scala"))
        {
            ["jvm_field", "jvm_field_call", "jvm_owner", "jvm_member", "jvm_call"][(r[4] - 175) as usize]
        } else if (180..=181).contains(&r[4]) && matches!(language(path), Some("lua" | "luau")) {
            ["lua_loader", "lua_table"][(r[4] - 180) as usize]
        } else if (182..=187).contains(&r[4]) && (path.ends_with(".h") || path.ends_with(".m"))
        {
            [
                "objc_owner",
                "objc_blocked",
                "objc_import",
                "objc_declaration",
                "objc_definition",
                "objc_site",
            ][(r[4] - 182) as usize]
        } else if (188..=191).contains(&r[4]) && language(path) == Some("php") {
            [
                "php_conditional",
                "php_require",
                "php_declaration",
                "php_call",
            ][(r[4] - 188) as usize]
        } else if r[4] == 192 && matches!(language(path), Some("c" | "cpp")) {
            "c_header_site"
        } else if r[4] == 193 && matches!(language(path), Some("c" | "cpp")) {
            "c_prototype"
        } else if r[4] == 194 && language(path) == Some("pascal") {
            "pascal_checked"
        } else if r[4] == 195 && matches!(language(path), Some("kotlin" | "scala" | "java")) {
            "jvm_bridge"
        } else if r[4] == 195 && path.rsplit('/').next() == Some("Package.swift") {
            "swift_independent_target"
        } else if r[4] == 196 && path.ends_with(".swift") {
            "swift_extension"
        } else if r[4] == 197 && path.rsplit('/').next() == Some("Package.swift") {
            "swift_target"
        } else if r[4] == 198 && path.ends_with(".swift") {
            "swift_member"
        } else if r[4] == 199 && path.ends_with(".swift") {
            "swift_param"
        } else if r[4] == 200 {
            "function_ref"
        } else if r[4] == 201 {
            // Private code in the pinned TS/JS walker, not an upstream ABI kind.
            "callback_calls"
        } else if r[4] == 202 {
            "direct_new"
        } else if r[4] == 203 {
            "default_declaration"
        } else if r[4] == 204 {
            "nullable_type"
        } else if r[4] == 205 {
            "member_value"
        } else if r[4] == 206 {
            "local_export"
        } else if r[4] == 207 {
            "namespace_pick"
        } else if r[4] == 208 {
            "default_identifier"
        } else if r[4] == 209 {
            "lexical_arrow"
        } else if r[4] == 210 {
            "generic_result"
        } else if r[4] == 211 {
            "getter_result"
        } else if r[4] == 212 {
            "async_payload"
        } else if r[4] == 213 {
            "instance_field"
        } else if r[4] == 214 {
            "default_parameter_call"
        } else if r[4] == 215 {
            "parameter_call"
        } else if r[4] == 216 {
            "local_pattern_call"
        } else if r[4] == 217 {
            "namespace_pattern_call"
        } else if r[4] == 218 {
            "py_import"
        } else if r[4] == 219 {
            "py_function"
        } else if r[4] == 220 {
            "py_blocked"
        } else if r[4] == 221 {
            "py_import_call"
        } else if r[4] == 222 {
            "py_scoped_call"
        } else if r[4] == 223 {
            "py_unresolved_call"
        } else if r[4] == 224 {
            "py_value"
        } else if r[4] == 226 {
            "py_star"
        } else if r[4] == 227 {
            "py_export_bound"
        } else if r[4] == 228 {
            "py_lazy_key"
        } else if r[4] == 229 {
            "rb_load"
        } else if r[4] == 230 {
            "rb_owner"
        } else if r[4] == 231 {
            "rb_singleton"
        } else if r[4] == 232 {
            "rb_site"
        } else if r[4] == 233 {
            "c_external"
        } else if r[4] == 234 {
            "c_site"
        } else if r[4] == 235 {
            "c_internal"
        } else if r[4] == 236 {
            "rb_class"
        } else if r[4] == 237 {
            "rb_self_arity"
        } else if r[4] == 238 {
            "rb_class_call"
        } else if r[4] == 239 {
            "rb_class_replaced"
        } else if r[4] == 240 {
            "rb_static_changed"
        } else if r[4] == 241 {
            "swift_instance"
        } else if r[4] == 242 {
            "swift_blocked"
        } else if r[4] == 243 {
            "swift_value"
        } else if r[4] == 244 {
            "swift_type"
        } else if r[4] == 245 {
            "swift_local"
        } else if r[4] == 246 {
            "swift_alias"
        } else if r[4] == 247 {
            "swift_init"
        } else if r[4] == 248 {
            diagnostic.get_or_insert_with(|| {
                "Swift property type composition was not parsed; partial results".into()
            });
            continue;
        } else if r[4] == 249 {
            "swift_stored"
        } else if r[4] == 250 {
            "swift_nested"
        } else if r[4] == 251 {
            "swift_field"
        } else if r[4] == 252 {
            "dart_library"
        } else if r[4] == 253 {
            "pascal_unit"
        } else if r[4] == 254 {
            "pascal_type"
        } else if r[4] == 225 {
            diagnostic.get_or_insert_with(|| {
                "Python syntax tree contains errors; partial results".into()
            });
            "py_blocked"
        } else {
            *EDGE_KINDS.get(r[4] as usize).ok_or("bad ref")?
        };
        let owner = ident(r, 0, 32)?;
        let name = text(r, 16, arena)?;
        let line = word(r, 8)?;
        let column = word(r, 12)? as usize;
        // Direct script evaluation is ordered. Function bodies, in
        // contrast, can refer to definitions assigned after their owner.
        if r_script
            && kind == "calls"
            && word(r, 0)? == 0
            && r_definitions
                .get(name)
                .is_some_and(|&end| (line, column) < end)
        {
            refs.execute(params![path, owner, name, "r_before_assignment", line])?;
            continue;
        }
        if kind == "pascal_unit" && language(path) == Some("pascal") {
            if let Some(row) = name.strip_prefix("direct ") {
                // A proven same-file statement uses the current kernel's
                // symbol table, never an id from a previous generation.
                let dst = ids.get(row.parse::<usize>()?).ok_or("bad Pascal target")?;
                edges.execute(params![path, owner, dst, "calls", line])?;
                continue;
            }
        }
        if kind == "pascal_unit" && name == "partial tree" {
            diagnostic.get_or_insert_with(|| {
                "Pascal syntax tree contains errors; partial results".into()
            });
            continue;
        }
        // Provider tokens are private to the Terraform walker. A traversal
        // root cannot contain a colon. Never interpret another language's
        // reference (or a plain provider.* value) as a configuration role.
        if terraform && kind == "references" {
            if let Some(address) = name.strip_prefix(":tf_config:") {
                refs.execute(params![path, owner, address, "tf_config", line])?;
                continue;
            }
            if let Some(address) = name.strip_prefix(":tf_selection:") {
                refs.execute(params![path, owner, address, "tf_selection", line])?;
                continue;
            }
        }
        // Preserve the warning. Only an independently delimited output
        // after the damaged block can use this narrower route.
        if let Some(damage) = recovered_line.filter(|_| kind == "references") {
            let index = word(r, 0)?;
            if index != u32::MAX {
                let at = index as usize * 96;
                let symbol = &out.nodes[at..at + 96]; // ident validated the local row.
                if word(symbol, 4)? > damage && text(symbol, 28, arena)?.starts_with("output.") {
                    refs.execute(params![path, owner, name, "tf_suffix", line])?;
                    continue;
                }
            }
        }
        if kind == "py_value" {
            // All symbols in this file are present. Publish a file-local edge
            // in the same savepoint, never a global name match or call.
            let (kind, site) = name.split_once(' ').ok_or("invalid Python value")?;
            let (start, key) = site.split_once(' ').ok_or("invalid Python site")?;
            if let Some(Some(target)) = py_targets.get(&(kind, start.parse::<u32>()?, key)) {
                edges.execute(params![path, owner, target, "references", line])?;
            }
            continue;
        }
        if rust_file
            && (matches!(kind, "references" | "instantiates" | "function_ref")
                || (kind == "calls" && name.contains("::") && name.contains("().")))
        {
            rust_sites.push((owner, name, kind, line, column));
        }
        if matches!(typed, Some("go" | "dart")) && kind == "references" {
            type_sites.push((owner, name, line, column));
        }
        if typed == Some("dart")
            && kind == "instantiates"
            && line > 0
            && lines
                .as_ref()
                .and_then(|v| v.get(line as usize - 1))
                .is_some_and(|s| routes::dart_new(s, column, name))
        {
            // The same expression can be revisited under both its local
            // function and an enclosing function. Preserve the UTF-16
            // column until those visits have been reconciled.
            let index = word(r, 0)?;
            if index != u32::MAX {
                let row = &out.nodes[index as usize * 96..][..96];
                if matches!(NODE_KINDS[row[0] as usize], "method" | "function") {
                    let start = (word(row, 4)?, word(row, 12)?);
                    let end = (word(row, 8)?, word(row, 16)?);
                    dart_new
                        .entry((line, column))
                        .or_insert_with(Vec::new)
                        .push((start, end, owner, name));
                }
            }
            continue;
        }
        let owner_site = kind == "calls"
            && line > 0
            && !path.ends_with(".rb")
            && lines
                .as_ref()
                .and_then(|v| v.get(line as usize - 1))
                .is_some_and(|content| routes::owner_site(content, column, name, path));
        // An explicit self receiver cannot also be a bare call to a
        // top-level namesake. Dart instead needs its binding checked.
        if owner_site && (path.ends_with(".py") || path.ends_with(".swift")) {
            refs.execute(params![path, owner, name, "owner_call", line])?;
            continue;
        }
        if owner_site && path.ends_with(".dart") {
            refs.execute(params![path, owner, name, "dart_bare", line])?;
            continue;
        }
        refs.execute(params![path, owner, name, kind, line])?;
        if kind == "implements" && path.ends_with(".rb") && line > 0 {
            let text = lines
                .as_ref()
                .and_then(|v| v.get(line as usize - 1))
                .copied()
                .unwrap_or("")
                .trim();
            let marker = match text.split_once(char::is_whitespace) {
                Some(("include", v)) if v.trim() == name => "rb_include",
                Some(("prepend", v)) if v.trim() == name => "rb_prepend",
                Some(("extend", _)) => continue,
                _ => "rb_unknown",
            };
            refs.execute(params![path, owner, name, marker, line])?;
        }
        if owner_site {
            refs.execute(params![path, owner, name, "owner_call", line])?;
        }
    }
    for ((line, _), visits) in dart_new {
        // Require one owner nested within every other visit. A tie
        // between different owners is not evidence for either one.
        if let Some(&(_, _, owner, name)) = visits.iter().find(|&&(start, end, id, name)| {
            visits.iter().all(|&(left, right, other, callee)| {
                name == callee
                    && left <= start
                    && end <= right
                    && (left != start || end != right || id == other)
            })
        }) {
            refs.execute(params![path, owner, name, "dart_local_new", line])?;
        }
    }
    if rust_file {
        // Only JS/TS stages symbols. Local lookup must happen after
        // all of this Rust file's symbols and kernel rows are present.
        if staged {
            return Err("unexpected staged Rust file".into());
        }
        rust::supplement(db, path, source, &rust_sites)?;
    }
    if cpp && diagnostic.is_none() {
        for (src, key, site) in cpp_sites {
            let (kind, key) = key.split_once(' ').ok_or("invalid C++ call")?;
            let (arity, q) = key.split_once(' ').ok_or("invalid C++ target")?;
            if let Some(&Some((dst, expected, start))) = cpp_names.get(q) {
                if kind == expected
                    && start <= site
                    && !cpp_prototypes.contains(q)
                    && cpp_signatures.get(dst) == Some(&arity)
                {
                    edges.execute(params![path, src, dst, "calls", site.0])?;
                }
            }
        }
    }
    if let Some(lang) = typed {
        dispatch::capture(db, path, lang, source, &type_sites)?;
    }
    Ok(diagnostic)
}

extern "C" {
    fn tree_sitter_blood() -> *const ();
}
fn blood(db: &Connection, path: &str, src: &str) -> Res<()> {
    let mut parser = tree_sitter::Parser::new();
    // Generated by the pinned Tree-sitter CLI; grammar is linked into this worker.
    let lang = unsafe { LanguageFn::from_raw(tree_sitter_blood) };
    parser.set_language(&lang.into())?;
    let tree = parser.parse(src, None).ok_or("Blood parser stopped")?;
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
    let mut ns = String::new();
    let mut scoped = HashSet::new();
    let mut stack = vec![(root, file, String::new())];
    while let Some((n, mut owner, mut container)) = stack.pop() {
        let slice = |k: tree_sitter::Node| &src[k.byte_range()];
        let mut reference = |owner: &str, name: &str, kind: &str, line: usize| -> Res<()> {
            // Keep the written path. A dotted name may bind to a declaration
            // under the current namespace or to a fully qualified name.
            if !scoped.contains(owner) {
                scoped.insert(owner.to_owned());
                db.prepare_cached("INSERT INTO refs VALUES(?,?,?,'blood_scope',?)")?
                    .execute(params![path, owner, ns, line])?;
            }
            db.prepare_cached("INSERT INTO refs VALUES(?,?,?,?,?)")?
                .execute(params![path, owner, name, kind, line])?;
            Ok(())
        };
        let kind = match n.kind() {
            "namespace_item" => {
                ns = slice(n)
                    .trim_start_matches("namespace")
                    .trim()
                    .trim_end_matches(';')
                    .into();
                continue;
            }
            "impl_item" => "impl",
            "test_item" => "test",
            "provide_expr" => {
                let body = n.child_by_field_name("body");
                for value in n.named_children(&mut n.walk()) {
                    if Some(value) == body {
                        continue;
                    }
                    let name = slice(value);
                    if name.split('.').all(crate::resolve::identifier) {
                        reference(&owner, name, "provides", value.start_position().row + 1)?;
                    }
                }
                ""
            }
            "needs_clause" | "fails_clause" => {
                if n.parent()
                    .is_some_and(|p| matches!(p.kind(), "fn_item" | "layer_item"))
                {
                    if let Some(list) = n.named_child(0) {
                        for term in slice(list)
                            .trim_matches(['{', '}'])
                            .split(',')
                            .map(str::trim)
                        {
                            if !term.is_empty() {
                                let relation = if n.kind() == "fails_clause" {
                                    "fails"
                                } else {
                                    "needs"
                                };
                                reference(&owner, term, relation, n.start_position().row + 1)?;
                            }
                        }
                    }
                }
                continue;
            }
            "fn_item" => "function",
            "struct_item" => "struct",
            "enum_item" => "enum",
            "trait_item" => "trait",
            "const_item" => "constant",
            "type_item" => "type_alias",
            "service_item" => "service",
            "layer_item" => "layer",
            "call_expr" | "generic_call_expr" => {
                if let Some(f) = n.child_by_field_name("function") {
                    reference(&owner, slice(f), "calls", f.start_position().row + 1)?;
                }
                ""
            }
            _ => "",
        };
        if !kind.is_empty() {
            let name = if kind == "test" {
                n.child_by_field_name("name").map(|name| {
                    let raw = slice(name);
                    serde_json::from_str::<String>(raw)
                        .ok()
                        .filter(|label| !label.chars().any(char::is_control))
                        .unwrap_or_else(|| raw.trim_matches('"').to_owned())
                })
            } else if kind == "impl" {
                let t = n.child_by_field_name("trait").ok_or("missing trait")?;
                let ty = n.child_by_field_name("type").ok_or("missing impl type")?;
                Some(format!("{}_for_{}", slice(t), slice(ty)))
            } else {
                n.child_by_field_name("name").map(|first| {
                    let mut last = first;
                    while let Some(dot) = last.next_sibling() {
                        if dot.kind() != "." {
                            break;
                        }
                        if let Some(part) = dot.next_sibling() {
                            last = part;
                        } else {
                            break;
                        }
                    }
                    src[first.start_byte()..last.end_byte()].to_owned()
                })
            };
            if let Some(name) = name.as_deref() {
                let q = if !container.is_empty() {
                    format!("{container}.{name}")
                } else if ns.is_empty() {
                    name.into()
                } else {
                    format!("{ns}.{name}")
                };
                let start = n.start_position();
                let col = src[n.start_byte() - start.column..n.start_byte()]
                    .encode_utf16()
                    .count();
                let id = format!("blood:{path}:{}:{col}:{q}", start.row + 1);
                // Blood includes attributes in a declaration span. Keep that
                // compiler location, but read visibility from syntax, never a
                // substring of the attribute, a comment or a string literal.
                let head = n
                    .children(&mut n.walk())
                    .find(|c| !c.is_extra() && !matches!(c.kind(), "attribute" | "pin"))
                    .unwrap_or(n);
                let sig = src[head.start_byte()..n.end_byte()]
                    .lines()
                    .next()
                    .unwrap_or("");
                let exported = head.kind() == "visibility" && slice(head) == "pub";
                put(
                    db,
                    false,
                    path,
                    &id,
                    kind,
                    if kind == "test" {
                        name
                    } else {
                        name.rsplit('.').next().unwrap()
                    },
                    &q,
                    start.row + 1,
                    n.end_position().row + 1,
                    col,
                    src[n.end_byte() - n.end_position().column..n.end_byte()]
                        .encode_utf16()
                        .count(),
                    sig,
                    exported,
                )?;
                db.prepare_cached("INSERT INTO edges VALUES(?,?,?,'contains',?,0)")?
                    .execute(params![path, owner, id, start.row + 1])?;
                if kind == "service" {
                    if let Some(default) = n.child_by_field_name("default") {
                        reference(
                            &id,
                            slice(default),
                            "default_layer",
                            default.start_position().row + 1,
                        )?;
                    }
                }
                if matches!(kind, "impl" | "layer") {
                    let field = if kind == "impl" { "trait" } else { "service" };
                    let mut cursor = n.walk();
                    for t in n.children_by_field_name(field, &mut cursor) {
                        reference(&id, slice(t), "implements", t.start_position().row + 1)?;
                    }
                }
                if matches!(kind, "layer" | "service" | "trait" | "impl") {
                    container = q;
                }
                owner = id;
            }
        }
        let mut c = n.walk();
        let children = n.named_children(&mut c).collect::<Vec<_>>();
        stack.extend(
            children
                .into_iter()
                .rev()
                .map(|k| (k, owner.clone(), container.clone())),
        );
    }
    if root.has_error() {
        return Err("Blood syntax tree has errors".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sample() -> EmitOut {
        codegraph_kernel::extract_as_written(
            "x.ts",
            "function a(){b()} function b(){}",
            "typescript",
            None,
            Some(10000),
            true,
            false,
        )
        .unwrap()
    }
    fn check(mut out: EmitOut, change: impl FnOnce(&mut EmitOut)) -> Res<()> {
        change(&mut out);
        let db = Connection::open_in_memory()?;
        db.execute_batch(SCHEMA)?;
        decode(&db, "x.ts", &out, false, "", "typescript").map(|_| ())
    }
    #[test]
    fn dart_duplicate_ids_preserve_local_index_integrity() {
        let mut rows = sample();
        rows.nodes.extend_from_within(0..96);
        let n = word(&rows.meta, 4).unwrap() + 1;
        rows.meta[4..8].copy_from_slice(&n.to_le_bytes());
        let db = Connection::open_in_memory().unwrap();
        db.execute_batch(SCHEMA).unwrap();
        decode(&db, "x.dart", &rows, false, "", "dart").unwrap();
        let count: i64 = db
            .query_row("SELECT count(*) FROM symbols", [], |r| r.get(0))
            .unwrap();
        assert_eq!(count, i64::from(n) - 1);
        db.execute(
            "INSERT INTO terms(terms,rank) VALUES('integrity-check',1)",
            [],
        )
        .unwrap();
        assert!(decode(&db, "y.dart", &rows, false, "", "dart").is_err());
    }
    #[test]
    fn cfml_query_separators_keep_original_columns() {
        for gap in [' ', '\u{00a0}', '\u{200a}', '\u{200b}', '\u{2060}', '\u{feff}'] {
            let line = format!(
                r#"  log("é🍃"); wrap({gap}queryExecute("SELECT #price(/* # */ rate())#", [amount()])); finish();"#
            );
            let src = format!("component {{\r\n function readEntries() {{\r\n{line}\r\n }}\r\n}}");
            let out = codegraph_kernel::extract_extra("query.cfc", &src, "cfml").unwrap();
            let mut actual = out
                .refs
                .chunks_exact(40)
                .filter(|r| EDGE_KINDS.get(r[4] as usize) == Some(&"calls"))
                .map(|r| {
                    (
                        word(r, 8).unwrap(),
                        word(r, 12).unwrap(),
                        text(r, 16, &out.arena).unwrap(),
                    )
                })
                .collect::<Vec<_>>();
            actual.sort_unstable();
            let expected = ["log", "wrap", "price", "rate", "amount", "finish"].map(|name| {
                let prefix = line.split_once(name).unwrap().0;
                (3, prefix.encode_utf16().count() as u32, name)
            });
            assert_eq!(actual, expected, "gap U+{:04X}", gap as u32);
        }
    }
    #[test]
    fn cfml_nested_argument_positions_are_original_utf16_columns() {
        for newline in ["\n", "\r\n"] {
            let query = r#"    queryExecute("SELECT #formatRow(queryExecute('SELECT é🌿 #outerCall(#lookup(/* # */ ')')#)#'))#, #totalCount()#, SQL_ONLY(0)");"#;
            let next = "  function nextPage(){notifyUser();}";
            let lines = [
                "component {",
                "  function loadRows(){",
                query,
                "  }",
                next,
                "}",
            ];
            let out = codegraph_kernel::extract_extra("report.cfc", &lines.join(newline), "cfml")
                .unwrap();
            let positions = out
                .refs
                .chunks_exact(40)
                .filter(|r| EDGE_KINDS.get(r[4] as usize) == Some(&"calls"))
                .map(|r| {
                    (
                        text(r, 16, &out.arena).unwrap(),
                        word(r, 8).unwrap(),
                        word(r, 12).unwrap(),
                    )
                })
                .collect::<Vec<_>>();
            // Script calls precede the batch of query expressions.
            let expected = [
                ("notifyUser", 5),
                ("formatRow", 3),
                ("outerCall", 3),
                ("lookup", 3),
                ("totalCount", 3),
            ]
            .map(|(name, line)| {
                let prefix = lines[line - 1].split_once(name).unwrap().0;
                (name, line as u32, prefix.encode_utf16().count() as u32)
            });
            assert_eq!(positions, expected);
        }
    }
    #[test]
    fn valid_kernel_and_corrupt_rows() {
        check(sample(), |_| {}).unwrap();
        assert!(check(sample(), |x| x.meta[0] = 2).is_err());
        assert!(check(sample(), |x| x.meta.truncate(19)).is_err());
        assert!(check(sample(), |x| x.nodes.truncate(95)).is_err());
        assert!(check(sample(), |x| x.edges.clear()).is_err());
        assert!(check(sample(), |x| x.refs.clear()).is_err());
        assert!(check(sample(), |x| x.arena.clear()).is_err());
        assert!(check(sample(), |x| x.nodes[0] = 255).is_err());
        assert!(check(sample(), |x| x.nodes[36..40]
            .copy_from_slice(&u32::MAX.to_le_bytes()))
        .is_err());
        assert!(check(sample(), |x| x.nodes[20..24]
            .copy_from_slice(&500000u32.to_le_bytes()))
        .is_err());
        assert!(check(sample(), |x| x.edges[..4]
            .copy_from_slice(&500000u32.to_le_bytes()))
        .is_err());
        assert!(check(sample(), |x| x.refs[4] = 255).is_err());
        assert!(check(sample(), |x| x.refs[6] = 255).is_err());
    }
}
