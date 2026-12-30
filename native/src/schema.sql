CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, hash TEXT, lang TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS symbols(id TEXT PRIMARY KEY,path TEXT,kind TEXT,name TEXT,q TEXT,start INTEGER,end INTEGER,col INTEGER,sig TEXT,exported INTEGER,end_col INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS sym_path ON symbols(path,name);
CREATE INDEX IF NOT EXISTS sym_name ON symbols(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS sym_q ON symbols(q);
CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(name,q,content='symbols',content_rowid='rowid');
CREATE TRIGGER IF NOT EXISTS si AFTER INSERT ON symbols BEGIN
 INSERT INTO terms(rowid,name,q) VALUES(new.rowid,new.name,new.q);
END;
CREATE TRIGGER IF NOT EXISTS sd AFTER DELETE ON symbols BEGIN
 INSERT INTO terms(terms,rowid,name,q) VALUES('delete',old.rowid,old.name,old.q);
END;
CREATE TABLE IF NOT EXISTS refs(path TEXT,src TEXT,name TEXT,kind TEXT,line INTEGER);
CREATE INDEX IF NOT EXISTS refs_path ON refs(path);
CREATE TABLE IF NOT EXISTS edges(path TEXT,src TEXT,dst TEXT,kind TEXT,line INTEGER,derived INTEGER);
CREATE INDEX IF NOT EXISTS edge_path ON edges(path);
CREATE INDEX IF NOT EXISTS edge_src ON edges(src,kind);
CREATE INDEX IF NOT EXISTS edge_dst ON edges(dst,kind);
CREATE TABLE IF NOT EXISTS bindings(path TEXT,alias TEXT,target TEXT,name TEXT);
CREATE INDEX IF NOT EXISTS bind_path ON bindings(path,alias);
CREATE TABLE IF NOT EXISTS static_members(id TEXT PRIMARY KEY,path TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS static_path ON static_members(path);
CREATE TABLE IF NOT EXISTS next_roots(root TEXT PRIMARY KEY);
