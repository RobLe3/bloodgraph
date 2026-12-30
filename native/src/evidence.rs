use crate::Res;

// Convert a UTF-16 column without indexing through a surrogate pair.
fn byte_at(line: &str, column: usize) -> Res<usize> {
    let mut units = 0;
    for (offset, ch) in line.char_indices() {
        if column == units {
            return Ok(offset);
        }
        units += ch.len_utf16();
        if units > column {
            break;
        }
    }
    if units == column {
        return Ok(line.len());
    }
    Err("invalid source column".into())
}

// The TS kernel anchors a declaration at its function/class keyword.
// Preserve the original anchor for navigation but include the enclosing
// export prefix in the evidence when it is on this same line.
fn declaration_start(before: &str) -> usize {
    let last = before.trim_end();
    if last.len() == before.len() {
        return before.len();
    }
    let head = last
        .strip_suffix("default")
        .filter(|p| p.ends_with(char::is_whitespace))
        .unwrap_or(last);
    if let Some(prefix) = head.trim_end().strip_suffix("export") {
        if prefix.is_empty()
            || prefix.ends_with(char::is_whitespace)
            || prefix.ends_with([';', '}'])
            || prefix.ends_with("*/")
        {
            return prefix.len();
        }
    }
    before.len()
}

// Only recover a plain same-line variable declaration for the indexed
// binding. Never copy a neighboring assignment, other declarator or scope.
fn binding_start(before: &str, name: &str) -> Option<usize> {
    let head = if let Some(left) = before.trim_end().strip_suffix('=') {
        left.trim_end().strip_suffix(name)?
    } else {
        // Multiline initializers are anchored at the binding itself.
        before
    };
    if name.is_empty() || !head.ends_with(char::is_whitespace) {
        return None;
    }
    let head = head.trim_end();
    let prefix = ["const", "let", "var"]
        .iter()
        .find_map(|k| head.strip_suffix(k))?;
    if !prefix.is_empty()
        && !prefix.ends_with(char::is_whitespace)
        && !prefix.ends_with([';', '{', '}'])
        && !prefix.ends_with("*/")
    {
        return None;
    }
    Some(declaration_start(prefix))
}

pub fn slice(
    src: &str,
    first: usize,
    col: usize,
    last: usize,
    end_col: usize,
    file: bool,
    declaration: Option<&str>,
) -> Res<(String, usize)> {
    let mut body_col = col;
    let text = if file {
        src
    } else {
        if first == 0 || last < first {
            return Err("invalid source span".into());
        }
        let mut lines = src.split('\n');
        let left = lines.nth(first - 1).ok_or("invalid start line")?;
        let right = if first == last {
            left
        } else {
            lines.nth(last - first - 1).ok_or("invalid end line")?
        };
        let mut at = byte_at(left, col)?;
        if let Some(name) = declaration {
            let before = &left[..at];
            let earlier = binding_start(before, name).unwrap_or_else(|| declaration_start(before));
            body_col -= left[earlier..at].encode_utf16().count();
            at = earlier;
        }
        let start = left.as_ptr() as usize - src.as_ptr() as usize + at;
        let end = right.as_ptr() as usize - src.as_ptr() as usize + byte_at(right, end_col)?;
        src.get(start..end).ok_or("inverted source span")?
    };
    const MARKER: &str = "\n[truncated]";
    if text.len() <= 12000 {
        return Ok((text.to_owned(), body_col));
    }
    let mut at = 12000 - MARKER.len();
    while !text.is_char_boundary(at) {
        at -= 1
    }
    Ok((format!("{}{MARKER}", &text[..at]), body_col))
}

#[test]
fn utf16_range_preserves_crlf() {
    let src = "😁abc\r\ndef!";
    assert_eq!(slice(src, 1, 2, 2, 3, false, None).unwrap().0, "abc\r\ndef");
    assert!(slice(src, 1, 1, 2, 3, false, None).is_err());
    assert!(slice(src, 1, 4, 1, 3, false, None).is_err());
}

#[test]
fn plain_binding_boundaries() {
    for s in ["previous();const f=", "export let f = ", "  var f ="] {
        let start = binding_start(s, "f").unwrap();
        assert!(matches!(
            &s[start..],
            "const f=" | "export let f = " | "var f ="
        ));
    }
    for s in [
        "const other = ",
        "let off=",
        "f = ",
        "const a=1,f=",
        "reconst f=",
        "const {f} = ",
        "prop.f = ",
    ] {
        assert_eq!(binding_start(s, "f"), None);
    }
}
