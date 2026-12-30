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

pub fn slice(
    src: &str,
    first: usize,
    col: usize,
    last: usize,
    end_col: usize,
    file: bool,
) -> Res<String> {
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
        let start = left.as_ptr() as usize - src.as_ptr() as usize + byte_at(left, col)?;
        let end = right.as_ptr() as usize - src.as_ptr() as usize + byte_at(right, end_col)?;
        src.get(start..end).ok_or("inverted source span")?
    };
    const MARKER: &str = "\n[truncated]";
    if text.len() <= 12000 {
        return Ok(text.to_owned());
    }
    let mut at = 12000 - MARKER.len();
    while !text.is_char_boundary(at) {
        at -= 1
    }
    Ok(format!("{}{MARKER}", &text[..at]))
}

#[test]
fn utf16_range_preserves_crlf() {
    let src = "😁abc\r\ndef!";
    assert_eq!(slice(src, 1, 2, 2, 3, false).unwrap(), "abc\r\ndef");
    assert!(slice(src, 1, 1, 2, 3, false).is_err());
    assert!(slice(src, 1, 4, 1, 3, false).is_err());
}
