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

pub fn slice(
    src: &str,
    first: usize,
    col: usize,
    last: usize,
    end_col: usize,
    file: bool,
    export: bool,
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
        if export {
            let earlier = declaration_start(&left[..at]);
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
    assert_eq!(
        slice(src, 1, 2, 2, 3, false, false).unwrap().0,
        "abc\r\ndef"
    );
    assert!(slice(src, 1, 1, 2, 3, false, false).is_err());
    assert!(slice(src, 1, 4, 1, 3, false, false).is_err());
}
