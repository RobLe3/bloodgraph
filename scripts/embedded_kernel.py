"""Install host-coordinate adapters into the build copy, never into CodeGraph."""

from pathlib import Path


def apply(kernel: Path, adapter: Path):
    def edit(file, *pairs):
        target = kernel / "src" / file
        text = target.read_text()
        for before, after in pairs:
            if text.count(before) != 1:
                raise ValueError(f"unexpected document walker: {file}: {before}")
            text = text.replace(before, after)
        target.write_text(text)

    (kernel / "src/doc/embedded.rs").write_bytes(adapter.read_bytes())
    edit("doc/mod.rs", ("pub mod astro;", "mod embedded;\npub mod astro;"))
    edit(
        "jstext.rs",
        (
            "impl Text {",
            """impl Text {
    pub fn host_column(&self, offset: usize) -> u32 {
        let n=self.newlines_before(offset);
        let start=if n==0 {0} else {self.newlines[n-1] as usize+1};
        (offset-start) as u32
    }
""",
        ),
    )
    for host in ("svelte", "vue"):
        before = (
            "let fold = Fold { file_path, component_row, line_offset: block.start_line"
        )
        pairs = [
            (
                before,
                "super::embedded::project(&mut part.result, 1, text.host_column(block.content.0));\n        "
                + before,
            )
        ]
        if host == "svelte":
            pairs.append(
                (
                    "let part = read_part(file_path,",
                    "let mut part = read_part(file_path,",
                )
            )
        edit(f"doc/{host}.rs", *pairs)
    edit(
        "doc/astro.rs",
        ("parts: Vec<(String, usize)>", "parts: Vec<(String, usize, u32)>"),
        ("parts.push((content, open + 1));", "parts.push((content, open + 1, 0));"),
        (
            "text.newlines_before(content.0)));",
            "text.newlines_before(content.0), text.host_column(content.0)));",
        ),
        (
            """for (content, start_line) in &parts {
        let part = read_part(file_path, content, "typescript")?;""",
            """for (content, start_line, column) in &parts {
        let mut part = read_part(file_path, content, "typescript")?;
        super::embedded::project(&mut part.result, 1, *column);""",
        ),
    )
    read = 'let part = read_part(self.file_path, &inner, "cfscript")?.result;'
    edit(
        "doc/cfml.rs",
        (
            read,
            read.replace("let part", "let mut part")
            + "\n        super::embedded::project(&mut part, 1, self.text.host_column(a));",
        ),
    )
    edit(
        "doc/razor.rs",
        (
            "    pub content: (usize, usize),",
            "    pub content: (usize, usize),\n    pub member: bool,",
        ),
        (
            "CodeBlock { content: (open + 1, close),",
            "CodeBlock { member:open!=at+1, content: (open + 1, close),",
        ),
        (
            "for block in code_blocks(&text, &mut scan)? {",
            """let cleaned=blank_razor_comments(u).map(Text::from_units);
    for block in code_blocks(cleaned.as_ref().unwrap_or(&text), &mut scan)? {""",
        ),
        (
            """let part = read_part_with(file_path, &wrapped, "csharp", PartErrors::Drop)?;
        for r in part.result.refs {
            out.refs.push(VRef {
                from: component(),""",
            """let mut part = read_part_with(file_path, &wrapped, "csharp", PartErrors::Drop)?;
        if block.member {
            super::embedded::members(&mut part.result, &mut out, component_name,
                block.content.0,block.line_offset as u32,text.host_column(block.content.0));
        }
        for r in part.result.refs {
            out.refs.push(VRef {
                from: if block.member { r.from } else { component() },""",
        ),
    )
