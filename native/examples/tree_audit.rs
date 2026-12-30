// Comparison tool only. Never loaded in Bloodgraph installations.
use sha2::{Digest, Sha256};
use std::io::{self, BufRead};
fn main() {
    let mut parser = tree_sitter::Parser::new();
    for line in io::stdin().lock().lines() {
        let (lang, text): (String, String) = serde_json::from_str(&line.unwrap()).unwrap();
        parser
            .set_language(&codegraph_kernel::grammar_for(&lang).unwrap())
            .unwrap();
        let data: Vec<u16> = text.encode_utf16().collect();
        let tree = parser.parse_utf16_le(data, None).unwrap();
        let mut cursor = tree.walk();
        let mut hash = Sha256::new();
        let mut n = 0;
        'nodes: loop {
            let v = cursor.node();
            n += 1;
            let fields = serde_json::json!([
                v.kind(),
                cursor.field_name(),
                v.start_byte() / 2,
                v.end_byte() / 2,
                v.is_named(),
                v.is_missing(),
                v.is_extra(),
                v.has_error(),
                v.child_count()
            ]);
            hash.update(fields.to_string());
            hash.update(b"\n");
            if cursor.goto_first_child() {
                continue;
            }
            while !cursor.goto_next_sibling() {
                if !cursor.goto_parent() {
                    break 'nodes;
                }
            }
        }
        println!("{} {:x}", n, hash.finalize());
    }
}
