CREATE INDEX IF NOT EXISTS sym_path ON symbols(path,name);
CREATE INDEX IF NOT EXISTS sym_name ON symbols(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS edge_path ON edges(path);
CREATE INDEX IF NOT EXISTS edge_src ON edges(src,kind);
CREATE INDEX IF NOT EXISTS edge_dst ON edges(dst,kind);
CREATE INDEX IF NOT EXISTS bind_path ON bindings(path,alias);
CREATE INDEX IF NOT EXISTS static_path ON static_members(path);
-- Only sparse resolution facts. Avoid indexing the high-volume calls,
-- references and imports. Each disjunct matches an actual query predicate.
CREATE INDEX IF NOT EXISTS refs_aux ON refs(kind)
 WHERE kind='lexical_arrow' OR kind='direct_new' OR kind='getter_result'
    OR kind='instance_field' OR kind='generic_result' OR kind='member_value'
    OR kind='default_identifier' OR kind='js_target' OR kind='namespace_value'
    OR kind IN ('default_declaration','default_identifier')
    OR kind IN ('local_export','namespace_pick');
