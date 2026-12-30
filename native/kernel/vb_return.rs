// Included in the pinned VB walker. At column zero the grammar can
// consume Return F() as an erroneous array suffix of the preceding As
// clause. Recover only the swallowed statement, never a normal body,
// a string literal, an array index or a method parameter.
impl<'t> Walker<'t> {
    fn recover_return(&mut self, node: Node<'t>, row: u32) {
        if !node.has_error()
            || !node
                .child_by_field_name("parameters")
                .is_some_and(|p| self.text(p).trim() == "()")
        {
            return;
        }
        let Some(clause) = node
            .named_children(&mut node.walk())
            .find(|n| n.kind() == "as_clause" && n.has_error())
        else {
            return;
        };
        let Some((head, statement)) = self.text(clause).split_once('\n') else {
            return;
        };
        if head.trim_end().ends_with('_') || statement.contains('\n') {
            return;
        }
        let mut words = statement.split_whitespace();
        if !words
            .next()
            .is_some_and(|w| w.eq_ignore_ascii_case("return"))
        {
            return;
        }
        let Some(name) = words.next().and_then(|v| v.strip_suffix("()")) else {
            return;
        };
        if words.next().is_some()
            || !name.starts_with(|c: char| c.is_alphabetic() || c == '_')
            || !name.chars().all(|c| c.is_alphanumeric() || c == '_')
        {
            return;
        }
        let Some(array) = clause
            .child_by_field_name("declared_type")
            .filter(|n| n.kind() == "array_type")
        else {
            return;
        };
        if let Some(rank) = array.named_children(&mut array.walk()).find(|n| {
            n.kind() == "array_rank_specifier" && self.line_of(*n) == self.line_of(clause) + 1
        }) {
            self.push_ref_at(row, name, "calls", rank);
        }
    }
}
