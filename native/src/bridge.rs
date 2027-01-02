// Explicit, detached SQLite backups only. Never read a live .codegraph index.
use crate::*;

fn uri(path: &Path) -> Res<String> {
    let file = path.canonicalize()?;
    if file.starts_with(std::env::current_dir()?)
        || !file.is_file()
        || path.is_symlink()
        || file.components().any(|c| c.as_os_str() == ".codegraph")
    {
        return Err("expected a detached snapshot outside the workspace".into());
    }
    let name = file.to_str().ok_or("non-UTF8 snapshot path")?;
    for suffix in ["-wal", "-shm", "-journal"] {
        if Path::new(&format!("{name}{suffix}")).try_exists()? {
            return Err("snapshot must be closed without sidecars".into());
        }
    }
    let mut encoded = String::from("file:");
    for b in name.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'/' | b'-' | b'_' | b'.') {
            encoded.push(b as char);
        } else {
            encoded.push_str(&format!("%{b:02X}"));
        }
    }
    encoded.push_str("?mode=ro&immutable=1");
    Ok(encoded)
}

fn validate(db: &Connection) -> Res<i32> {
    let number = |sql: &str| db.query_row(sql, [], |r| r.get::<_, i64>(0));
    if number("SELECT count(*) FROM pragma_table_list WHERE schema='cg' AND type='table'
        AND name IN ('bloodgraph_export','schema_versions','project_metadata','nodes','files','edges')")?!=6 ||
        number("SELECT count(*) FROM cg.bloodgraph_export")?!=1 ||
        number("SELECT max(version) FROM cg.schema_versions")?!=17{
        return Err("unsupported snapshot schema".into());
    }
    let (root, revision): (String, String) = db.query_row(
        "SELECT root,revision FROM cg.bloodgraph_export WHERE format=1",
        [],
        |r| Ok((r.get(0)?, r.get(1)?)),
    )?;
    if root
        != std::env::current_dir()?
            .to_str()
            .ok_or("non-UTF8 workspace")?
    {
        return Err("snapshot belongs to another workspace".into());
    }
    let meta = |key: &str| {
        db.query_row(
            "SELECT value FROM cg.project_metadata WHERE key=?",
            [key],
            |r| r.get::<_, String>(0),
        )
    };
    let version = meta("indexed_with_extraction_version")?.parse::<i32>()?;
    if meta("indexed_with_version")? != "1.6.7"
        || !matches!(
            (revision.as_str(), version),
            ("1dd70eb2f9987e2110f8962557f467f6107a94ae", 30)
                | ("84428f9836c126e8fff812c0e4bb592d0bc3f13f", 31)
        )
    {
        return Err("unknown producer and extraction version".into());
    }
    let files = number("SELECT count(*) FROM cg.files")?;
    if files == 0
        || meta("index_state")? != "complete"
        || meta("index_files_discovered")?.parse::<i64>()? != files
        || meta("index_files_accounted")?.parse::<i64>()? != files
        || number(
            "SELECT count(*) FROM cg.project_metadata WHERE key='synthesis_pending' AND value!='0'",
        )? != 0
        || number("SELECT count(*) FROM cg.files WHERE coalesce(errors,'[]') NOT IN ('','[]')")?
            != 0
    {
        return Err("incomplete or pending snapshot".into());
    }
    let mut stmt = db.prepare("SELECT path,content_hash,language FROM cg.files ORDER BY path")?;
    let (paths, _, _) = discover()?;
    if paths.len() != files as usize {
        return Err("different workspace file set".into());
    }
    let mut rows = stmt.query([])?;
    for path in paths {
        let r = rows.next()?.ok_or("short snapshot")?;
        let content = source(&path)?;
        if path != r.get::<_, String>(0)?
            || detected(&path, &content) != Some(r.get_ref(2)?.as_str()?)
            || digest(content.as_bytes()) != r.get::<_, String>(1)?
        {
            return Err("stale or different workspace files".into());
        }
    }
    if number("SELECT EXISTS(SELECT 1 FROM cg.nodes n LEFT JOIN cg.files f ON f.path=n.file_path
        WHERE f.path IS NULL OR n.start_line<1 OR n.end_line<n.start_line OR n.start_column<0 OR n.end_column<0
        OR n.id IS NULL OR n.id='' OR n.name IS NULL OR n.qualified_name IS NULL)")?!=0 ||
        number("SELECT EXISTS(SELECT 1 FROM cg.files f WHERE f.node_count!=(SELECT count(*) FROM cg.nodes n WHERE n.file_path=f.path))")?!=0 ||
        number("SELECT EXISTS(SELECT 1 FROM cg.edges e LEFT JOIN cg.nodes a ON a.id=e.source
        LEFT JOIN cg.nodes b ON b.id=e.target WHERE a.id IS NULL OR b.id IS NULL)")?!=0{
        return Err("invalid snapshot graph".into());
    }
    Ok(version)
}

pub fn import(path: &Path) -> Res<Value> {
    let uri = uri(path)?;
    let dir = Path::new(".bloodgraph");
    if dir.try_exists()? || dir.is_symlink() {
        return Err("refusing existing Bloodgraph storage".into());
    }
    let mut db = Connection::open_in_memory()?;
    db.execute_batch("PRAGMA trusted_schema=OFF;")?;
    db.execute("ATTACH DATABASE ? AS cg", [uri])?;
    if !db.is_readonly("cg")? {
        return Err("snapshot must be read only".into());
    }
    let version = validate(&db)?;
    if db.query_row("PRAGMA cg.quick_check(1)", [], |r| r.get::<_, String>(0))? != "ok" {
        return Err("snapshot failed SQLite integrity check".into());
    }
    let tx = db.transaction()?;
    tx.execute_batch(SCHEMA)?;
    tx.execute_batch("CREATE TABLE imported_snapshot AS SELECT revision FROM cg.bloodgraph_export;
        INSERT INTO files SELECT path,content_hash,language,'' FROM cg.files;
        INSERT INTO symbols SELECT id,file_path,kind,name,qualified_name,start_line,end_line,start_column,
          coalesce(signature,''),coalesce(is_exported,0),end_column FROM cg.nodes;
        INSERT INTO edges SELECT a.file_path,e.source,e.target,e.kind,coalesce(e.line,a.start_line),0
          FROM cg.edges e JOIN cg.nodes a ON e.source=a.id;")?;
    record_project(&tx)?;
    tx.pragma_update(None, "user_version", INDEX_VERSION)?;
    tx.commit()?;
    db.execute_batch("DETACH DATABASE cg;")?;
    let mut report = status(&db)?;
    report["extraction"] = json!(version);

    fs::create_dir(dir)?;
    let stage = dir.join("import.tmp");
    let result = (|| -> Res<()> {
        db.execute("VACUUM main INTO '.bloodgraph/import.tmp'", [])?;
        fs::hard_link(&stage, dir.join("index.sqlite"))?;
        Ok(())
    })();
    let _ = fs::remove_file(stage);
    if result.is_err() {
        let _ = fs::remove_dir(dir);
    }
    result?;
    Ok(report)
}
