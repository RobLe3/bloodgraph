"""Materialize only the upstream MIT kernel, never edit the reference checkout."""

from pathlib import Path
import subprocess as sp
import os
import hashlib
import re

pin = "84428f9836c126e8fff812c0e4bb592d0bc3f13f"
root = Path(__file__).resolve().parents[1]
src = Path(os.environ.get("CODEGRAPH_SRC", root.parent / "codegraph")).resolve()
if not (src / ".git").exists():
    src = root / ".build/reference"
    if not src.exists():
        sp.run(
            [
                "git",
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                "https://github.com/colbymchenry/codegraph.git",
                src,
            ],
            check=True,
        )
out = root / ".build" / "codegraph-kernel"
marker = out / ".bloodgraph-pin"
stamp = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
if not marker.exists() or marker.read_text() != stamp:
    marker.unlink(missing_ok=True)
    proc = sp.Popen(
        ["git", "-C", src, "archive", pin, "codegraph-kernel"], stdout=sp.PIPE
    )
    sp.run(["tar", "-xf", "-", "-C", root / ".build"], stdin=proc.stdout, check=True)
    if proc.wait():
        raise SystemExit("missing pinned CodeGraph revision")
    manifest = out / "Cargo.toml"
    s = manifest.read_text()
    s = re.sub(r"(?m)^napi[^\n]*\n", "", s).replace(
        'crate-type = ["cdylib"]', 'crate-type = ["rlib"]'
    )
    manifest.write_text(s)
    build = out / "build.rs"
    build.write_text(build.read_text().replace("napi_build::setup();", ""))
    # The reference resolver looks back at source to distinguish this.f()
    # from f(). Preserve this fact while the member AST is still available.
    walker = out / "src/tsjs/extractors.rs"
    original = walker.read_text()
    branch = "} else if receiver.is_some_and(|r| self.is_unresolved_member_chain(r)) {"
    if original.count(branch) != 1:
        raise ValueError("unexpected TypeScript receiver walker")
    walker.write_text(
        original.replace(
            branch,
            """} else if receiver.is_some_and(|r| r.kind() == "this") {
                        callee_name = format!("this.{method_name}");
                    """
            + branch,
        )
    )
    lib = out / "src/lib.rs"
    s = lib.read_text()

    def section(start, end):
        i = s.index(start)
        return s[i : s.index(end, i)]

    core = (
        section("macro_rules! stack_guard", "use napi::")
        .replace("mod resolve;", "")
        .replace("mod buffers;", "pub mod buffers;")
    )
    lib.write_text(
        "#![allow(dead_code, unused_imports)]\n"
        + core
        + section("pub fn scaled_parse_budget_ms", "/// Test support:")
        + "pub "
        + section("fn extract_as_written(", "\n}\n")
        + "\n}\n"
        + section("fn guarded<T>(", "\n}\n")
        + "\n}\n"
    )
    with lib.open("a") as f:
        f.write("""
pub fn extract_extra(path:&str, text:&str, language:&str) -> Result<buffers::EmitOut,String> {
    let kind=match language {
        "svelte"|"vue"|"astro"|"liquid"|"razor"=> Some(language),
        "cfml"|"cfscript"=>Some("cfml"),
        "objc" if path.ends_with(".mm")=>Some("objcpp"),
        "pascal" if path.ends_with(".dfm")||path.ends_with(".fmx")=>Some("dfm"),
        _=>None,
    };
    if let Some(kind)=kind {
        return guarded(Some(20000),text.len(),|| doc::extract(path,text,kind,language));
    }
    guarded(Some(20000),text.len(),|| match language {
        "java"=>java::extract(path,text),
        "python"=>python::extract(path,text),
        "go"=>go::extract(path,text),
        "r"=>rlang::extract(path,text),
        "lua"|"luau"=>lua::extract(path,text,language),
        "scala"=>scala::extract(path,text),
        "dart"=>dart::extract(path,text),
        "nix"=>nix::extract(path,text),
        "terraform"=>terraform::extract(path,text),
        "solidity"=>solidity::extract(path,text),
        "erlang"=>erlang::extract(path,text),
        "arkts"=>tsjs::extract(path,text,language),
        _=>Err("unsupported adapter".to_string()),
    })
}
pub fn has_flow_pragma(text: &str) -> bool {
    preparse::typescript::has_flow_pragma(&text.encode_utf16().take(4096).collect::<Vec<_>>())
}
// This is an explicitly marked native approximation, NOT wasm parity.
pub fn retry_unicode<F>(language: &str, parse: F) -> Result<buffers::EmitOut,String>
where F: FnOnce() -> Result<buffers::EmitOut,String> {
    tree::set_policy_override(language,Some(tree::Policy::All));
    let out=parse();
    tree::set_policy_override(language,None);
    out
}
pub fn extract_ruby(path: &str, text: &str) -> Result<buffers::EmitOut,String> {
    guarded(Some(20000),text.len(),|| ruby::extract(path,text))
}
pub fn extract_rust(path: &str, text: &str) -> Result<buffers::EmitOut,String> {
    guarded(Some(20000),text.len(),|| rustlang::extract(path,text))
}
""")

    marker.write_text(stamp)
