CREATE INDEX IF NOT EXISTS sym_path ON symbols(path,name);
CREATE INDEX IF NOT EXISTS sym_name ON symbols(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS edge_path ON edges(path);
CREATE INDEX IF NOT EXISTS edge_src ON edges(src,kind);
CREATE INDEX IF NOT EXISTS edge_dst ON edges(dst,kind);
CREATE INDEX IF NOT EXISTS bind_path ON bindings(path,alias);
CREATE INDEX IF NOT EXISTS static_path ON static_members(path);
