CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(name,q,content='symbols',content_rowid='rowid');
CREATE TRIGGER IF NOT EXISTS si AFTER INSERT ON symbols BEGIN
 INSERT INTO terms(rowid,name,q) VALUES(new.rowid,new.name,new.q);
END;
CREATE TRIGGER IF NOT EXISTS sd AFTER DELETE ON symbols BEGIN
 INSERT INTO terms(terms,rowid,name,q) VALUES('delete',old.rowid,old.name,old.q);
END;
