// Standard Pascal programs are handled by the kernel. Its grammar has no
// package production. Accept a complete, narrow Delphi source form only.
use regex::Regex;
use std::sync::LazyLock;

pub(super) struct Package<'a> {
    pub name: &'a str,
    pub start: usize,
    pub end: usize,
    pub col: usize,
    pub end_col: usize,
}

fn reserved(name: &str) -> bool {
    const WORDS: &str = "and array as asm begin case class const constructor destructor dispinterface div do downto else end except exports file finalization finally for function goto if implementation in inherited initialization inline interface is label library mod nil not object of on or out packed procedure program property raise record repeat resourcestring set shl shr string then threadvar to try type unit until uses var while with xor package requires contains";
    WORDS
        .split_ascii_whitespace()
        .any(|k| name.eq_ignore_ascii_case(k))
}

pub(super) fn package(src: &str) -> Option<Package<'_>> {
    // Directives, comments, escaped names and unit paths require more than
    // this grammar. Never accept a prefix and discard the rest of the file.
    if !src.is_ascii() || src.len() > 65536 {
        return None;
    }
    static GRAMMAR: LazyLock<Regex> = LazyLock::new(|| {
        let ident = "[a-z_][a-z0-9_]*";
        let unit = format!(r"{ident}(?:\.{ident})*");
        Regex::new(&format!(
            r"(?i-u)\A\s*(?<decl>package\s+(?<name>{ident})\s*;\s*(?:requires\s+(?<deps>{ident}(?:\s*,\s*{ident})*)\s*;\s*)?(?:contains\s+(?<units>{unit}(?:\s*,\s*{unit})*)\s*;\s*)?end\s*\.)\s*\z"
        )).unwrap()
    });
    let groups = GRAMMAR.captures(src)?;
    let name = groups.name("name")?.as_str();
    if reserved(name) {
        return None;
    }
    for key in ["deps", "units"] {
        if let Some(list) = groups.name(key) {
            if list.as_str().split([',', '.']).any(|s| reserved(s.trim())) {
                return None;
            }
        }
    }
    let decl = groups.name("decl")?;
    let position = |offset| {
        let prefix: &str = &src[..offset];
        (
            1 + prefix.bytes().filter(|&b| b == b'\n').count(),
            prefix.rsplit('\n').next().unwrap_or("").len(),
        )
    };
    let (start, col) = position(decl.start());
    let (end, end_col) = position(decl.end());
    Some(Package {
        name,
        start,
        end,
        col,
        end_col,
    })
}

#[test]
fn accept_only_complete_package_sources() {
    for source in [
        "package A; contains UnitA,; end.",
        "package A; requires ; end.",
        "package A; contains UnitA; requires B; end.",
        "package A; contains UnitA; end. extra",
        "package A; {$IFDEF Debug} contains Test; end.",
        "package A; contains UnitA in 'UnitA.pas'; end.",
        "package begin; end.",
        "package A; contains type; end.",
        "package A; contains UnitA; end",
    ] {
        assert!(package(source).is_none(), "{source}");
    }
    let m = package(" \r\n  package Tools;\r\n  requires RTL;\r\nend.  ").unwrap();
    assert_eq!(
        (m.name, m.start, m.col, m.end, m.end_col),
        ("Tools", 2, 2, 4, 4)
    );
}
