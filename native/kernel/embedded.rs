// Compiled inside the isolated pinned kernel copy. Adjust coordinates while
// the walker still knows the exact start of each part, not by searching text.
use super::values::{End, Result as Values, VEdge};
use crate::buffers::{edge_kind_index, node_kind_index, NONE};

pub(super) fn project(part: &mut Values, start: u32, column: u32) {
    if column == 0 {
        return;
    }
    for node in &mut part.nodes {
        if node.start_line == start {
            node.start_column += column
        }
        if node.end_line == start {
            node.end_column += column
        }
    }
    for edge in &mut part.edges {
        if edge.line == start && edge.column != NONE {
            edge.column += column
        }
    }
    for r in &mut part.refs {
        if r.line == start && r.column != NONE {
            r.column += column
        }
    }
}

// The C# walker receives a synthetic class plus a newline before the actual
// block. Only keep direct methods, not the wrapper or nested types. Each
// block owns a disjoint identity range even when the member names repeat.
pub(super) fn members(
    part: &mut Values,
    out: &mut Values,
    component: &str,
    offset: usize,
    line: u32,
    column: u32,
) {
    let Some(method) = node_kind_index("method") else {
        return;
    };
    let contains = edge_kind_index("contains").expect("contains");
    project(part, 2, column);
    let mut mapped = vec![None; part.nodes.len()];
    let mut ids = std::collections::HashMap::new();
    for (i, n) in part.nodes.iter().enumerate() {
        if n.kind != method || n.start_line < 2 {
            continue;
        }
        let Some(name) = n.qualified_name.strip_prefix("__RazorCode__::") else {
            continue;
        };
        if name != n.name {
            continue;
        }
        let row = out.nodes.len() as u32;
        mapped[i] = Some(row);
        ids.insert(n.id.as_str(), row);
        let mut member = n.clone();
        member.id = format!("razor:{offset}:{}", n.id);
        member.qualified_name = format!("{component}::{name}");
        member.start_line = member.start_line - 1 + line;
        member.end_line = member.end_line - 1 + line;
        out.edges.push(VEdge {
            source: End::Row(0),
            target: End::Row(row),
            kind: contains,
            provenance: 0,
            line: member.start_line,
            column: member.start_column,
            metadata_json: None,
        });
        out.nodes.push(member);
    }
    for r in &mut part.refs {
        let row = match &r.from {
            End::Row(index) => mapped.get(*index as usize).copied().flatten(),
            End::Id(id) => ids.get(id.as_str()).copied(),
        };
        r.from = End::Row(row.unwrap_or(0));
    }
}
